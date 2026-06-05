"""Direct tests of the small infrastructure pieces in app.core.

These call the real production factories/generators rather than the test
fixtures that stand in for them elsewhere - safe to do because none of
them perform network I/O until a command is actually sent (SQLAlchemy
Sessions and redis-py clients both connect lazily), so this doesn't
require a real Postgres or Redis to be reachable.
"""

from redis import Redis as SyncRedis
from redis.asyncio import Redis as AsyncRedis
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.redis_client import create_redis_client, create_sync_redis_client


def test_get_db_yields_a_session_and_closes_it_on_generator_close():
    generator = get_db()
    db = next(generator)
    assert isinstance(db, Session)

    closed = {"called": False}
    original_close = db.close
    db.close = lambda: (closed.__setitem__("called", True), original_close())[1]

    generator.close()  # triggers the generator's `finally: db.close()`
    assert closed["called"] is True


def test_create_sync_redis_client_returns_a_sync_client():
    client = create_sync_redis_client()
    try:
        assert isinstance(client, SyncRedis)
    finally:
        client.close()


async def test_create_redis_client_returns_an_async_client():
    client = create_redis_client()
    try:
        assert isinstance(client, AsyncRedis)
    finally:
        await client.aclose()
