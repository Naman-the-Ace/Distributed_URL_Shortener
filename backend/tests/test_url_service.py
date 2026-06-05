from datetime import datetime, timedelta, timezone

import pytest

from app.core.config import get_settings
from app.core.exceptions import (
    AliasAlreadyExistsError,
    ShortCodeGenerationError,
    ShortCodeNotFoundError,
    ShortURLExpiredError,
)
from app.repositories import access_log_repository, url_cache_repository, url_repository
from app.services import url_service


class TestCreateShortUrl:
    def test_generates_code_of_configured_length(self, db_session):
        url = url_service.create_short_url(
            db_session, original_url="https://example.com", custom_alias=None, expires_at=None
        )
        assert len(url.short_code) == get_settings().SHORT_CODE_LENGTH

    def test_uses_custom_alias_as_short_code(self, db_session):
        url = url_service.create_short_url(
            db_session, original_url="https://example.com", custom_alias="my-alias", expires_at=None
        )
        assert url.short_code == "my-alias"
        assert url.custom_alias == "my-alias"

    def test_duplicate_alias_raises_conflict(self, db_session):
        url_service.create_short_url(
            db_session, original_url="https://example.com", custom_alias="taken", expires_at=None
        )
        with pytest.raises(AliasAlreadyExistsError):
            url_service.create_short_url(
                db_session, original_url="https://example.com/other", custom_alias="taken", expires_at=None
            )

    def test_retries_generation_on_collision(self, db_session, monkeypatch):
        codes = iter(["AAAAAAA", "AAAAAAA", "BBBBBBB"])
        monkeypatch.setattr(url_service, "generate_short_code", lambda length: next(codes))
        url_repository.create(
            db_session,
            short_code="AAAAAAA",
            original_url="https://example.com/existing",
            custom_alias=None,
            expires_at=None,
        )

        url = url_service.create_short_url(
            db_session, original_url="https://example.com/new", custom_alias=None, expires_at=None
        )
        assert url.short_code == "BBBBBBB"

    def test_raises_after_exhausting_generation_attempts(self, db_session, monkeypatch):
        monkeypatch.setattr(url_service, "generate_short_code", lambda length: "COLLIDE")
        url_repository.create(
            db_session,
            short_code="COLLIDE",
            original_url="https://example.com/existing",
            custom_alias=None,
            expires_at=None,
        )

        with pytest.raises(ShortCodeGenerationError):
            url_service.create_short_url(
                db_session, original_url="https://example.com/new", custom_alias=None, expires_at=None
            )

    def test_alias_integrity_error_from_a_lost_race_is_reported_as_conflict(self, db_session, monkeypatch):
        # exists_by_short_code passed (alias looked free), but another
        # request claims it before our insert commits - the DB's unique
        # constraint is the real backstop, surfaced here as IntegrityError.
        def raise_integrity_error(*args, **kwargs):
            from sqlalchemy.exc import IntegrityError

            raise IntegrityError("insert", {}, Exception("unique violation"))

        monkeypatch.setattr(url_service.url_repository, "create", raise_integrity_error)

        with pytest.raises(AliasAlreadyExistsError):
            url_service.create_short_url(
                db_session, original_url="https://example.com", custom_alias="taken-mid-flight", expires_at=None
            )
        # The session must still be usable afterward - rollback() was
        # called, not left in a failed-transaction state.
        assert url_repository.exists_by_short_code(db_session, "taken-mid-flight") is False

    def test_generation_collision_from_a_lost_race_retries_with_a_new_code(self, db_session, monkeypatch):
        from sqlalchemy.exc import IntegrityError

        codes = iter(["AAAAAAA", "BBBBBBB"])
        monkeypatch.setattr(url_service, "generate_short_code", lambda length: next(codes))

        original_create = url_repository.create
        calls = {"n": 0}

        def flaky_create(db, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise IntegrityError("insert", {}, Exception("unique violation"))
            return original_create(db, **kwargs)

        monkeypatch.setattr(url_service.url_repository, "create", flaky_create)

        url = url_service.create_short_url(
            db_session, original_url="https://example.com", custom_alias=None, expires_at=None
        )
        assert url.short_code == "BBBBBBB"
        assert calls["n"] == 2

    def test_stores_expiry(self, db_session):
        future = datetime.now(timezone.utc) + timedelta(days=1)
        url = url_service.create_short_url(
            db_session, original_url="https://example.com", custom_alias=None, expires_at=future
        )
        # SQLite (unlike Postgres) doesn't round-trip tzinfo, so the value
        # read back after refresh() may come back naive even though it was
        # written as UTC-aware - compare the moment in time, not tzinfo.
        stored = url.expires_at if url.expires_at.tzinfo else url.expires_at.replace(tzinfo=timezone.utc)
        assert stored == future


class TestResolveShortCode:
    def test_cache_miss_reads_db_and_populates_cache(self, db_session, fake_sync_redis):
        url = url_service.create_short_url(
            db_session, original_url="https://example.com/x", custom_alias=None, expires_at=None
        )

        result = url_service.resolve_short_code(db_session, fake_sync_redis, url.short_code)
        assert result == "https://example.com/x"
        assert fake_sync_redis.get(f"url_cache:{url.short_code}") is not None

    def test_cache_hit_skips_database(self, db_session, fake_sync_redis, monkeypatch):
        url = url_service.create_short_url(
            db_session, original_url="https://example.com/x", custom_alias=None, expires_at=None
        )
        url_service.resolve_short_code(db_session, fake_sync_redis, url.short_code)  # populate cache

        calls = []
        original = url_repository.get_by_short_code

        def counting(db, short_code):
            calls.append(short_code)
            return original(db, short_code)

        monkeypatch.setattr(url_service.url_repository, "get_by_short_code", counting)

        result = url_service.resolve_short_code(db_session, fake_sync_redis, url.short_code)
        assert result == "https://example.com/x"
        assert calls == []  # never touched Postgres on the cache hit

    def test_unknown_code_raises_not_found(self, db_session, fake_sync_redis):
        with pytest.raises(ShortCodeNotFoundError):
            url_service.resolve_short_code(db_session, fake_sync_redis, "nope")

    def test_inactive_url_raises_expired_from_database(self, db_session, fake_sync_redis):
        url = url_repository.create(
            db_session, short_code="deactivated", original_url="https://example.com", custom_alias=None, expires_at=None
        )
        url.is_active = False
        db_session.commit()

        with pytest.raises(ShortURLExpiredError):
            url_service.resolve_short_code(db_session, fake_sync_redis, "deactivated")

    def test_past_expiry_raises_expired_from_database(self, db_session, fake_sync_redis):
        past = datetime.now(timezone.utc) - timedelta(hours=1)
        url_repository.create(
            db_session, short_code="expired", original_url="https://example.com", custom_alias=None, expires_at=past
        )

        with pytest.raises(ShortURLExpiredError):
            url_service.resolve_short_code(db_session, fake_sync_redis, "expired")

    def test_expiry_is_also_enforced_when_served_from_cache(self, db_session, fake_sync_redis):
        # Simulates a link that was cached while valid and has since
        # expired: the cached copy alone must be enough to reject it,
        # without needing to re-check Postgres.
        past = datetime.now(timezone.utc) - timedelta(seconds=1)
        url_cache_repository.set(
            fake_sync_redis,
            "expired-cached",
            original_url="https://example.com",
            expires_at=past,
            is_active=True,
            ttl_seconds=60,
        )

        with pytest.raises(ShortURLExpiredError):
            url_service.resolve_short_code(db_session, fake_sync_redis, "expired-cached")

    def test_deactivation_is_also_enforced_when_served_from_cache(self, db_session, fake_sync_redis):
        url_cache_repository.set(
            fake_sync_redis,
            "deactivated-cached",
            original_url="https://example.com",
            expires_at=None,
            is_active=False,
            ttl_seconds=60,
        )

        with pytest.raises(ShortURLExpiredError):
            url_service.resolve_short_code(db_session, fake_sync_redis, "deactivated-cached")

    def test_cache_ttl_is_capped_at_expiry(self, db_session, fake_sync_redis):
        soon = datetime.now(timezone.utc) + timedelta(seconds=5)
        url_repository.create(
            db_session,
            short_code="soon-expiring",
            original_url="https://example.com",
            custom_alias=None,
            expires_at=soon,
        )

        url_service.resolve_short_code(db_session, fake_sync_redis, "soon-expiring")
        ttl = fake_sync_redis.ttl("url_cache:soon-expiring")
        assert 0 < ttl <= 5

    def test_cache_ttl_falls_back_to_default_when_no_expiry(self, db_session, fake_sync_redis):
        url_repository.create(
            db_session, short_code="no-expiry", original_url="https://example.com", custom_alias=None, expires_at=None
        )

        url_service.resolve_short_code(db_session, fake_sync_redis, "no-expiry")
        ttl = fake_sync_redis.ttl("url_cache:no-expiry")
        assert ttl == get_settings().URL_CACHE_TTL_SECONDS


class TestRecordClick:
    def test_persists_referrer_and_user_agent(self, db_session, monkeypatch, session_factory):
        monkeypatch.setattr(url_service, "SessionLocal", session_factory)

        url_service.record_click("abc", "https://google.com", "test-agent")

        recent = access_log_repository.get_recent(db_session, "abc", limit=10)
        assert len(recent) == 1
        assert recent[0].referrer == "https://google.com"
        assert recent[0].user_agent == "test-agent"

    def test_persists_when_referrer_and_user_agent_are_absent(self, db_session, monkeypatch, session_factory):
        monkeypatch.setattr(url_service, "SessionLocal", session_factory)

        url_service.record_click("abc", None, None)

        recent = access_log_repository.get_recent(db_session, "abc", limit=10)
        assert recent[0].referrer is None
        assert recent[0].user_agent is None

    def test_swallows_failures_instead_of_raising(self, monkeypatch, session_factory):
        monkeypatch.setattr(url_service, "SessionLocal", session_factory)

        def boom(*args, **kwargs):
            raise RuntimeError("db exploded")

        monkeypatch.setattr(url_service.access_log_repository, "create", boom)

        url_service.record_click("abc", None, None)  # must not raise


class TestGetAnalytics:
    def test_returns_count_and_recent_accesses(self, db_session):
        url = url_service.create_short_url(
            db_session, original_url="https://example.com", custom_alias=None, expires_at=None
        )
        for i in range(3):
            access_log_repository.create(db_session, short_code=url.short_code, referrer=None, user_agent=f"ua{i}")

        result = url_service.get_analytics(db_session, url.short_code, limit=10)
        assert result.total_clicks == 3
        assert len(result.recent_accesses) == 3
        assert result.original_url == "https://example.com"

    def test_unknown_short_code_raises_not_found(self, db_session):
        with pytest.raises(ShortCodeNotFoundError):
            url_service.get_analytics(db_session, "nope", limit=10)

    def test_works_for_expired_url_without_raising(self, db_session):
        past = datetime.now(timezone.utc) - timedelta(days=1)
        url_repository.create(
            db_session, short_code="expired", original_url="https://example.com", custom_alias=None, expires_at=past
        )
        result = url_service.get_analytics(db_session, "expired", limit=10)
        assert result.total_clicks == 0

    def test_works_for_deactivated_url_without_raising(self, db_session):
        url = url_repository.create(
            db_session, short_code="deactivated", original_url="https://example.com", custom_alias=None, expires_at=None
        )
        url.is_active = False
        db_session.commit()

        result = url_service.get_analytics(db_session, "deactivated", limit=10)
        assert result.total_clicks == 0

    def test_respects_limit(self, db_session):
        url = url_service.create_short_url(
            db_session, original_url="https://example.com", custom_alias=None, expires_at=None
        )
        for _ in range(5):
            access_log_repository.create(db_session, short_code=url.short_code, referrer=None, user_agent=None)

        result = url_service.get_analytics(db_session, url.short_code, limit=2)
        assert result.total_clicks == 5
        assert len(result.recent_accesses) == 2
