"""Authenticated URL creation, search, sorting and deactivation."""

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query, Request, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.api_errors import APIError
from app.core.config import get_settings
from app.core.database import get_db
from app.core.exceptions import AliasAlreadyExistsError
from app.models.auth import User
from app.models.url import URL
from app.repositories import url_cache_repository
from app.schemas.dashboard import URLListResponse, URLResponse
from app.schemas.url import URLCreateRequest
from app.services import auth, url_service

router = APIRouter(prefix="/api/v1/urls", tags=["URL management"])


def serialize(url: URL) -> URLResponse:
    return URLResponse(
        short_code=url.short_code,
        short_url=f"{get_settings().BASE_URL.rstrip('/')}/{url.short_code}",
        original_url=url.original_url,
        created_at=url.created_at,
        expires_at=url.expires_at,
        is_active=url.is_active,
        click_count=url.click_count or 0,
        is_custom_alias=url.is_custom_alias,
    )


@router.post("", response_model=URLResponse, status_code=status.HTTP_201_CREATED)
def create(payload: URLCreateRequest, user: User = Depends(auth.current_user), db: Session = Depends(get_db)):
    try:
        url = url_service.create_short_url(
            db,
            original_url=str(payload.original_url),
            custom_alias=payload.custom_alias,
            expires_at=payload.expires_at,
            owner_id=user.id,
        )
    except AliasAlreadyExistsError:
        raise APIError(409, "alias_exists", "This custom alias is already in use") from None
    return serialize(url)


@router.get("", response_model=URLListResponse)
def list_urls(
    q: str = Query(default="", max_length=200),
    status_filter: Literal["all", "active", "inactive", "expired"] = Query(default="all", alias="status"),
    sort: Literal["created_at", "click_count", "expires_at", "short_code"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    user: User = Depends(auth.current_user),
    db: Session = Depends(get_db),
):
    now = datetime.now(timezone.utc)
    query = db.query(URL).filter(URL.owner_id == user.id)
    if q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(or_(URL.short_code.ilike(term), URL.original_url.ilike(term)))
    if status_filter == "inactive":
        query = query.filter(URL.is_active.is_(False))
    elif status_filter == "expired":
        query = query.filter(URL.expires_at.is_not(None), URL.expires_at <= now)
    elif status_filter == "active":
        query = query.filter(URL.is_active.is_(True), or_(URL.expires_at.is_(None), URL.expires_at > now))
    total = query.count()
    column = getattr(URL, sort)
    query = query.order_by(column.asc() if order == "asc" else column.desc(), URL.id.desc())
    items = query.offset(offset).limit(limit).all()
    return URLListResponse(items=[serialize(item) for item in items], total=total, limit=limit, offset=offset)


@router.delete("/{short_code}", response_model=URLResponse)
def deactivate(
    short_code: str, request: Request, user: User = Depends(auth.current_user), db: Session = Depends(get_db)
):
    url = db.query(URL).filter(URL.short_code == short_code, URL.owner_id == user.id).first()
    if not url:
        raise APIError(404, "not_found", "Short URL not found")
    url.is_active = False
    db.commit()
    db.refresh(url)
    url_cache_repository.invalidate(request.app.state.redis_sync, short_code)
    return serialize(url)
