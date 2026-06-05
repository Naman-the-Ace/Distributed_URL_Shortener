"""Redis client factories.

Two client flavors exist deliberately:

- create_redis_client(): async client, used by the rate-limit middleware.
  That middleware runs directly on the event loop (ASGI middleware isn't
  thread-pooled the way route handlers are), so blocking Redis I/O there
  would stall every other in-flight request.
- create_sync_redis_client(): sync client, used by the URL cache and click
  tracking. Those run inside the same synchronous, thread-pooled call path
  as the rest of the SQLAlchemy-based service/repository layer, so a sync
  client matches what's already there instead of mixing an async client
  into otherwise-blocking code.

A single connection pool of each kind is created once at app startup (see
the lifespan in app.main) and shared across requests via app.state, rather
than opened per request or as a module-level global with no shutdown hook.
"""

from redis import Redis as SyncRedis
from redis.asyncio import Redis as AsyncRedis

from app.core.config import get_settings


def create_redis_client() -> AsyncRedis:
    settings = get_settings()
    return AsyncRedis.from_url(settings.REDIS_URL, decode_responses=True)


def create_sync_redis_client() -> SyncRedis:
    settings = get_settings()
    return SyncRedis.from_url(settings.REDIS_URL, decode_responses=True)
