"""Shared error types."""


class ApiError(Exception):
    """An error that is safe to show to the user."""

    def __init__(self, message, status=400, code=None, details=None):
        super().__init__(message)
        self.message = message
        self.status = status
        self.code = code
        self.details = details or {}


class StoreError(Exception):
    """Base class for storage errors."""


class DuplicateEmailError(StoreError):
    """Raised when a user tries to create an account with an email that exists."""
