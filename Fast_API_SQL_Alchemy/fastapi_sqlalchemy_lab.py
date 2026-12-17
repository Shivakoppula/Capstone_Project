import os
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated, Optional

from fastapi import Depends, FastAPI, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import DateTime, ForeignKey, Integer, String, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, selectinload

from app.auth import AuthSettings, AuthStore, require_operator, require_user, router as auth_router

# Database setup: async SQLite is the zero-setup default; MySQL uses async aiomysql.
DATABASE_URL = os.getenv(
    "DATABASE_URL",
    "sqlite+aiosqlite:///./netpulse_lab.db",
)
engine_kwargs = {"echo": os.getenv("SQLALCHEMY_ECHO", "false").lower() == "true"}
if DATABASE_URL.startswith("mysql"):
    engine_kwargs.update(
        {
            "pool_size": 10,
            "max_overflow": 20,
            "pool_pre_ping": True,
            "pool_recycle": 1800,
        }
    )

engine = create_async_engine(DATABASE_URL, **engine_kwargs)
AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


class DeviceNode(Base):
    __tablename__ = "device_nodes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    hostname: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    ip_address: Mapped[str] = mapped_column(String(45), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default="ACTIVE", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    alerts: Mapped[list["AlertEvent"]] = relationship(
        back_populates="device", cascade="all, delete-orphan"
    )


class AlertEvent(Base):
    __tablename__ = "alert_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    device_id: Mapped[int] = mapped_column(
        ForeignKey("device_nodes.id", ondelete="CASCADE")
    )
    severity: Mapped[str] = mapped_column(String(16), default="INFO", nullable=False)
    message: Mapped[Optional[str]] = mapped_column(String(512))
    device: Mapped["DeviceNode"] = relationship(back_populates="alerts")


class AlertRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    severity: str
    message: Optional[str]


class DeviceCreate(BaseModel):
    hostname: str = Field(min_length=2, max_length=128)
    ip_address: str = Field(max_length=45)


class DeviceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    hostname: str
    ip_address: str
    status: str
    created_at: datetime
    alerts: list[AlertRead] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.auth_store.initialize()
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield
    await engine.dispose()


app = FastAPI(
    title="NetPulse FastAPI + SQLAlchemy Lab", lifespan=lifespan,
    docs_url=None, redoc_url=None, openapi_url=None,
)
app.state.auth_store = AuthStore(AuthSettings.from_env())
app.include_router(auth_router)


async def get_db():
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.rollback()


DBSession = Annotated[AsyncSession, Depends(get_db)]


@app.get("/")
async def root():
    return {
        "message": "NetPulse FastAPI + SQLAlchemy Lab",
        "devices": "/devices",
    }


@app.post("/devices", response_model=DeviceRead, status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_operator)])
async def onboard_device(payload: DeviceCreate, db: DBSession):
    try:
        async with db.begin():
            node = DeviceNode(**payload.model_dump())
            db.add(node)
            await db.flush()
            db.add(
                AlertEvent(
                    device_id=node.id,
                    severity="INFO",
                    message=f"Device {node.hostname} onboarded",
                )
            )

        stmt = (
            select(DeviceNode)
            .options(selectinload(DeviceNode.alerts))
            .where(DeviceNode.id == node.id)
        )
        created = (await db.execute(stmt)).scalar_one()
        await db.commit()
        return created
    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Hostname '{payload.hostname}' already exists.",
        )


@app.get("/devices", response_model=list[DeviceRead], dependencies=[Depends(require_user)])
async def list_devices(db: DBSession):
    stmt = (
        select(DeviceNode)
        .options(selectinload(DeviceNode.alerts))
        .order_by(DeviceNode.id.asc())
    )
    devices = (await db.execute(stmt)).scalars().all()
    await db.commit()
    return devices


@app.patch("/devices/{device_id}/status", response_model=DeviceRead, dependencies=[Depends(require_operator)])
async def update_device_status(device_id: int, new_status: str, db: DBSession):
    async with db.begin():
        stmt = (
            select(DeviceNode)
            .options(selectinload(DeviceNode.alerts))
            .where(DeviceNode.id == device_id)
        )
        node = (await db.execute(stmt)).scalar_one_or_none()
        if not node:
            raise HTTPException(status_code=404, detail="Device not found")

        node.status = new_status
        warning = AlertEvent(
            severity="WARNING",
            message=f"Status changed to {new_status}",
        )
        node.alerts.append(warning)

    return node
