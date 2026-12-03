import os
from uuid import uuid4

import pytest
from pymongo import MongoClient

from app.db.collections import ensure_indexes
from app.models import DeviceCreate, DeviceStatus
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.services.device_service import DeviceAlreadyExistsError, DeviceService


def test_live_mongodb_repository_persistence_and_alerts():
    uri = os.environ.get("NETPULSE_TEST_MONGODB_URI")
    if not uri:
        pytest.skip("Set NETPULSE_TEST_MONGODB_URI to run the live MongoDB test")

    client = MongoClient(uri, tz_aware=True, serverSelectionTimeoutMS=5000)
    database_name = f"netpulse_test_{uuid4().hex}"
    try:
        client.admin.command("ping")
        database = client[database_name]
        ensure_indexes(database)
        service = DeviceService(MongoDeviceRepository(database))
        device = DeviceCreate(device_id="RTR-101", name="Test Router", device_type="router",
                              ip_address="192.0.2.1")
        service.register(device)
        with pytest.raises(DeviceAlreadyExistsError):
            service.register(device)
        service.update_status(device.device_id, DeviceStatus.OFFLINE)
        service.update_status(device.device_id, DeviceStatus.OFFLINE)

        reloaded = DeviceService(MongoDeviceRepository(database))
        assert reloaded.list()[0].status == DeviceStatus.OFFLINE
        assert len(reloaded.list_alerts()) == 1
    finally:
        try:
            client.drop_database(database_name)
        finally:
            client.close()