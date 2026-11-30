from pymongo import MongoClient
from pymongo.database import Database

from app.config import MONGODB_DB_NAME, MONGODB_URI

_client: MongoClient | None = None


def get_mongo_client() -> MongoClient:
    global _client
    if _client is None:
        _client = MongoClient(MONGODB_URI, tz_aware=True)
    return _client


def get_db() -> Database:
    client = get_mongo_client()
    if MONGODB_DB_NAME:
        return client[MONGODB_DB_NAME]
    return client.get_default_database(default="netpulse_db")


def close_mongo_client() -> None:
    global _client
    if _client is not None:
        _client.close()
        _client = None