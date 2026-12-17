import os
from contextlib import contextmanager
import secrets

from fastapi.testclient import TestClient
import pytest


# Tests use isolated configuration, not a developer's local database credentials.
os.environ["PYTHON_DOTENV_DISABLED"] = "1"


@pytest.fixture
def auth_password():
    return secrets.token_urlsafe(24)


@pytest.fixture
def auth_store(tmp_path, monkeypatch, auth_password):
    from app.auth import AuthSettings, AuthStore

    monkeypatch.setenv("NETPULSE_AUTH_DB", str(tmp_path / "auth.sqlite3"))
    monkeypatch.setenv("NETPULSE_ENV", "development")
    monkeypatch.setenv("NETPULSE_ALLOWED_ORIGINS", "http://testserver")
    store = AuthStore(AuthSettings.from_env())
    store.initialize()
    store.create_user("operator", auth_password, "operator")
    store.create_user("viewer", auth_password, "viewer")
    return store


@pytest.fixture
def authenticated_client(auth_store, auth_password):
    @contextmanager
    def open_client(app):
        with TestClient(app, headers={"Origin": "http://testserver"}) as client:
            response = client.post("/auth/login", json={"username": "operator", "password": auth_password})
            assert response.status_code == 200
            yield client
    return open_client
