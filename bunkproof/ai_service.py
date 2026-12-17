"""Groq AI client and per-user daily quota handling."""
import json
import logging
import re
from datetime import datetime, time, timedelta, timezone

from .errors import ApiError

logger = logging.getLogger(__name__)


class AIError(ApiError):
    pass


class AINotConfigured(AIError):
    def __init__(self):
        super().__init__(
            "AI features are not ready yet. The site owner must add the Groq API key on the server.",
            503,
            "ai_not_configured",
        )


class AIBusy(AIError):
    def __init__(self):
        super().__init__(
            "The free AI service is busy right now. Please try again in a minute.",
            503,
            "ai_busy",
        )


class AIFailed(AIError):
    def __init__(self, message="The AI gave an answer we could not use. Please try again."):
        super().__init__(message, 502, "ai_failed")


class AIValidationError(ValueError):
    """A validation problem that should be shown to the user without a retry."""


class QuotaExceeded(AIError):
    def __init__(self, limit: int, resets_at: str):
        super().__init__(
            f"You have used all {limit} free AI requests for today. "
            "Your limit resets at midnight UTC. Notes, attendance, Pomodoro and deadlines still work without AI.",
            429,
            "ai_limit",
            {"limit": limit, "remaining": 0, "resets_at": resets_at},
        )


def extract_json(text: str) -> dict:
    """Read a JSON object from a model reply, even if it is wrapped in code fences."""
    if not isinstance(text, str):
        raise ValueError("empty reply")
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json|JSON)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    candidates = [cleaned]
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start != -1 and end > start:
        candidates.append(cleaned[start : end + 1])
    for candidate in candidates:
        try:
            data = json.loads(candidate)
        except (ValueError, TypeError):
            continue
        if isinstance(data, dict):
            return data
    raise ValueError("reply is not a JSON object")


class GroqClient:
    """Thin wrapper around the free Groq chat completions API."""

    def __init__(self, api_key: str, model: str, code_model: str | None = None):
        self.api_key = (api_key or "").strip()
        self.model = (model or "llama-3.1-8b-instant").strip()
        self.code_model = (code_model or "").strip() or self.model
        self._client = None

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    def _client_or_raise(self):
        if self._client is None:
            from groq import Groq

            self._client = Groq(api_key=self.api_key, timeout=90.0, max_retries=1)
        return self._client

    def complete(
        self,
        messages: list[dict],
        *,
        json_mode: bool = False,
        max_tokens: int = 2048,
        temperature: float = 0.4,
        model: str | None = None,
    ) -> str:
        if not self.is_configured:
            raise AINotConfigured()
        client = self._client_or_raise()
        kwargs = {
            "model": model or self.model,
            "messages": messages,
            "temperature": temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        try:
            response = client.chat.completions.create(**kwargs)
            content = response.choices[0].message.content or ""
            if not content.strip():
                raise AIFailed()
            return content
        except AIError:
            raise
        except Exception as exc:  # Keep provider details in server logs only.
            status = getattr(exc, "status_code", None)
            name = type(exc).__name__.lower()
            logger.warning("Groq request failed: %s (status=%s)", type(exc).__name__, status)
            if status == 429 or status in {500, 502, 503, 504} or "timeout" in name or "connection" in name:
                raise AIBusy() from exc
            if status in {400, 401, 403, 404}:
                raise AIFailed(
                    "The AI service rejected the request. The site owner should check the Groq key and model name."
                ) from exc
            raise AIFailed() from exc


class AIService:
    """Adds a daily per-user quota and safe retries around an AI client."""

    def __init__(self, client, store, daily_limit: int = 25):
        self.client = client
        self.store = store
        self.daily_limit = int(daily_limit)

    @property
    def is_configured(self) -> bool:
        return bool(self.client and getattr(self.client, "is_configured", False))

    @staticmethod
    def _day() -> str:
        return datetime.now(timezone.utc).date().isoformat()

    @staticmethod
    def _resets_at() -> str:
        tomorrow = datetime.now(timezone.utc).date() + timedelta(days=1)
        return datetime.combine(tomorrow, time.min, tzinfo=timezone.utc).isoformat().replace("+00:00", "Z")

    def usage(self, user_id: str) -> dict:
        used = self.store.get_ai_usage(user_id, self._day()) if self.store else 0
        used = max(0, int(used))
        return {
            "limit": self.daily_limit,
            "used": used,
            "remaining": max(0, self.daily_limit - used),
            "resets_at": self._resets_at(),
        }

    def _consume(self, user_id: str) -> None:
        if not self.is_configured:
            raise AINotConfigured()
        if self.store is None:
            raise ApiError("BunkProof is not connected to its database yet.", 503, "setup")
        allowed, _used = self.store.consume_ai_request(user_id, self._day(), self.daily_limit)
        if not allowed:
            raise QuotaExceeded(self.daily_limit, self._resets_at())

    def _refund(self, user_id: str) -> None:
        if self.store is not None:
            try:
                self.store.refund_ai_request(user_id, self._day())
            except Exception:  # pragma: no cover - refunds must never hide the real error
                logger.exception("Could not refund an AI request")

    def generate_text(
        self,
        user_id: str,
        messages: list[dict],
        *,
        max_tokens: int = 2048,
        temperature: float = 0.4,
        model: str | None = None,
    ) -> str:
        self._consume(user_id)
        try:
            return self.client.complete(
                messages, json_mode=False, max_tokens=max_tokens, temperature=temperature, model=model
            )
        except AIError:
            self._refund(user_id)
            raise
        except Exception as exc:
            logger.exception("Unexpected AI client error")
            self._refund(user_id)
            raise AIFailed() from exc

    def generate_json(
        self,
        user_id: str,
        messages: list[dict],
        validator,
        *,
        max_tokens: int = 2048,
        temperature: float = 0.4,
        model: str | None = None,
    ):
        self._consume(user_id)
        last_error = None
        try:
            for _attempt in range(2):
                raw = self.client.complete(
                    messages, json_mode=True, max_tokens=max_tokens, temperature=temperature, model=model
                )
                try:
                    data = extract_json(raw)
                    return validator(data)
                except AIValidationError as exc:
                    raise AIFailed(str(exc)) from exc
                except (ValueError, KeyError, TypeError) as exc:
                    last_error = exc
                    logger.warning("AI reply failed validation: %s", exc)
            raise AIFailed() from last_error
        except AIError:
            self._refund(user_id)
            raise
        except Exception as exc:
            logger.exception("Unexpected AI client error")
            self._refund(user_id)
            raise AIFailed() from exc
