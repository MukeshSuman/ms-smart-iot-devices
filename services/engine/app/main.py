"""FastAPI entry point. The MCP mount (M5) arrives later."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import heartbeat
from app.api.devices import router as devices_router
from app.api.discovery import router as discovery_router
from app.api.health import router as health_router
from app.api.rules import router as rules_router
from app.config import get_settings
from app.db.session import open_db, seed
from app.drivers.base import Driver, DriverError
from app.drivers.discovery import DiscoveryError, SimDiscovery, TuyaDiscovery
from app.drivers.sim import SimDriver
from app.drivers.tuya import TuyaDriver
from app.keys import KeyStore
from app.safety.policy import LimitError
from app.scheduler.runner import Scheduler
from app.service import ControlService, NotFoundError


def utc_now() -> datetime:
    return datetime.now(UTC)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    simulated = settings.driver == "sim"
    # Separate files, so simulator history never mixes with the real device's history.
    db = open_db(settings.data_dir / ("iot-sim.db" if simulated else "iot.db"))
    seed(db, settings)
    keys = KeyStore(settings.data_dir / ("sim-keys.json" if simulated else "device-keys.json"))
    driver: Driver
    if simulated:
        driver = SimDriver(utc_now, settings.data_dir / "sim-devices.json", 30)
        app.state.discovery = SimDiscovery()
    else:
        driver = TuyaDriver(keys)
        app.state.discovery = TuyaDiscovery(settings.lan_subnet)
    app.state.keys = keys
    app.state.found = {}
    app.state.service = ControlService(db, driver, utc_now)
    app.state.scheduler = Scheduler(app.state.service)
    heart = heartbeat.start()
    tasks = [
        asyncio.create_task(app.state.service.watch(settings.poll_seconds)),
        asyncio.create_task(app.state.scheduler.run_forever()),
    ]
    yield
    heart.set()
    for task in tasks:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="ms-smart-iot-devices engine", version="0.2.0", lifespan=lifespan)
app.include_router(health_router, prefix="/api")
app.include_router(devices_router, prefix="/api")
app.include_router(discovery_router, prefix="/api")
app.include_router(rules_router, prefix="/api")


def error_handler(status: int):
    async def handle(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=status)

    return handle


app.add_exception_handler(NotFoundError, error_handler(404))
app.add_exception_handler(LimitError, error_handler(409))
app.add_exception_handler(DiscoveryError, error_handler(422))
app.add_exception_handler(DriverError, error_handler(502))
