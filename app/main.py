import os

from fastapi import FastAPI

from app.repositories.device_repository import (
    DeviceRepository,
    InMemoryDeviceRepository,
)
from app.routes.devices import router as devices_router
from app.services.device_service import DeviceService


def create_app(repository: DeviceRepository | None = None) -> FastAPI:
    app = FastAPI(title="NetPulse", description="Modular network device monitoring API")

    mysql_mode = os.getenv("NETPULSE_REPOSITORY", "memory").lower() == "mysql"
    if repository is None:
        repository = InMemoryDeviceRepository() if not mysql_mode else None

    app.state.mysql_mode = mysql_mode
    app.state.device_service = DeviceService(repository) if repository is not None else None
    app.include_router(devices_router)

    @app.get("/health", response_model=dict[str, str])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()