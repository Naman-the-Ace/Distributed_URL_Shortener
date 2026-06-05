"""Pydantic response schemas for the analytics API."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class AccessLogEntry(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    accessed_at: datetime
    referrer: str | None = None
    user_agent: str | None = None


class AnalyticsResponse(BaseModel):
    short_code: str
    original_url: str
    created_at: datetime
    total_clicks: int
    recent_accesses: list[AccessLogEntry]
