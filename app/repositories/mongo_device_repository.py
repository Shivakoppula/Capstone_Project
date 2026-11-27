from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from pymongo.database import Database

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.db.collections import (
    alert_from_document,
    alert_to_document,
    device_from_document,
    device_to_document,
)
from app.models import AlertResponse, DeviceCreate, DeviceResponse, DeviceStatus
from app.services.device_service import DeviceAlreadyExistsError


class MongoDeviceRepository:
    def __init__(self, db: Database) -> None:
        self._devices = db[DEVICES_COLLECTION]
        self._alerts = db[ALERTS_COLLECTION]

    def add_device(self, device: DeviceCreate) -> DeviceResponse:
        try:
            self._devices.insert_one(device_to_document(device))
        except DuplicateKeyError as exc:
            raise DeviceAlreadyExistsError(device.device_id) from exc
        stored = self.get_device(device.device_id)
        if stored is None:
            raise RuntimeError("Inserted MongoDB device could not be retrieved")
        return stored

    def list_devices(self) -> list[DeviceResponse]:
        documents = self._devices.find({}).sort("device_id", 1)
        return [device_from_document(document) for document in documents]

    def get_device(self, device_id: str) -> DeviceResponse | None:
        document = self._devices.find_one({"device_id": device_id})
        return device_from_document(document) if document is not None else None

    def update_status(
        self, device_id: str, status: DeviceStatus
    ) -> DeviceResponse | None:
        document = self._devices.find_one_and_update(
            {"device_id": device_id},
            {"$set": {"status": status.value}},
            return_document=ReturnDocument.AFTER,
        )
        return device_from_document(document) if document is not None else None

    def save_alert(self, alert: AlertResponse) -> None:
        self._alerts.insert_one(alert_to_document(alert))

    def list_alerts(self) -> list[AlertResponse]:
        documents = self._alerts.find({}).sort("timestamp", 1)
        return [alert_from_document(document) for document in documents]