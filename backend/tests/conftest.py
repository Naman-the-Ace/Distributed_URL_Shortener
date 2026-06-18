"""Shared pytest fixtures for the backend test suite.

Two deliberate choices about test infrastructure, both fixture-based
rather than requiring a real Postgres/Redis instance to be running:

- Postgres is substituted with an in-memory SQLite engine (via
  SQLAlchemy). This isn't just "close enough" - SQLite's DateTime columns
  don't round-trip timezone info the way Postgres does, which is exactly
  the edge case app.services.url_service._normalize_to_utc defends
  against. Testing against SQLite actually exercises that defensive code
  path; testing only against Postgres would silently never hit it.

- Redis is substituted with fakeredis, WITH the `lupa` extra installed
  (see requirements-dev.txt). Without lupa, fakeredis raises "unknown
  command evalsha" - it can't run the rate limiter's Lua script at all.
  With it, fakeredis actually executes real Lua via an embedded
  interpreter, and (verified empirically before writing these tests)
  correctly preserves the token bucket's atomicity under real concurrent
  asyncio calls. So the concurrency tests in test_rate_limiter.py are
  exercising the same EVALSHA code path the app uses against real Redis,
  not a stubbed-out approximation of it.
"""

import os

# Must happen before any `app.*` import: Settings() requires DATABASE_URL,
# and get_settings() is lru_cache'd, so whatever value is present on the
# first import anywhere in the test process is what sticks for the whole
# run. The value itself is never connected to - app.core.database.engine
# is created from it at import time but nothing queries through it; every
# test gets its own SQLite engine instead (see db_engine below).
os.environ.setdefault("DATABASE_URL", "postgresql+psycopg2://test:test@localhost/test_unused")

import fakeredis
import pytest
from fakeredis import aioredis as fake_aioredis
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

import app.main as main_module
import app.services.analytics_publisher as analytics_publisher
import app.services.url_service as url_service
from app.core.database import Base, get_db


@pytest.fixture()
def db_engine():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    yield engine
    engine.dispose()


@pytest.fixture()
def session_factory(db_engine):
    return sessionmaker(bind=db_engine)


@pytest.fixture()
def db_session(session_factory):
    session = session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def fake_sync_redis():
    client = fakeredis.FakeRedis(decode_responses=True)
    yield client
    client.close()


@pytest.fixture()
def fake_async_redis():
    return fake_aioredis.FakeRedis(decode_responses=True)


@pytest.fixture()
def api_client(session_factory, monkeypatch):
    """A TestClient wired to an isolated in-memory DB and fresh fakeredis
    instances instead of the real Postgres/Redis the app would normally
    use via its lifespan. Each test gets its own fully isolated instances
    (a fresh SQLite engine and fresh fakeredis clients), so nothing about
    cache state, rate-limit buckets, or DB rows leaks between tests.

    Exposes `.session_factory` on the returned client so tests can reach
    into the DB directly for state the API itself can't produce (e.g.
    forcing a link into an already-expired state - there's no "edit
    expiry" endpoint).
    """
    from app.main import app

    def override_get_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    # record_click() opens its own session via SessionLocal rather than
    # FastAPI's DI (see url_service.py), specifically so it stays safe to
    # run from a background task; point it at the same test DB here.
    monkeypatch.setattr(url_service, "SessionLocal", session_factory)
    # Legacy tests exercise the API synchronously. Dedicated worker tests
    # verify the real stream path independently.
    monkeypatch.setattr(
        analytics_publisher,
        "publish_click",
        lambda db, redis, url_id, code, referrer, agent, ip="unknown": url_service.record_click(code, referrer, agent),
    )

    monkeypatch.setattr(main_module, "create_redis_client", lambda: fake_aioredis.FakeRedis(decode_responses=True))
    monkeypatch.setattr(main_module, "create_sync_redis_client", lambda: fakeredis.FakeRedis(decode_responses=True))

    with TestClient(app) as client:
        client.session_factory = session_factory
        yield client

    app.dependency_overrides.clear()
