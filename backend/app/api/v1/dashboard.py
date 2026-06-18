"""Real PostgreSQL-backed dashboard and analytics queries."""

from collections import Counter
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.api_errors import APIError
from app.core.database import get_db
from app.models.analytics import ClickEvent
from app.models.auth import User
from app.models.url import URL
from app.schemas.dashboard import (
    ActivityPoint,
    AnalyticsResponse,
    BreakdownItem,
    ClickEventResponse,
    OverviewResponse,
    URLPerformance,
)
from app.services import auth
from app.api.v1.url_management import serialize

router = APIRouter(prefix="/api/v1", tags=["dashboard and analytics"])


def _activity(days: int) -> list[ActivityPoint]:
    today = datetime.now(timezone.utc).date()
    return [
        ActivityPoint(bucket=(today - timedelta(days=days - 1 - index)).isoformat(), clicks=0) for index in range(days)
    ]


def _event(item: ClickEvent) -> ClickEventResponse:
    return ClickEventResponse(
        id=item.id,
        event_id=str(item.event_id),
        occurred_at=item.occurred_at,
        referrer=item.referrer,
        referrer_host=item.referrer_host,
        user_agent=item.user_agent,
    )


def _ua_family(value: str | None) -> str:
    text = value or "Unknown"
    for name in ("Edge", "Chrome", "Firefox", "Safari", "curl", "Playwright"):
        if name.lower() in text.lower():
            return name
    return "Other" if value else "Unknown"


@router.get("/stats/overview", response_model=OverviewResponse)
def overview(user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    urls = db.query(URL).filter(URL.owner_id == user.id).all()
    now = datetime.now(timezone.utc)
    today = now.date()
    start = datetime.combine(today - timedelta(days=6), datetime.min.time(), tzinfo=timezone.utc)
    events = (
        db.query(ClickEvent)
        .join(URL, ClickEvent.url_id == URL.id)
        .filter(URL.owner_id == user.id, ClickEvent.occurred_at >= start)
        .all()
    )
    activity = _activity(7)
    counts = Counter(event.occurred_at.date().isoformat() for event in events)
    for point in activity:
        point.clicks = counts[point.bucket]
    recent = sorted(urls, key=lambda item: (item.created_at, item.id), reverse=True)[:5]
    top = sorted(urls, key=lambda item: (item.click_count or 0, item.created_at), reverse=True)[:5]
    return OverviewResponse(
        total_urls=len(urls),
        total_clicks=sum(item.click_count or 0 for item in urls),
        active_urls=sum(1 for item in urls if item.is_active and (not item.expires_at or item.expires_at > now)),
        clicks_today=counts[today.isoformat()],
        activity=activity,
        recent_urls=[serialize(item) for item in recent],
        top_urls=[serialize(item) for item in top],
    )


def analytics_for(
    db: Session, user: User, days: int, limit: int, offset: int, short_code: str | None = None
) -> AnalyticsResponse:
    query = db.query(URL).filter(URL.owner_id == user.id)
    if short_code:
        query = query.filter(URL.short_code == short_code)
    urls = query.all()
    if short_code and not urls:
        raise APIError(404, "not_found", "Short URL not found")
    url_ids = [item.id for item in urls]
    since = datetime.now(timezone.utc) - timedelta(days=days)
    events = []
    if url_ids:
        events = (
            db.query(ClickEvent)
            .filter(ClickEvent.url_id.in_(url_ids), ClickEvent.occurred_at >= since)
            .order_by(ClickEvent.occurred_at.desc(), ClickEvent.id.desc())
            .all()
        )
    activity = _activity(days)
    daily = Counter(event.occurred_at.date().isoformat() for event in events)
    for point in activity:
        point.clicks = daily[point.bucket]
    referrers = Counter(event.referrer_host or "Direct" for event in events)
    agents = Counter(_ua_family(event.user_agent) for event in events)
    selected = urls[0] if short_code else None
    performance = [
        URLPerformance(short_code=item.short_code, original_url=item.original_url, clicks=item.click_count or 0)
        for item in sorted(urls, key=lambda value: value.click_count or 0, reverse=True)[:10]
    ]
    return AnalyticsResponse(
        total_clicks=sum(item.click_count or 0 for item in urls),
        activity=activity,
        referrers=[BreakdownItem(name=name, clicks=count) for name, count in referrers.most_common(8)],
        user_agents=[BreakdownItem(name=name, clicks=count) for name, count in agents.most_common(8)],
        recent_events=[_event(event) for event in events[offset : offset + limit]],
        url_performance=performance,
        url=serialize(selected) if selected else None,
    )


@router.get("/analytics/overview", response_model=AnalyticsResponse)
def analytics_overview(
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(auth.current_user),
    db: Session = Depends(get_db),
):
    return analytics_for(db, user, days, limit, offset)


@router.get("/analytics/urls/{short_code}", response_model=AnalyticsResponse)
def analytics_url(
    short_code: str,
    days: int = Query(default=30, ge=1, le=365),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(auth.current_user),
    db: Session = Depends(get_db),
):
    return analytics_for(db, user, days, limit, offset, short_code)
