"""Business logic for creating, resolving, and tracking shortened URLs."""

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from redis import Redis
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import (
    AliasAlreadyExistsError,
    ShortCodeGenerationError,
    ShortCodeNotFoundError,
    ShortURLExpiredError,
)
from app.models.url import URL
from app.models.url_access_log import URLAccessLog
from app.repositories import access_log_repository, url_cache_repository, url_repository
from app.utils.base62 import generate_short_code

settings = get_settings()
logger = logging.getLogger("url_shortener.url_service")

_MAX_GENERATION_ATTEMPTS = 5


def create_short_url(
    db: Session,
    *,
    original_url: str,
    custom_alias: str | None,
    expires_at: datetime | None,
    owner_id: int | None = None,
) -> URL:
    if custom_alias is not None:
        if url_repository.exists_by_short_code(db, custom_alias):
            raise AliasAlreadyExistsError(f"Alias '{custom_alias}' is already in use")
        try:
            return url_repository.create(
                db,
                short_code=custom_alias,
                original_url=original_url,
                custom_alias=custom_alias,
                expires_at=expires_at,
                owner_id=owner_id,
            )
        except IntegrityError:
            # Lost a race against a concurrent request that claimed the
            # same alias between our existence check and the insert.
            db.rollback()
            raise AliasAlreadyExistsError(f"Alias '{custom_alias}' is already in use") from None

    for _ in range(_MAX_GENERATION_ATTEMPTS):
        candidate = generate_short_code(settings.SHORT_CODE_LENGTH)
        if url_repository.exists_by_short_code(db, candidate):
            continue
        try:
            return url_repository.create(
                db,
                short_code=candidate,
                original_url=original_url,
                custom_alias=None,
                expires_at=expires_at,
                owner_id=owner_id,
            )
        except IntegrityError:
            # Another request generated the same code first; try again
            # with a fresh random candidate.
            db.rollback()
            continue

    raise ShortCodeGenerationError(f"Failed to generate a unique short code after {_MAX_GENERATION_ATTEMPTS} attempts")


def _normalize_to_utc(value: datetime) -> datetime:
    # Values are always stored in UTC; some backends (e.g. SQLite, used in
    # tests) don't round-trip tzinfo the way Postgres does, so normalize
    # before comparing to avoid a naive/aware TypeError.
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _raise_if_unavailable(short_code: str, *, is_active: bool, expires_at: datetime | None) -> None:
    if not is_active:
        raise ShortURLExpiredError(f"Short code '{short_code}' has been deactivated")
    if expires_at is not None and _normalize_to_utc(expires_at) <= datetime.now(timezone.utc):
        raise ShortURLExpiredError(f"Short code '{short_code}' has expired")


def _cache_ttl_seconds(expires_at: datetime | None) -> int:
    if expires_at is None:
        return settings.URL_CACHE_TTL_SECONDS
    seconds_until_expiry = (_normalize_to_utc(expires_at) - datetime.now(timezone.utc)).total_seconds()
    return max(1, min(settings.URL_CACHE_TTL_SECONDS, int(seconds_until_expiry)))


@dataclass(frozen=True)
class URLResolution:
    original_url: str
    url_id: int
    cache_hit: bool


def resolve_short_code_details(db: Session, redis_client: Redis, short_code: str) -> URLResolution:
    cached = url_cache_repository.get(redis_client, short_code)
    if cached is not None:
        _raise_if_unavailable(short_code, is_active=cached.is_active, expires_at=cached.expires_at)
        return URLResolution(cached.original_url, cached.url_id, True)

    url = url_repository.get_by_short_code(db, short_code)
    if url is None:
        raise ShortCodeNotFoundError(f"Short code '{short_code}' not found")
    _raise_if_unavailable(short_code, is_active=url.is_active, expires_at=url.expires_at)
    url_cache_repository.set(
        redis_client,
        short_code,
        original_url=url.original_url,
        expires_at=url.expires_at,
        is_active=url.is_active,
        ttl_seconds=_cache_ttl_seconds(url.expires_at),
        url_id=url.id,
    )
    return URLResolution(url.original_url, url.id, False)


def resolve_short_code(db: Session, redis_client: Redis, short_code: str) -> str:
    """Compatibility wrapper returning only the destination URL."""
    return resolve_short_code_details(db, redis_client, short_code).original_url


def record_click(short_code: str, referrer: str | None, user_agent: str | None) -> None:
    """Persist a click log entry. Meant to run as a FastAPI BackgroundTask,
    i.e. after the redirect response has already been sent, so it opens its
    own DB session rather than reusing the request's (which the caller may
    no longer hold open by the time this runs).

    Best-effort: a logging failure must never surface to the client, since
    by the time this runs the response is already gone.
    """
    db = SessionLocal()
    try:
        access_log_repository.create(db, short_code=short_code, referrer=referrer, user_agent=user_agent)
    except Exception:
        logger.error("Failed to record click for short code '%s'", short_code, exc_info=True)
    finally:
        db.close()


@dataclass(frozen=True)
class AnalyticsResult:
    short_code: str
    original_url: str
    created_at: datetime
    total_clicks: int
    recent_accesses: list[URLAccessLog]


def get_analytics(db: Session, short_code: str, limit: int) -> AnalyticsResult:
    # Deliberately does not check is_active/expiry: a link's stats should
    # stay viewable after it stops redirecting, not disappear with it.
    url = url_repository.get_by_short_code(db, short_code)
    if url is None:
        raise ShortCodeNotFoundError(f"Short code '{short_code}' not found")

    return AnalyticsResult(
        short_code=url.short_code,
        original_url=url.original_url,
        created_at=url.created_at,
        total_clicks=access_log_repository.count_by_short_code(db, short_code),
        recent_accesses=access_log_repository.get_recent(db, short_code, limit),
    )
