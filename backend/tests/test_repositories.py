from datetime import datetime, timedelta, timezone

import redis

from app.repositories import access_log_repository, url_cache_repository, url_repository


class TestUrlRepository:
    def test_create_and_get_round_trip(self, db_session):
        created = url_repository.create(
            db_session,
            short_code="abc1234",
            original_url="https://example.com",
            custom_alias=None,
            expires_at=None,
        )
        assert created.id is not None

        fetched = url_repository.get_by_short_code(db_session, "abc1234")
        assert fetched.original_url == "https://example.com"
        assert fetched.is_active is True

    def test_get_by_short_code_returns_none_when_missing(self, db_session):
        assert url_repository.get_by_short_code(db_session, "nope") is None

    def test_exists_by_short_code(self, db_session):
        assert url_repository.exists_by_short_code(db_session, "xyz") is False
        url_repository.create(
            db_session, short_code="xyz", original_url="https://example.com", custom_alias=None, expires_at=None
        )
        assert url_repository.exists_by_short_code(db_session, "xyz") is True

    def test_custom_alias_is_stored_separately_from_short_code(self, db_session):
        created = url_repository.create(
            db_session,
            short_code="my-alias",
            original_url="https://example.com",
            custom_alias="my-alias",
            expires_at=None,
        )
        assert created.short_code == "my-alias"
        assert created.custom_alias == "my-alias"


class TestAccessLogRepository:
    def test_count_and_recent_ordering_with_same_timestamp_tiebreak(self, db_session):
        # Regression test: same-second timestamps (very plausible under
        # bursty traffic) must still order deterministically by id, not
        # rely on accessed_at alone breaking ties.
        for i in range(3):
            access_log_repository.create(db_session, short_code="abc", referrer=f"ref{i}", user_agent="ua")

        assert access_log_repository.count_by_short_code(db_session, "abc") == 3
        recent = access_log_repository.get_recent(db_session, "abc", limit=10)
        assert [r.referrer for r in recent] == ["ref2", "ref1", "ref0"]

    def test_get_recent_respects_limit(self, db_session):
        for _ in range(5):
            access_log_repository.create(db_session, short_code="abc", referrer=None, user_agent=None)
        assert len(access_log_repository.get_recent(db_session, "abc", limit=2)) == 2

    def test_count_and_recent_are_scoped_to_short_code(self, db_session):
        access_log_repository.create(db_session, short_code="a", referrer=None, user_agent=None)
        access_log_repository.create(db_session, short_code="b", referrer=None, user_agent=None)
        access_log_repository.create(db_session, short_code="b", referrer=None, user_agent=None)

        assert access_log_repository.count_by_short_code(db_session, "a") == 1
        assert access_log_repository.count_by_short_code(db_session, "b") == 2
        assert len(access_log_repository.get_recent(db_session, "a", limit=10)) == 1

    def test_count_for_short_code_with_no_logs_is_zero(self, db_session):
        assert access_log_repository.count_by_short_code(db_session, "never-clicked") == 0
        assert access_log_repository.get_recent(db_session, "never-clicked", limit=10) == []


class TestUrlCacheRepository:
    def test_set_then_get_round_trip(self, fake_sync_redis):
        expires = datetime.now(timezone.utc) + timedelta(hours=1)
        url_cache_repository.set(
            fake_sync_redis,
            "abc",
            original_url="https://example.com",
            expires_at=expires,
            is_active=True,
            ttl_seconds=60,
        )
        cached = url_cache_repository.get(fake_sync_redis, "abc")
        assert cached.original_url == "https://example.com"
        assert cached.is_active is True
        assert cached.expires_at == expires

    def test_get_returns_none_when_absent(self, fake_sync_redis):
        assert url_cache_repository.get(fake_sync_redis, "missing") is None

    def test_set_with_no_expiry_round_trips_none(self, fake_sync_redis):
        url_cache_repository.set(
            fake_sync_redis,
            "abc",
            original_url="https://example.com",
            expires_at=None,
            is_active=True,
            ttl_seconds=60,
        )
        cached = url_cache_repository.get(fake_sync_redis, "abc")
        assert cached.expires_at is None

    def test_inactive_state_round_trips(self, fake_sync_redis):
        url_cache_repository.set(
            fake_sync_redis,
            "abc",
            original_url="https://example.com",
            expires_at=None,
            is_active=False,
            ttl_seconds=60,
        )
        cached = url_cache_repository.get(fake_sync_redis, "abc")
        assert cached.is_active is False

    def test_get_fails_open_on_redis_error(self, monkeypatch, fake_sync_redis):
        def boom(*args, **kwargs):
            raise redis.exceptions.ConnectionError("down")

        monkeypatch.setattr(fake_sync_redis, "get", boom)
        assert url_cache_repository.get(fake_sync_redis, "abc") is None

    def test_set_fails_open_on_redis_error(self, monkeypatch, fake_sync_redis):
        def boom(*args, **kwargs):
            raise redis.exceptions.ConnectionError("down")

        monkeypatch.setattr(fake_sync_redis, "set", boom)
        # Must not raise - a cache write failure should never break the
        # caller, which already has the data it needs from Postgres.
        url_cache_repository.set(
            fake_sync_redis,
            "abc",
            original_url="https://example.com",
            expires_at=None,
            is_active=True,
            ttl_seconds=60,
        )
