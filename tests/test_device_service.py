from fastapi.testclient import TestClient
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.main import create_app
from app.models import DeviceCreate, DeviceStatus
from app.db.session import Base
from app.repositories.device_repository import InMemoryDeviceRepository
from app.repositories.mysql_device_repository import MySqlDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def service() -> DeviceService:
    return DeviceService(InMemoryDeviceRepository())


def make_device(
    device_id: str = "RTR-101", status: DeviceStatus = DeviceStatus.ONLINE
) -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
        status=status,
    )


def test_register_device(service: DeviceService) -> None:
    device = service.register(make_device())

    assert device.device_id == "RTR-101"
    assert device.status == DeviceStatus.ONLINE
    assert service.get("RTR-101") == device


def test_duplicate_registration_raises(service: DeviceService) -> None:
    service.register(make_device())

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(make_device())


def test_missing_device_raises(service: DeviceService) -> None:
    with pytest.raises(DeviceNotFoundError):
        service.get("missing")

    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing", DeviceStatus.OFFLINE)


def test_initial_offline_registration_does_not_create_alert(
    service: DeviceService,
) -> None:
    service.register(make_device(status=DeviceStatus.OFFLINE))

    assert service.list_alerts() == []


def test_online_to_offline_creates_one_alert(service: DeviceService) -> None:
    service.register(make_device())
    service.update_status("RTR-101", DeviceStatus.OFFLINE)

    alerts = service.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == "RTR-101"
    assert "online to offline" in alerts[0].message
    assert alerts[0].timestamp.tzinfo is not None


def test_repeated_offline_update_does_not_create_another_alert(
    service: DeviceService,
) -> None:
    service.register(make_device())
    service.update_status("RTR-101", DeviceStatus.OFFLINE)
    service.update_status("RTR-101", DeviceStatus.OFFLINE)

    assert len(service.list_alerts()) == 1


def test_api_endpoints_and_transition_workflow() -> None:
    with TestClient(create_app()) as client:
        schema = client.get("/openapi.json").json()
        assert sum(len(operations) for operations in schema["paths"].values()) == 6
        assert client.get("/health").json() == {"status": "ok"}

        payload = {
            "device_id": "RTR-101",
            "name": "Branch Router",
            "device_type": "router",
            "ip_address": "192.168.10.1",
            "status": "online",
        }
        assert client.post("/devices", json=payload).status_code == 201
        assert len(client.get("/devices").json()) == 1
        assert client.post("/devices", json=payload).status_code == 409
        assert client.get("/devices/RTR-101").status_code == 200
        assert client.get("/devices/missing").status_code == 404

        for _ in range(2):
            response = client.patch(
                "/devices/RTR-101/status", json={"status": "offline"}
            )
            assert response.status_code == 200
            assert response.json()["status"] == "offline"

        alerts = client.get("/alerts").json()
        assert len(alerts) == 1
        assert alerts[0]["device_id"] == "RTR-101"


def test_api_rejects_invalid_ipv4_address() -> None:
    with TestClient(create_app()) as client:
        response = client.post(
            "/devices",
            json={
                "device_id": "RTR-102",
                "name": "Bad Address",
                "device_type": "router",
                "ip_address": "2001:db8::1",
                "status": "online",
            },
        )

    assert response.status_code == 422


def test_frontend_origin_is_allowed_by_cors() -> None:
    with TestClient(create_app()) as client:
        response = client.options(
            "/devices",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert response.headers.get("access-control-allow-credentials") != "true"
    assert "content-type" in response.headers["access-control-allow-headers"].lower()


def test_cors_does_not_allow_authorization_header() -> None:
    with TestClient(create_app()) as client:
        response = client.options(
            "/devices",
            headers={
                "Origin": "http://localhost:5173",
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "authorization",
            },
        )

    assert response.status_code == 400


@pytest.fixture
def mysql_contract_session() -> Session:
    engine = create_engine("sqlite+pysqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


def test_sqlalchemy_repository_duplicate_and_offline_alert(
    mysql_contract_session: Session,
) -> None:
    service = DeviceService(MySqlDeviceRepository(mysql_contract_session))

    service.register(make_device())
    with pytest.raises(DeviceAlreadyExistsError):
        service.register(make_device())

    service.update_status("RTR-101", DeviceStatus.OFFLINE)
    service.update_status("RTR-101", DeviceStatus.OFFLINE)

    assert len(service.list_alerts()) == 1