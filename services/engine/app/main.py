"""FastAPI entry point. The MCP mount (M5) arrives later."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app import heartbeat
from app.api.cloud import router as cloud_router
from app.api.devices import router as devices_router
from app.api.discovery import router as discovery_router
from app.api.health import router as health_router
from app.api.rules import router as rules_router
from app.config import get_settings
from app.drivers.base import DriverError
from app.drivers.discovery import DiscoveryError
from app.runtime import ModeError, Runtime
from app.safety.policy import LimitError
from app.service import NotFoundError
from app.version import VERSION


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.runtime = Runtime(app.state, get_settings())
    heart = heartbeat.start()
    await app.state.runtime.start()
    yield
    heart.set()
    await app.state.runtime.stop()


app = FastAPI(title="ms-smart-iot-devices engine", version=VERSION, lifespan=lifespan)
app.include_router(health_router, prefix="/api")
app.include_router(devices_router, prefix="/api")
app.include_router(discovery_router, prefix="/api")
app.include_router(rules_router, prefix="/api")
app.include_router(cloud_router, prefix="/api")


def error_handler(status: int):
    async def handle(_: Request, exc: Exception) -> JSONResponse:
        return JSONResponse({"detail": str(exc)}, status_code=status)

    return handle


app.add_exception_handler(NotFoundError, error_handler(404))
app.add_exception_handler(LimitError, error_handler(409))
app.add_exception_handler(DiscoveryError, error_handler(422))
app.add_exception_handler(DriverError, error_handler(502))
app.add_exception_handler(ModeError, error_handler(409))
