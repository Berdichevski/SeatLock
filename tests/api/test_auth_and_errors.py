from httpx import AsyncClient


async def test_registration_login_refresh_logout_and_profile(client: AsyncClient) -> None:
    payload = {
        "email": "user@example.com",
        "password": "strong-password",
        "first_name": "Test",
        "last_name": "User",
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    assert response.json()["email"] == payload["email"]
    assert "password_hash" not in response.json()

    duplicate = await client.post("/api/v1/auth/register", json=payload)
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["code"] == "EMAIL_ALREADY_REGISTERED"
    assert duplicate.headers["x-request-id"]

    invalid = await client.post(
        "/api/v1/auth/login", json={"email": payload["email"], "password": "wrong"}
    )
    assert invalid.status_code == 401

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": payload["email"], "password": payload["password"]},
    )
    assert login.status_code == 200
    tokens = login.json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    me = await client.get("/api/v1/users/me", headers=headers)
    assert me.status_code == 200

    updated = await client.patch(
        "/api/v1/users/me", headers=headers, json={"first_name": "Updated"}
    )
    assert updated.json()["first_name"] == "Updated"

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["refresh_token"] != tokens["refresh_token"]

    revoked = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert revoked.status_code == 401

    new_refresh = refreshed.json()["refresh_token"]
    logout = await client.post("/api/v1/auth/logout", json={"refresh_token": new_refresh})
    assert logout.status_code == 204
    after_logout = await client.post("/api/v1/auth/refresh", json={"refresh_token": new_refresh})
    assert after_logout.status_code == 401


async def test_validation_and_authentication_errors_are_uniform(client: AsyncClient) -> None:
    invalid = await client.post("/api/v1/auth/register", json={"email": "not-an-email"})
    assert invalid.status_code == 422
    body = invalid.json()["error"]
    assert body["code"] == "VALIDATION_ERROR"
    assert body["request_id"]

    protected = await client.get("/api/v1/users/me")
    assert protected.status_code == 401
    assert protected.json()["error"]["code"] == "AUTHENTICATION_REQUIRED"

    missing = await client.get("/does-not-exist")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "NOT_FOUND"

    health = await client.get("/health")
    assert health.status_code == 200
    assert health.json()["database"] == "ok"

    live = await client.get("/live")
    assert live.json() == {"status": "ok"}
    metrics = await client.get("/metrics")
    assert metrics.status_code == 200
    assert metrics.headers["content-type"].startswith("text/plain")
    assert "seatlock_http_requests_total" in metrics.text
