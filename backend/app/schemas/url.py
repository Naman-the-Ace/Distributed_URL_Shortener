"""Pydantic request/response schemas for the URL shortening API."""

import re
from datetime import datetime, timezone

from pydantic import BaseModel, Field, HttpUrl, field_validator

from app.core.config import get_settings

settings = get_settings()

_ALIAS_PATTERN = re.compile(r"^[A-Za-z0-9_-]+$")

# Top-level paths the app itself serves. A custom alias equal to one of
# these would either be unreachable (shadowed by the real route) or shadow
# a future route, so it's rejected up front rather than failing silently.
_RESERVED_ALIASES = {"shorten", "health", "docs", "redoc", "openapi.json", "favicon.ico", "analytics"}


class URLCreateRequest(BaseModel):
    original_url: HttpUrl = Field(..., description="The long URL to shorten")
    custom_alias: str | None = Field(
        default=None,
        min_length=3,
        max_length=32,
        description="Optional custom short code; alphanumeric, '-' and '_' only",
    )
    expires_at: datetime | None = Field(
        default=None, description="Optional expiration timestamp (must be in the future)"
    )

    @field_validator("original_url")
    @classmethod
    def validate_url_length(cls, value: HttpUrl) -> HttpUrl:
        if len(str(value)) > settings.MAX_URL_LENGTH:
            raise ValueError(f"original_url must be at most {settings.MAX_URL_LENGTH} characters")
        return value

    @field_validator("custom_alias")
    @classmethod
    def validate_alias_charset(cls, value: str | None) -> str | None:
        if value is not None and not _ALIAS_PATTERN.fullmatch(value):
            raise ValueError("custom_alias may only contain letters, digits, '-' and '_'")
        if value is not None and value.lower() in _RESERVED_ALIASES:
            raise ValueError(f"custom_alias '{value}' is reserved and cannot be used")
        return value

    @field_validator("expires_at")
    @classmethod
    def validate_expiry_in_future(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        if value <= datetime.now(timezone.utc):
            raise ValueError("expires_at must be in the future")
        return value


class URLShortenResponse(BaseModel):
    short_code: str
    short_url: str
    original_url: str
    created_at: datetime
    expires_at: datetime | None = None
