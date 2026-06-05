class TestHealthEndpoint:
    def test_returns_ok(self, api_client):
        resp = api_client.get("/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


class TestShortenEndpoint:
    def test_creates_short_url_and_returns_expected_shape(self, api_client):
        resp = api_client.post("/shorten", json={"original_url": "https://example.com/long/path"})

        assert resp.status_code == 201
        body = resp.json()
        assert body["original_url"] == "https://example.com/long/path"
        assert len(body["short_code"]) == 7
        assert body["short_url"].endswith(body["short_code"])
        assert body["expires_at"] is None
        assert body["created_at"] is not None

    def test_custom_alias_is_used_as_the_short_code(self, api_client):
        resp = api_client.post("/shorten", json={"original_url": "https://example.com", "custom_alias": "my-link"})

        assert resp.status_code == 201
        assert resp.json()["short_code"] == "my-link"

    def test_duplicate_alias_returns_409(self, api_client):
        api_client.post("/shorten", json={"original_url": "https://example.com", "custom_alias": "dup"})
        resp = api_client.post("/shorten", json={"original_url": "https://example.com/2", "custom_alias": "dup"})

        assert resp.status_code == 409

    def test_invalid_url_returns_422(self, api_client):
        resp = api_client.post("/shorten", json={"original_url": "not-a-url"})
        assert resp.status_code == 422

    def test_missing_url_returns_422(self, api_client):
        resp = api_client.post("/shorten", json={})
        assert resp.status_code == 422

    def test_invalid_alias_charset_returns_422(self, api_client):
        resp = api_client.post("/shorten", json={"original_url": "https://example.com", "custom_alias": "bad alias!"})
        assert resp.status_code == 422

    def test_reserved_alias_returns_422(self, api_client):
        resp = api_client.post("/shorten", json={"original_url": "https://example.com", "custom_alias": "health"})
        assert resp.status_code == 422

    def test_past_expiry_returns_422(self, api_client):
        resp = api_client.post(
            "/shorten", json={"original_url": "https://example.com", "expires_at": "2000-01-01T00:00:00Z"}
        )
        assert resp.status_code == 422

    def test_future_expiry_is_persisted_and_returned(self, api_client):
        resp = api_client.post(
            "/shorten", json={"original_url": "https://example.com", "expires_at": "2099-01-01T00:00:00Z"}
        )
        assert resp.status_code == 201
        assert resp.json()["expires_at"] is not None

    def test_each_call_without_an_alias_gets_a_distinct_code(self, api_client):
        codes = set()
        for _ in range(10):
            resp = api_client.post("/shorten", json={"original_url": "https://example.com"})
            codes.add(resp.json()["short_code"])
        assert len(codes) == 10

    def test_exhausted_code_generation_maps_to_500(self, api_client, monkeypatch):
        # Confirms app.main's exception-handler status-code mapping for
        # the one domain error that isn't a 4xx, end to end through the
        # real HTTP layer - not just at the service layer.
        import app.services.url_service as url_service

        monkeypatch.setattr(url_service, "generate_short_code", lambda length: "ALWAYSSAME")
        # Same exact string (short_code comparison is case-sensitive) so
        # every generation attempt below collides with this row.
        api_client.post("/shorten", json={"original_url": "https://example.com/first", "custom_alias": "ALWAYSSAME"})

        resp = api_client.post("/shorten", json={"original_url": "https://example.com/second"})
        assert resp.status_code == 500
        assert "detail" in resp.json()
