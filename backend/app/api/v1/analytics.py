"""HTTP routes for per-short-code click analytics."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.analytics import AccessLogEntry, AnalyticsResponse
from app.services import url_service

router = APIRouter(tags=["analytics"])
settings = get_settings()


@router.get("/analytics/{short_code}", response_model=AnalyticsResponse)
def get_url_analytics(
    short_code: str,
    limit: int = Query(default=20, ge=1, le=settings.ANALYTICS_MAX_RECENT_ACCESSES),
    db: Session = Depends(get_db),
) -> AnalyticsResponse:
    result = url_service.get_analytics(db, short_code, limit)
    return AnalyticsResponse(
        short_code=result.short_code,
        original_url=result.original_url,
        created_at=result.created_at,
        total_clicks=result.total_clicks,
        # Explicit per-item conversion (rather than passing the ORM list
        # straight through) keeps the declared types honest: AccessLogEntry
        # has from_attributes=True precisely to make this conversion work.
        recent_accesses=[AccessLogEntry.model_validate(a) for a in result.recent_accesses],
    )
