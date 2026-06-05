"""HTTP routes for creating and resolving shortened URLs."""

from fastapi import APIRouter, BackgroundTasks, Depends, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.schemas.url import URLCreateRequest, URLShortenResponse
from app.services import url_service

router = APIRouter(tags=["urls"])
settings = get_settings()


@router.post("/shorten", response_model=URLShortenResponse, status_code=status.HTTP_201_CREATED)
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
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> RedirectResponse:
    original_url = url_service.resolve_short_code(db, request.app.state.redis_sync, short_code)

    # Logged after the redirect is already decided, and scheduled to run
    # after the response is sent, so a slow or failing log write never
    # adds latency to (or breaks) the redirect itself.
    background_tasks.add_task(
        url_service.record_click,
        short_code,
        request.headers.get("referer"),  # "referer" is the actual HTTP header spelling
        request.headers.get("user-agent"),
    )

    return RedirectResponse(url=original_url, status_code=status.HTTP_307_TEMPORARY_REDIRECT)
