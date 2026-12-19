from typing import Literal

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel

from app.api.deps import require_token
from app.config import get_settings
from app.version import BUILT_AT, VERSION

router = APIRouter()


class Health(BaseModel):
    status: Literal["ok"]
    environment: Literal["local", "live"]
    driver: str
    simulator: bool
    can_switch: bool
    version: str
    built_at: str | None  # UTC ISO time of the image build; None in a dev run


class Mode(BaseModel):
    simulator: bool


def _health(request: Request) -> Health:
    runtime = request.app.state.runtime
    return Health(
        status="ok",
        environment=get_settings().environment,
        driver="sim" if runtime.simulated else "tuya",
        simulator=runtime.simulated,
        can_switch=runtime.can_switch,
        version=VERSION,
        built_at=BUILT_AT,
    )


@router.get("/health")
async def health(request: Request) -> Health:
    return _health(request)


@router.post("/mode", dependencies=[Depends(require_token)])
async def set_mode(body: Mode, request: Request) -> Health:
    """Local engines only: change between the simulator and the real devices."""
    await request.app.state.runtime.set_simulated(body.simulator)
    return _health(request)
