from copy import deepcopy
from typing import Any

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import DuplicateKeyError

from app.db.collections import ensure_indexes
from app.main import create_app
from app.models import DeviceCreate, DeviceStatus
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


class FakeCursor:
    def __init__(self, documents: list[dict[str, Any]]) -> None:
        self._documents = documents

    def sort(self, key: str, direction: int) -> list[dict[str, Any]]:
        return sorted(
            self._documents,
            key=lambda document: document[key],
            reverse=direction < 0,
        )


class FakeCollection:
    def __init__(self) -> None:
        self.documents: list[dict[str, Any]] = []
        self.indexes: list[tuple[list[tuple[str, int]], bool]] = []
        self.unique_device_id = False

    def create_index(
        self, keys: list[tuple[str, int]], unique: bool = False
    ) -> str:
        self.indexes.append((keys, unique))
        if keys == [("device_id", 1)] and unique:
            self.unique_device_id = True
        return f"{keys[0][0]}_{keys[0][1]}"

    def insert_one(self, document: dict[str, Any]) -> None:
        if self.unique_device_id and "device_id" in document and any(
            item.get("device_id") == document["device_id"]
            for item in self.documents
        ):
            raise DuplicateKeyError("duplicate device_id")
        stored = deepcopy(document)
        stored["_id"] = "internal-id"
        self.documents.append(stored)

    def find_one(self, query: dict[str, Any]) -> dict[str, Any] | None:
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                return deepcopy(document)
        return None

    def find(self, query: dict[str, Any]) -> FakeCursor:
        documents = [
            deepcopy(document)
            for document in self.documents
            if all(document.get(key) == value for key, value in query.items())
        ]
        return FakeCursor(documents)

    def find_one_and_update(
        self,
        query: dict[str, Any],
        update: dict[str, dict[str, Any]],
        return_document: Any,
    ) -> dict[str, Any] | None:
        for document in self.documents:
            if all(document.get(key) == value for key, value in query.items()):
                document.update(update["$set"])
                return deepcopy(document)
        return None


class FakeDatabase:
    def __init__(self) -> None:
        self.collections: dict[str, FakeCollection] = {}

    def __getitem__(self, name: str) -> FakeCollection:
        return self.collections.setdefault(name, FakeCollection())


def make_device(device_id: str = "RTR-101") -> DeviceCreate:
    return DeviceCreate(
        device_id=device_id,
        name="Branch Router",
        device_type="router",
        ip_address="192.168.10.1",
    )


def test_ensure_indexes_is_idempotent_and_enforces_unique_device_ids() -> None:
    db = FakeDatabase()

    ensure_indexes(db)
    ensure_indexes(db)

    assert db["devices"].indexes == [([("device_id", 1)], True)] * 2
    assert db["alerts"].indexes == [
        ([("device_id", 1)], False),
        ([("timestamp", 1)], False),
    ] * 2


def test_mongo_repository_contract_and_backward_compatible_location() -> None:
    db = FakeDatabase()
    ensure_indexes(db)
    repository = MongoDeviceRepository(db)
    service = DeviceService(repository)

    stored = service.register(make_device())
    assert stored.location is None
    assert "_id" not in stored.model_dump()
    assert repository.get_device("missing") is None

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(make_device())
    with pytest.raises(DeviceNotFoundError):
        service.update_status("missing", DeviceStatus.OFFLINE)

    service.update_status("RTR-101", DeviceStatus.OFFLINE)
    service.update_status("RTR-101", DeviceStatus.OFFLINE)
    alerts = service.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == "RTR-101"
    assert alerts[0].timestamp.tzinfo is not None

    located_device = make_device("RTR-103").model_copy(
        update={"location": "North branch"}
    )
    repository.add_device(located_device)
    assert repository.get_device("RTR-103").location == "North branch"

    old_document = {
        "device_id": "RTR-102",
        "name": "Legacy Switch",
        "device_type": "switch",
        "ip_address": "192.168.10.2",
        "status": "online",
        "_id": "internal-id",
    }
    db["devices"].documents.append(old_document)
    legacy = repository.get_device("RTR-102")
    assert legacy is not None
    assert legacy.location is None
    assert "_id" not in legacy.model_dump()


def test_mongodb_startup_initializes_indexes_and_serves_requests(
    monkeypatch: pytest.MonkeyPatch,
    authenticated_client,
) -> None:
    db = FakeDatabase()
    closed: list[bool] = []
    monkeypatch.setenv("NETPULSE_REPOSITORY", "mongodb")
    monkeypatch.setattr("app.main.get_db", lambda: db)
    monkeypatch.setattr("app.main.close_mongo_client", lambda: closed.append(True))

    with authenticated_client(create_app()) as client:
        assert client.get("/health").json() == {"status": "ok"}
        assert len(db["devices"].indexes) == 1
        assert len(db["alerts"].indexes) == 2

        response = client.post(
            "/devices",
            json={
                "device_id": "RTR-101",
                "name": "Branch Router",
                "device_type": "router",
                "ip_address": "192.168.10.1",
            },
        )
        assert response.status_code == 201
        for _ in range(2):
            response = client.patch(
                "/devices/RTR-101/status", json={"status": "offline"}
            )
            assert response.status_code == 200
        assert len(client.get("/alerts").json()) == 1

    with authenticated_client(create_app()) as client:
        assert len(client.get("/devices").json()) == 1
        assert len(client.get("/alerts").json()) == 1

    assert closed == [True, True]