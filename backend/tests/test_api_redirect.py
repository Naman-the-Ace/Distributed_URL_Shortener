from datetime import datetime, timedelta, timezone

import redis

from app.repositories import url_repository
from app.services import url_service


class TestRedirectEndpoint:
    def test_redirects_to_original_url(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/target"})
        code = create.json()["short_code"]

        resp = api_client.get(f"/{code}", follow_redirects=False)

        assert resp.status_code == 307
        assert resp.headers["location"] == "https://example.com/target"

    def test_unknown_code_returns_404(self, api_client):
        resp = api_client.get("/no-such-code", follow_redirects=False)
        assert resp.status_code == 404

    def test_expired_code_returns_410(self, api_client):
        create = api_client.post(
            "/shorten", json={"original_url": "https://example.com", "expires_at": "2099-01-01T00:00:00Z"}
        )
        code = create.json()["short_code"]

        # No "edit expiry" endpoint exists, so force it directly in the DB.
        db = api_client.session_factory()
        url = url_repository.get_by_short_code(db, code)
        url.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        db.close()

        resp = api_client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code == 410

    def test_deactivated_code_returns_410(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com"})
        code = create.json()["short_code"]

        db = api_client.session_factory()
        url = url_repository.get_by_short_code(db, code)
        url.is_active = False
        db.commit()
        db.close()

        resp = api_client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code == 410

    def test_second_redirect_is_served_from_cache_not_database(self, api_client, monkeypatch):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/cache-me"})
        code = create.json()["short_code"]

        first = api_client.get(f"/{code}", follow_redirects=False)  # populates the cache
        assert first.status_code == 307

        calls = []
        original = url_repository.get_by_short_code

        def counting(db, short_code):
            calls.append(short_code)
            return original(db, short_code)

        monkeypatch.setattr(url_service.url_repository, "get_by_short_code", counting)

        second = api_client.get(f"/{code}", follow_redirects=False)
        assert second.status_code == 307
        assert calls == []  # cache hit; Postgres was never touched

    def test_redirect_survives_the_cache_being_completely_unreachable(self, api_client, monkeypatch):
        from app.main import app

        create = api_client.post("/shorten", json={"original_url": "https://example.com/resilient"})
        code = create.json()["short_code"]

        def boom(*args, **kwargs):
            raise redis.exceptions.ConnectionError("redis is down")

        # Break the actual Redis client the cache repository calls into
        # (not the repository function itself), so its own internal
        # fail-open handling is what's under test, not bypassed by mocking
        # above it.
        monkeypatch.setattr(app.state.redis_sync, "get", boom)
        monkeypatch.setattr(app.state.redis_sync, "set", boom)

        resp = api_client.get(f"/{code}", follow_redirects=False)
        assert resp.status_code == 307  # falls back to Postgres, doesn't fail the request
        assert resp.headers["location"] == "https://example.com/resilient"

    def test_redirect_records_a_click_with_referrer_and_user_agent(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/tracked"})
        code = create.json()["short_code"]

        api_client.get(
            f"/{code}",
            follow_redirects=False,
            headers={"Referer": "https://google.com", "User-Agent": "pytest-agent"},
        )

        analytics = api_client.get(f"/analytics/{code}").json()
        assert analytics["total_clicks"] == 1
        assert analytics["recent_accesses"][0]["referrer"] == "https://google.com"
        assert analytics["recent_accesses"][0]["user_agent"] == "pytest-agent"

    def test_multiple_redirects_each_record_a_click(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/multi"})
        code = create.json()["short_code"]

        for _ in range(3):
            api_client.get(f"/{code}", follow_redirects=False)

        analytics = api_client.get(f"/analytics/{code}").json()
        assert analytics["total_clicks"] == 3

    def test_not_found_and_expired_lookups_do_not_record_clicks(self, api_client):
        create = api_client.post(
            "/shorten", json={"original_url": "https://example.com", "expires_at": "2099-01-01T00:00:00Z"}
        )
        code = create.json()["short_code"]

        db = api_client.session_factory()
        url = url_repository.get_by_short_code(db, code)
        url.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        db.close()

        api_client.get("/no-such-code", follow_redirects=False)  # 404
        api_client.get(f"/{code}", follow_redirects=False)  # 410

        analytics = api_client.get(f"/analytics/{code}").json()
        assert analytics["total_clicks"] == 0
