from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.middleware.base import RequestResponseEndpoint
from starlette.responses import Response

from app.auth import AuthSettings, AuthStore, router as auth_router
from app.config import get_repository_mode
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
    repository_mode = get_repository_mode()
    auth_store = AuthStore(AuthSettings.from_env())

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        try:
            auth_store.initialize()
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
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
    )
    app.state.auth_store = auth_store

    @app.middleware("http")
    async def security_headers(request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, error: RequestValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": "Invalid request data"})

    mysql_mode = repository_mode == "mysql" and repository is None
    mongodb_mode = repository_mode in {"mongodb", "mongo"} and repository is None
    if repository is None:
        if not mysql_mode and not mongodb_mode:
            repository = InMemoryDeviceRepository()

    app.state.mysql_mode = mysql_mode
    app.state.mongodb_mode = mongodb_mode
    app.state.device_service = DeviceService(repository) if repository is not None else None
    app.include_router(devices_router)
    app.include_router(auth_router)

    @app.get("/health", response_model=dict[str, str])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()