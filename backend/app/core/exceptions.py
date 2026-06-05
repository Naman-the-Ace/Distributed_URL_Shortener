"""Domain-level exceptions.

These carry no HTTP concerns; the API layer (see app/main.py exception
handlers) maps each one to a status code and response body. Keeping the
mapping centralized means services/repositories stay testable without
spinning up FastAPI.
"""


class AppError(Exception):
    """Base class for all domain errors."""

    def __init__(self, message: str) -> None:
        self.message = message
        super().__init__(message)


class AliasAlreadyExistsError(AppError):
    """Raised when a requested custom alias is already taken."""


class ShortCodeNotFoundError(AppError):
    """Raised when a short code has no matching URL record."""


class ShortURLExpiredError(AppError):
    """Raised when a short code exists but is expired or deactivated."""


class ShortCodeGenerationError(AppError):
    """Raised when a unique random short code could not be generated."""
