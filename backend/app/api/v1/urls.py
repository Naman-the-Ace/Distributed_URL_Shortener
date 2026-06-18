"""HTTP routes for creating and resolving shortened URLs."""

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.url import URLCreateRequest, URLShortenResponse
from app.services import analytics_publisher, url_service

router = APIRouter(tags=["urls"])
settings = get_settings()


@router.post("/shorten", response_model=URLShortenResponse, status_code=status.HTTP_201_CREATED)
@router.post("/api/v1/shorten", response_model=URLShortenResponse, status_code=status.HTTP_201_CREATED)
def shorten_url(payload: URLCreateRequest, db: Session = Depends(get_db)) -> URLShortenResponse:
    url = url_service.create_short_url(
        db,
        original_url=str(payload.original_url),
        custom_alias=payload.custom_alias,
        expires_at=payload.expires_at,
    )
    return URLShortenResponse(
        short_code=url.short_code,
        short_url=f"{settings.BASE_URL.rstrip('/')}/{url.short_code}",
        original_url=url.original_url,
        created_at=url.created_at,
        expires_at=url.expires_at,
    )


@router.get("/{short_code}", status_code=status.HTTP_307_TEMPORARY_REDIRECT)
def redirect_to_original(
    short_code: str,
    request: Request,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    resolution = url_service.resolve_short_code_details(db, request.app.state.redis_sync, short_code)
    # Only a fast durable enqueue is on the request path. PostgreSQL click
    # persistence, rollups and retries run in the dedicated consumer.
    analytics_publisher.publish_click(
        db,
        request.app.state.redis_sync,
        resolution.url_id,
        short_code,
        request.headers.get("referer"),
        request.headers.get("user-agent"),
        request.client.host if request.client else "unknown",
    )
    return RedirectResponse(url=resolution.original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
