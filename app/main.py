import os
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.db.collections import ensure_indexes
from app.db.mongo import close_mongo_client, get_db
from app.repositories.device_repository import (
    DeviceRepository,
    InMemoryDeviceRepository,
)
from app.repositories.mongo_device_repository import MongoDeviceRepository
from app.routes.devices import router as devices_router
from app.services.device_service import DeviceService


def create_app(repository: DeviceRepository | None = None) -> FastAPI:
    repository_mode = os.getenv("NETPULSE_REPOSITORY", "memory").lower()
    if repository_mode not in {"memory", "mysql", "mongodb", "mongo"}:
        raise ValueError(f"Unsupported NETPULSE_REPOSITORY: {repository_mode}")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            if app.state.mongodb_mode:
                db = get_db()
                ensure_indexes(db)
                app.state.device_service = DeviceService(MongoDeviceRepository(db))
            yield
        finally:
            if app.state.mongodb_mode:
                close_mongo_client()

    app = FastAPI(
        title="NetPulse",
        description="Modular network device monitoring API",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[
            "http://localhost:5173",
            "http://127.0.0.1:5173",
        ],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    mysql_mode = repository_mode == "mysql" and repository is None
    mongodb_mode = repository_mode in {"mongodb", "mongo"} and repository is None
    if repository is None:
        if not mysql_mode and not mongodb_mode:
            repository = InMemoryDeviceRepository()

    app.state.mysql_mode = mysql_mode
    app.state.mongodb_mode = mongodb_mode
    app.state.device_service = DeviceService(repository) if repository is not None else None
    app.include_router(devices_router)

    @app.get("/health", response_model=dict[str, str])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()