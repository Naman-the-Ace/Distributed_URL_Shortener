from datetime import datetime, timedelta, timezone

from app.repositories import url_repository


class TestAnalyticsEndpoint:
    def test_returns_stats_for_an_existing_code(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/a"})
        code = create.json()["short_code"]
        api_client.get(f"/{code}", follow_redirects=False)
        api_client.get(f"/{code}", follow_redirects=False)

        resp = api_client.get(f"/analytics/{code}")

        assert resp.status_code == 200
        body = resp.json()
        assert body["short_code"] == code
        assert body["original_url"] == "https://example.com/a"
        assert body["total_clicks"] == 2
        assert len(body["recent_accesses"]) == 2

    def test_unknown_code_returns_404(self, api_client):
        resp = api_client.get("/analytics/does-not-exist")
        assert resp.status_code == 404

    def test_zero_clicks_returns_empty_list_not_an_error(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/unclicked"})
        code = create.json()["short_code"]

        resp = api_client.get(f"/analytics/{code}")

        assert resp.status_code == 200
        body = resp.json()
        assert body["total_clicks"] == 0
        assert body["recent_accesses"] == []

    def test_limit_query_param_caps_recent_accesses_but_not_total_count(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/many"})
        code = create.json()["short_code"]
        for _ in range(5):
            api_client.get(f"/{code}", follow_redirects=False)

        resp = api_client.get(f"/analytics/{code}", params={"limit": 2})

        assert resp.status_code == 200
        body = resp.json()
        assert body["total_clicks"] == 5
        assert len(body["recent_accesses"]) == 2

    def test_limit_below_minimum_returns_422(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/x"})
        code = create.json()["short_code"]

        resp = api_client.get(f"/analytics/{code}", params={"limit": 0})
        assert resp.status_code == 422

    def test_limit_above_maximum_returns_422(self, api_client):
        from app.core.config import get_settings

        create = api_client.post("/shorten", json={"original_url": "https://example.com/x"})
        code = create.json()["short_code"]

        too_high = get_settings().ANALYTICS_MAX_RECENT_ACCESSES + 1
        resp = api_client.get(f"/analytics/{code}", params={"limit": too_high})
        assert resp.status_code == 422

    def test_stats_survive_the_link_expiring(self, api_client):
        from app.main import app

        create = api_client.post(
            "/shorten", json={"original_url": "https://example.com/expiring", "expires_at": "2099-01-01T00:00:00Z"}
        )
        code = create.json()["short_code"]
        api_client.get(f"/{code}", follow_redirects=False)  # one click while still valid; also caches it

        db = api_client.session_factory()
        url = url_repository.get_by_short_code(db, code)
        url.expires_at = datetime.now(timezone.utc) - timedelta(days=1)
        db.commit()
        db.close()

        # There's no "edit expiry" endpoint - this test mutated Postgres
        # directly, which the cache has no way to know about. In real
        # usage expires_at is set once at creation and never changes, so
        # this staleness window can't actually happen; invalidating here
        # stands in for waiting out the cache TTL.
        app.state.redis_sync.delete(f"url_cache:{code}")

        assert api_client.get(f"/{code}", follow_redirects=False).status_code == 410

        resp = api_client.get(f"/analytics/{code}")
        assert resp.status_code == 200
        assert resp.json()["total_clicks"] == 1

    def test_stats_survive_deactivation(self, api_client):
        create = api_client.post("/shorten", json={"original_url": "https://example.com/x"})
        code = create.json()["short_code"]
        api_client.get(f"/{code}", follow_redirects=False)

        db = api_client.session_factory()
        url = url_repository.get_by_short_code(db, code)
        url.is_active = False
        db.commit()
        db.close()

        resp = api_client.get(f"/analytics/{code}")
        assert resp.status_code == 200
        assert resp.json()["total_clicks"] == 1

    def test_recent_accesses_are_ordered_most_recent_first(self, api_client):
        # Regression test for a same-timestamp ordering bug found during
        # manual verification: without an id tiebreaker, same-second
        # clicks could come back in a non-deterministic order.
        create = api_client.post("/shorten", json={"original_url": "https://example.com/order"})
        code = create.json()["short_code"]
        for i in range(3):
            api_client.get(f"/{code}", follow_redirects=False, headers={"User-Agent": f"agent-{i}"})

        resp = api_client.get(f"/analytics/{code}")
        agents = [a["user_agent"] for a in resp.json()["recent_accesses"]]
        assert agents == ["agent-2", "agent-1", "agent-0"]
