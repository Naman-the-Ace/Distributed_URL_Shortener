"""Tests for cookie authentication and owner-scoped management APIs."""


def register(client, email="owner@example.com"):
    return client.post("/api/v1/auth/register", json={"email": email, "password": "correct-horse-123"})


def test_auth_url_management_and_real_dashboard(api_client):
    assert api_client.get("/api/v1/auth/me").status_code == 401
    response = register(api_client)
    assert response.status_code == 201, response.text
    assert response.json()["email"] == "owner@example.com"
    assert "HttpOnly" in response.headers["set-cookie"]
    assert api_client.get("/api/v1/auth/me").json()["email"] == "owner@example.com"

    created = api_client.post(
        "/api/v1/urls", json={"original_url": "https://example.com/a", "custom_alias": "owned-link"}
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["short_url"].endswith("/owned-link")
    assert body["is_custom_alias"] is True
    assert body["click_count"] == 0

    second = api_client.post("/api/v1/urls", json={"original_url": "https://example.com/b"})
    assert second.status_code == 201
    listed = api_client.get(
        "/api/v1/urls", params={"q": "owned", "status": "active", "sort": "short_code", "order": "asc"}
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["short_code"] == "owned-link"

    stats = api_client.get("/api/v1/stats/overview")
    assert stats.json()["total_urls"] == 2
    assert stats.json()["active_urls"] == 2
    assert stats.json()["total_clicks"] == 0
    assert len(stats.json()["activity"]) == 7
    analytics = api_client.get("/api/v1/analytics/overview")
    assert analytics.status_code == 200
    assert analytics.json()["recent_events"] == []

    assert api_client.get("/api/v1/system/status").json()["status"] == "healthy"
    deactivated = api_client.delete("/api/v1/urls/owned-link")
    assert deactivated.status_code == 200
    assert deactivated.json()["is_active"] is False
    assert api_client.get("/api/v1/urls", params={"status": "inactive"}).json()["total"] == 1
    assert api_client.get("/api/v1/urls/missing").status_code == 405
    assert api_client.delete("/api/v1/urls/missing").status_code == 404
    assert api_client.post("/api/v1/auth/logout").status_code == 204
    assert api_client.get("/api/v1/auth/me").status_code == 401


def test_login_validation_duplicate_and_generic_failure(api_client):
    assert register(api_client).status_code == 201
    assert register(api_client).status_code == 409
    api_client.post("/api/v1/auth/logout")
    wrong = api_client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "incorrect-password"})
    missing = api_client.post(
        "/api/v1/auth/login", json={"email": "missing@example.com", "password": "incorrect-password"}
    )
    assert wrong.status_code == missing.status_code == 401
    assert wrong.json()["error"]["message"] == missing.json()["error"]["message"] == "Invalid email or password"
    valid = api_client.post("/api/v1/auth/login", json={"email": "owner@example.com", "password": "correct-horse-123"})
    assert valid.status_code == 200
    assert api_client.post("/api/v1/auth/register", json={"email": "bad", "password": "short"}).status_code == 422


def test_user_cannot_manage_another_users_url(api_client):
    register(api_client, "first@example.com")
    api_client.post(
        "/api/v1/urls", json={"original_url": "https://example.com/private", "custom_alias": "private-link"}
    )
    api_client.post("/api/v1/auth/logout")
    register(api_client, "second@example.com")
    assert api_client.delete("/api/v1/urls/private-link").status_code == 404
    assert api_client.get("/api/v1/analytics/urls/private-link").status_code == 404
    assert api_client.get("/api/v1/urls").json()["total"] == 0
