import hashlib
import time

from fastapi.testclient import TestClient
import pytest

from app.auth import AuthSettings
from app.main import create_app


def test_api_denies_anonymous_access_and_keeps_health_public(auth_store):
    with TestClient(create_app()) as client:
        for path in ["/devices", "/devices/missing", "/alerts", "/auth/session"]:
            assert client.get(path).status_code == 401
        assert client.post("/devices", json={}).status_code == 401
        assert client.patch("/devices/missing/status", json={"status": "offline"}).status_code == 401
        assert client.get("/health").json() == {"status": "ok"}


def test_cookie_is_opaque_httponly_and_logout_revokes_it(auth_store, auth_password):
    app = create_app()
    with TestClient(app, headers={"Origin": "http://testserver"}) as client:
        response = client.post("/auth/login", json={"username": "operator", "password": auth_password})
        assert response.json() == {"username": "operator", "role": "operator"}
        cookie = response.headers["set-cookie"]
        assert "HttpOnly" in cookie and "SameSite=strict" in cookie and "Path=/" in cookie
        token = client.cookies["netpulse_session"]
        with auth_store.connection() as connection:
            stored = connection.execute("SELECT token_hash FROM sessions").fetchone()[0]
            assert stored == hashlib.sha256(token.encode()).hexdigest()
            assert connection.execute("SELECT password_hash FROM users LIMIT 1").fetchone()[0] != auth_password
        assert client.get("/devices").status_code == 200
        assert client.post("/auth/logout").status_code == 200
        client.cookies.set("netpulse_session", token)
        assert client.get("/devices").status_code == 401


def test_viewer_can_read_but_cannot_mutate(auth_store, auth_password):
    with TestClient(create_app(), headers={"Origin": "http://testserver"}) as client:
        assert client.post("/auth/login", json={"username": "viewer", "password": auth_password}).status_code == 200
        assert client.get("/devices").status_code == 200
        assert client.get("/alerts").status_code == 200
        assert client.post("/devices", json={}).status_code == 403
        assert client.patch("/devices/missing/status", json={"status": "offline"}).status_code == 403


def test_csrf_origin_is_required_even_with_a_valid_session(auth_store, auth_password):
    with TestClient(create_app()) as client:
        payload = {"username": "operator", "password": auth_password}
        assert client.post("/auth/login", json=payload).status_code == 403
        assert client.post("/auth/login", json=payload, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
        assert client.post("/auth/login", json=payload, headers={"Origin": "http://testserver"}).status_code == 200
        assert client.post("/auth/logout").status_code == 403
        assert client.patch("/devices/missing/status", json={"status": "offline"}, headers={"Origin": "https://untrusted.invalid"}).status_code == 403
        assert client.get("/devices").status_code == 200


def test_expired_and_disabled_sessions_are_rejected(auth_store, auth_password):
    with TestClient(create_app(), headers={"Origin": "http://testserver"}) as client:
        client.post("/auth/login", json={"username": "operator", "password": auth_password})
        with auth_store.connection() as connection:
            connection.execute("UPDATE sessions SET expires_at = ?", (int(time.time()) - 1,))
        assert client.get("/devices").status_code == 401
        client.post("/auth/login", json={"username": "operator", "password": auth_password})
        auth_store.disable_user("operator")
        assert client.get("/devices").status_code == 401
        assert client.post("/auth/login", json={"username": "operator", "password": auth_password}).status_code == 401


def test_failed_sign_ins_are_generic_throttled_and_not_echoed(auth_store, auth_password):
    with TestClient(create_app(), headers={"Origin": "http://testserver"}) as client:
        for _ in range(5):
            response = client.post("/auth/login", json={"username": "unknown", "password": auth_password})
            assert response.status_code == 401
            assert response.json()["detail"] == "Invalid username or password"
        response = client.post("/auth/login", json={"username": "unknown", "password": auth_password})
        assert response.status_code == 429
        assert response.headers["retry-after"] == "300"
        response = client.post("/auth/login", json={"username": "operator", "password": auth_password * 10})
        assert response.status_code == 422
        assert auth_password not in response.text


def test_production_requires_https_and_sets_host_only_secure_cookie(auth_store, auth_password, monkeypatch):
    monkeypatch.setenv("NETPULSE_ENV", "production")
    with pytest.raises(ValueError, match="HTTPS"):
        AuthSettings.from_env()
    monkeypatch.setenv("NETPULSE_ALLOWED_ORIGINS", "https://netpulse.example.invalid")
    with TestClient(create_app(), base_url="https://netpulse.example.invalid") as client:
        response = client.post(
            "/auth/login", headers={"Origin": "https://netpulse.example.invalid"},
            json={"username": "operator", "password": auth_password},
        )
        assert response.status_code == 200
        cookie = response.headers["set-cookie"]
        assert "__Host-netpulse_session=" in cookie and "Secure" in cookie
        assert "Domain=" not in cookie
        assert client.get("/devices").headers["cache-control"] == "no-store"


def test_session_survives_application_restart(auth_store, auth_password):
    with TestClient(create_app(), headers={"Origin": "http://testserver"}) as client:
        client.post("/auth/login", json={"username": "operator", "password": auth_password})
        token = client.cookies["netpulse_session"]
    with TestClient(create_app()) as restarted:
        restarted.cookies.set("netpulse_session", token)
        assert restarted.get("/auth/session").json()["role"] == "operator"
