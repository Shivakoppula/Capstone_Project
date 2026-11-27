from datetime import timezone
from typing import Any

from pymongo import ASCENDING
from pymongo.database import Database

from app.config import ALERTS_COLLECTION, DEVICES_COLLECTION
from app.models import AlertResponse, DeviceCreate, DeviceResponse


def ensure_indexes(db: Database) -> None:
    devices = db[DEVICES_COLLECTION]
    alerts = db[ALERTS_COLLECTION]
    devices.create_index([("device_id", ASCENDING)], unique=True)
    alerts.create_index([("device_id", ASCENDING)])
    alerts.create_index([("timestamp", ASCENDING)])


def device_to_document(device: DeviceCreate | DeviceResponse) -> dict[str, Any]:
    document = device.model_dump(mode="json")
    if document["location"] is None:
        document.pop("location")
    return document


def device_from_document(document: dict[str, Any]) -> DeviceResponse:
    return DeviceResponse(
        device_id=document["device_id"],
        name=document["name"],
        device_type=document["device_type"],
        ip_address=document["ip_address"],
        status=document["status"],
        location=document.get("location"),
    )


def alert_to_document(alert: AlertResponse) -> dict[str, Any]:
    return alert.model_dump()


def alert_from_document(document: dict[str, Any]) -> AlertResponse:
    timestamp = document["timestamp"]
    if timestamp.tzinfo is None:
        timestamp = timestamp.replace(tzinfo=timezone.utc)
    return AlertResponse(
        device_id=document["device_id"],
        message=document["message"],
        timestamp=timestamp,
    )