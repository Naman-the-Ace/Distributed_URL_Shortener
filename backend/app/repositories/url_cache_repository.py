"""Cache-aside storage for resolved URL lookups.

Populated lazily on a Postgres read (see url_service.resolve_short_code),
never on write — the app decides what gets cached, on read, per
docs/architecture.md's caching strategy. A Redis failure here degrades to
"no cache" (return None / skip the write) rather than raising, so an
outage in Redis falls back to Postgres instead of breaking redirects.
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime

from redis import Redis
from redis.exceptions import RedisError

logger = logging.getLogger("url_shortener.url_cache")

_KEY_PREFIX = "url_cache:"


@dataclass(frozen=True)
class CachedURL:
    original_url: str
    expires_at: datetime | None
    is_active: bool
    url_id: int = 0


def _key(short_code: str) -> str:
    return f"{_KEY_PREFIX}{short_code}"


def get(redis_client: Redis, short_code: str) -> CachedURL | None:
    try:
        raw = redis_client.get(_key(short_code))
    except RedisError:
        logger.error("Redis GET failed for url cache; falling back to database", exc_info=True)
        return None

    if raw is None:
        return None

    # redis-py's own type stubs declare .get()'s return as
    # Awaitable[Any] | Any regardless of sync vs. async client, so mypy
    # sees a possible Awaitable here even though this is always the sync
    # client at runtime.
    try:
        data = json.loads(raw)  # type: ignore[arg-type]
        expires_at = datetime.fromisoformat(data["expires_at"]) if data["expires_at"] else None
        return CachedURL(
            original_url=data["original_url"],
            expires_at=expires_at,
            is_active=data["is_active"],
            url_id=int(data.get("url_id", 0)),
        )
    except (KeyError, TypeError, ValueError, json.JSONDecodeError):
        logger.warning("Discarding malformed cache entry for %s", short_code)
        try:
            redis_client.delete(_key(short_code))
        except RedisError:
            pass
        return None


def set(
    redis_client: Redis,
    short_code: str,
    *,
    original_url: str,
    expires_at: datetime | None,
    is_active: bool,
    ttl_seconds: int,
    url_id: int = 0,
) -> None:
    payload = json.dumps(
        {
            "original_url": original_url,
            "expires_at": expires_at.isoformat() if expires_at else None,
            "is_active": is_active,
            "url_id": url_id,
        }
    )
    try:
        redis_client.set(_key(short_code), payload, ex=ttl_seconds)
    except RedisError:
        logger.error("Redis SET failed for url cache; continuing without caching this entry", exc_info=True)


def invalidate(redis_client: Redis, short_code: str) -> None:
    try:
        redis_client.delete(_key(short_code))
    except RedisError:
        logger.error("Redis DELETE failed during cache invalidation", exc_info=True)
