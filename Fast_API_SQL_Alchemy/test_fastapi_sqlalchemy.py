import os
import secrets

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from fastapi_sqlalchemy_lab import AlertEvent, Base, app, get_db
from app.auth import AuthSettings, AuthStore


TEST_DB_URL = os.getenv("TEST_DATABASE_URL", "sqlite+aiosqlite:///./test_netpulse.db")


@pytest_asyncio.fixture
async def test_session():
    engine = create_async_engine(TEST_DB_URL, future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)

    SessionFactory = async_sessionmaker(
        bind=engine,
        class_=AsyncSession,
        expire_on_commit=False,
    )
    async with SessionFactory() as session:
        yield session

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def client(test_session: AsyncSession, tmp_path):
    async def override_get_db():
        yield test_session

    app.dependency_overrides[get_db] = override_get_db
    previous_store = app.state.auth_store
    store = AuthStore(AuthSettings(tmp_path / "auth.sqlite3", frozenset({"http://testserver"}), False))
    store.initialize()
    password = secrets.token_urlsafe(24)
    store.create_user("lab-operator", password, "operator")
    app.state.auth_store = store
    transport = ASGITransport(app=app)
    try:
        async with AsyncClient(transport=transport, base_url="http://testserver", headers={"Origin": "http://testserver"}) as ac:
            response = await ac.post("/auth/login", json={"username": "lab-operator", "password": password})
            assert response.status_code == 200
            yield ac
    finally:
        app.dependency_overrides.clear()
        app.state.auth_store = previous_store


@pytest.mark.asyncio
async def test_lab_rejects_anonymous_device_access(client: AsyncClient):
    client.cookies.clear()
    assert (await client.get("/devices")).status_code == 401
    assert (await client.post("/devices", json={})).status_code == 401
    assert (await client.patch("/devices/1/status?new_status=OFFLINE")).status_code == 401


@pytest.mark.asyncio
async def test_onboard_device_creates_node_and_initial_alert(client: AsyncClient):
    resp = await client.post(
        "/devices",
        json={"hostname": "cisco-core-01", "ip_address": "10.20.1.10"},
    )

    assert resp.status_code == 201
    data = resp.json()
    assert data["hostname"] == "cisco-core-01"
    assert data["status"] == "ACTIVE"
    assert len(data["alerts"]) == 1
    assert data["alerts"][0]["severity"] == "INFO"


@pytest.mark.asyncio
async def test_duplicate_hostname_returns_409_and_rolls_back_atomically(
    client: AsyncClient,
    test_session: AsyncSession,
):
    payload = {"hostname": "dist-sw-02", "ip_address": "10.20.2.20"}

    first = await client.post("/devices", json=payload)
    assert first.status_code == 201

    duplicate = await client.post("/devices", json=payload)
    assert duplicate.status_code == 409

    alert_count = (
        await test_session.execute(select(func.count(AlertEvent.id)))
    ).scalar_one()
    assert alert_count == 1


@pytest.mark.asyncio
async def test_update_status_appends_warning_alert_and_lists_devices(
    client: AsyncClient,
):
    created = (
        await client.post(
            "/devices",
            json={"hostname": "wan-gw-01", "ip_address": "172.16.0.1"},
        )
    ).json()
    device_id = created["id"]

    patch_resp = await client.patch(
        f"/devices/{device_id}/status?new_status=MAINTENANCE"
    )
    assert patch_resp.status_code == 200

    updated = patch_resp.json()
    assert updated["status"] == "MAINTENANCE"
    assert len(updated["alerts"]) == 2
    assert updated["alerts"][-1]["severity"] == "WARNING"

    list_resp = await client.get("/devices")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) == 1


@pytest.mark.asyncio
async def test_update_nonexistent_device_returns_404(client: AsyncClient):
    resp = await client.patch("/devices/9999/status?new_status=OFFLINE")

    assert resp.status_code == 404
