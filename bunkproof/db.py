"""Thin Supabase (PostgREST) helper — no extra SDK needed, plain REST calls."""
import os
from urllib.parse import quote

import requests


class Supabase:
    def __init__(self):
        self.url = os.environ.get("SUPABASE_URL", "").rstrip("/")
        self.key = os.environ.get("SUPABASE_KEY", "")

    def ready(self):
        return bool(self.url and self.key)

    def _headers(self):
        h = {
            "apikey": self.key,
            "Content-Type": "application/json",
            "Prefer": "return=representation",
        }
        # Legacy anon/service_role keys are JWTs and also work on Authorization.
        # New sb_publishable_/sb_secret_ keys are NOT JWTs: send them on apikey only.
        if not self.key.startswith(("sb_secret_", "sb_publishable_")):
            h["Authorization"] = f"Bearer {self.key}"
        return h

    def check(self):
        """Return None if the database answers, else a short error text."""
        try:
            r = requests.get(self._url("users", {"select": "id", "limit": 1}), headers=self._headers(), timeout=10)
            if r.status_code >= 400:
                return f"HTTP {r.status_code}: {r.text[:200]}"
            return None
        except Exception as e:
            return str(e)[:200]

    def _url(self, table, params=None):
        base = f"{self.url}/rest/v1/{table}"
        if params:
            base += "?" + "&".join(f"{k}={quote(str(v), safe='')}" for k, v in params.items())
        return base

    def select(self, table, filters=None, order=None, limit=None):
        params = {k: f"eq.{v}" for k, v in (filters or {}).items()}
        if order:
            params["order"] = order
        if limit:
            params["limit"] = limit
        r = requests.get(self._url(table, params), headers=self._headers(), timeout=20)
        r.raise_for_status()
        return r.json()

    def select_one(self, table, filters):
        rows = self.select(table, filters, limit=1)
        return rows[0] if rows else None

    def insert(self, table, data):
        r = requests.post(self._url(table), headers=self._headers(), json=data, timeout=20)
        r.raise_for_status()
        return r.json()

    def update(self, table, filters, data):
        params = {k: f"eq.{v}" for k, v in filters.items()}
        r = requests.patch(self._url(table, params), headers=self._headers(), json=data, timeout=20)
        r.raise_for_status()
        return r.json()


db = Supabase()