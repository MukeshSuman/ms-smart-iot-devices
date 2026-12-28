"""Sites, devices, channels and events."""

from datetime import datetime
from typing import Annotated, Any, Literal
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlmodel import Session, col, select

from app import usage
from app.api.deps import Service, require_token
from app.db.models import Channel, Device, Event, SafetyProfile, Site, StateChange
from app.service import GAP, NotFoundError

TIMEZONE = ZoneInfo("Asia/Kolkata")
router = APIRouter(dependencies=[Depends(require_token)])


Mount = Literal["extension", "modular", "old_board"]


class ChannelOut(BaseModel):
    id: int
    index: int
    name: str
    appliance_type: str
    safety_profile: SafetyProfile
    max_on_minutes: int | None
    max_off_minutes: int | None
    min_off_minutes: int | None
    auto_off_minutes: int | None
    enabled: bool
    on: bool | None
    seconds_left: int
    rest_seconds: int
    cool_seconds: int
    state_seconds: int | None
    rule: dict[str, Any] | None
    schedule: dict[str, Any] | None


class DeviceOut(BaseModel):
    id: int
    site_id: int
    name: str
    mount: Mount | None
    enabled: bool


class DeviceState(DeviceOut):
    online: bool
    # How the engine reaches it: "local" (home Wi-Fi), "cloud" (Tuya, over the internet), "sim".
    connection: str
    error: str | None
    last_seen: datetime | None
    channels: list[ChannelOut]


class DevicePatch(BaseModel):
    name: str = Field(default="", min_length=1, max_length=40)
    mount: Mount | None = None


class SwitchIn(BaseModel):
    minutes: int | None = Field(default=None, ge=1, le=1440)


class ChannelPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="", min_length=1, max_length=40)
    appliance_type: str = Field(default="", min_length=1, max_length=40)
    safety_profile: SafetyProfile = SafetyProfile.NORMAL
    max_on_minutes: int = Field(default=1, ge=1)
    max_off_minutes: int = Field(default=1, ge=1)
    min_off_minutes: int = Field(default=1, ge=1, le=240)
    auto_off_minutes: int | None = Field(default=None, ge=1, le=720)
    enabled: bool = True


@router.get("/sites")
async def sites(service: Service) -> list[Site]:
    with Session(service.db) as db:
        return list(db.exec(select(Site)).all())


@router.get("/devices")
async def devices(service: Service) -> list[DeviceOut]:
    with Session(service.db) as db:
        return [DeviceOut(**d.model_dump()) for d in db.exec(select(Device)).all()]


@router.get("/devices/{device_id}/state")
async def device_state(device_id: int, service: Service, request: Request) -> DeviceState:
    status = await service.refresh(device_id)
    with Session(service.db) as db:
        device = db.get(Device, device_id)
        channels = db.exec(
            select(Channel).where(Channel.device_id == device_id).order_by(col(Channel.index))
        ).all()
    if device is None:
        raise NotFoundError("Device not found")
    return DeviceState(
        **device.model_dump(exclude={"last_seen"}),
        online=bool(status.online),
        connection=_connection(request, device_id),
        error=status.error,
        last_seen=device.last_seen,
        channels=[
            ChannelOut(
                **c.model_dump(),
                **service.channel_view(c),
                rule=request.app.state.scheduler.view(c.id),
                schedule=request.app.state.scheduler.view_schedule(c.id),
            )
            for c in channels
        ],
    )


@router.post("/channels/{channel_id}/on", status_code=204)
async def turn_on(channel_id: int, service: Service, body: SwitchIn | None = None) -> None:
    await service.switch(channel_id, True, body.minutes if body else None, "ui")


@router.post("/channels/{channel_id}/off", status_code=204)
async def turn_off(channel_id: int, service: Service, body: SwitchIn | None = None) -> None:
    await service.switch(channel_id, False, body.minutes if body else None, "ui")


@router.patch("/channels/{channel_id}")
async def patch_channel(channel_id: int, patch: ChannelPatch, service: Service) -> Channel:
    return await service.update_channel(channel_id, patch.model_dump(exclude_unset=True))


@router.patch("/devices/{device_id}")
async def patch_device(device_id: int, patch: DevicePatch, service: Service) -> DeviceOut:
    device = service.update_device(device_id, patch.model_dump(exclude_unset=True))
    return DeviceOut(**device.model_dump())


@router.get("/channels/{channel_id}/history")
async def history(
    channel_id: int, service: Service, days: Annotated[int, Query(ge=1, le=31)] = 7
) -> dict[str, Any]:
    with Session(service.db) as db:
        channel = db.get(Channel, channel_id)
        device = db.get(Device, channel.device_id) if channel else None
        changes = db.exec(
            select(StateChange)
            .where(StateChange.channel_id == channel_id)
            .order_by(col(StateChange.at), col(StateChange.id))
        ).all()
    if channel is None or device is None:
        raise NotFoundError("Channel not found")
    now = service.now()
    # While the device is out of contact, count nothing after the last time it was seen.
    lost_at = device.last_seen if device.last_seen and now - device.last_seen > GAP else None
    periods = usage.sessions(list(changes), now, lost_at)
    return {
        "channel": {
            **channel.model_dump(
                include={"id", "name", "device_id", "safety_profile", "auto_off_minutes",
                         "max_on_minutes"}
            ),
            "has_timer": service.has_timer(channel),
        },
        "days": usage.by_day(periods, now, days, TIMEZONE),
        "sessions": periods[::-1][:100],
    }


@router.get("/events")
async def events(
    service: Service,
    channel_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
) -> list[dict[str, Any]]:
    query = select(Event, Channel.name).outerjoin(Channel).order_by(col(Event.id).desc())
    if channel_id is not None:
        query = query.where(Event.channel_id == channel_id)
    with Session(service.db) as db:
        rows = db.exec(query.limit(limit)).all()
    return [{**event.model_dump(), "channel_name": name} for event, name in rows]


def _connection(request: Request, device_id: int) -> str:
    route = getattr(request.app.state.driver, "route", None)
    return route(device_id) if route else "sim"
