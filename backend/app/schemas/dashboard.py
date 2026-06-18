"""Structured contracts for authenticated URL and analytics APIs."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.url import URLCreateRequest


class URLResponse(BaseModel):
    short_code: str
    short_url: str
    original_url: str
    created_at: datetime
    expires_at: datetime | None
    is_active: bool
    click_count: int
    is_custom_alias: bool


class URLListResponse(BaseModel):
    items: list[URLResponse]
    total: int
    limit: int
    offset: int


class ActivityPoint(BaseModel):
    bucket: str
    clicks: int


class OverviewResponse(BaseModel):
    total_urls: int
    total_clicks: int
    active_urls: int
    clicks_today: int
    activity: list[ActivityPoint]
    recent_urls: list[URLResponse]
    top_urls: list[URLResponse]


class ClickEventResponse(BaseModel):
    id: int
    event_id: str
    occurred_at: datetime
    referrer: str | None
    referrer_host: str | None
    user_agent: str | None


class BreakdownItem(BaseModel):
    name: str
    clicks: int


class URLPerformance(BaseModel):
    short_code: str
    original_url: str
    clicks: int


class AnalyticsResponse(BaseModel):
    total_clicks: int
    activity: list[ActivityPoint]
    referrers: list[BreakdownItem]
    user_agents: list[BreakdownItem]
    recent_events: list[ClickEventResponse]
    url_performance: list[URLPerformance]
    url: URLResponse | None = None


class AnalyticsQuery(BaseModel):
    days: int = Field(default=30, ge=1, le=365)
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)


class ServiceHealth(BaseModel):
    name: str
    status: Literal["healthy", "degraded"]
    latency_ms: float


class SystemStatusResponse(BaseModel):
    status: Literal["healthy", "degraded"]
    services: list[ServiceHealth]
    instance: str
    timestamp: datetime


__all__ = ["URLCreateRequest"]
