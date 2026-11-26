from fastapi import FastAPI

from app.repositories.device_repository import (
    DeviceRepository,
    InMemoryDeviceRepository,
)
from app.routes.devices import router as devices_router
from app.services.device_service import DeviceService


def create_app(repository: DeviceRepository | None = None) -> FastAPI:
    app = FastAPI(title="NetPulse", description="In-memory network device monitoring API")
    app.state.device_service = DeviceService(repository or InMemoryDeviceRepository())
    app.include_router(devices_router)

    @app.get("/health", response_model=dict[str, str])
    def health() -> dict[str, str]:
        return {"status": "ok"}

    return app


app = create_app()