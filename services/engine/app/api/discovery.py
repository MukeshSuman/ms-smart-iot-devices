"""Add Device flow: discover, then save with names."""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field, SecretStr
from sqlmodel import Session, select

from app.api.deps import Service, require_token
from app.api.devices import Mount
from app.cloud import CloudLogin
from app.config import get_settings
from app.db.models import Device
from app.drivers.discovery import Found
from app.service import NotFoundError

router = APIRouter(dependencies=[Depends(require_token)])

class DiscoverIn(BaseModel):
    access_id: str = Field(min_length=1, max_length=100)
    access_secret: SecretStr = Field(min_length=1, max_length=100)


class ChannelIn(BaseModel):
    name: str = Field(default="", max_length=40)
    appliance_type: str = Field(default="other", min_length=1, max_length=40)


class DeviceIn(BaseModel):
    tuya_id: str
    name: str = Field(min_length=1, max_length=40)
    mount: Mount | None = None
    channels: list[ChannelIn]


@router.post("/discover")
async def discover(body: DiscoverIn, request: Request, service: Service) -> list[dict[str, Any]]:
    with Session(service.db) as db:
        devices = db.exec(select(Device)).all()
    # A working device allows few connections, so leave it alone. Offline ones may have moved.
    online = {d.ip for d in devices if d.ip and d.id and (await service.refresh(d.id)).online}
    found: list[Found] = await request.app.state.discovery.find(
        body.access_id.strip(), body.access_secret.get_secret_value().strip(), online
    )
    # Keys stay here on the server; the browser only gets the ids.
    request.app.state.found = {f.tuya_id: f for f in found}
    # The same login lets the engine reach these switches through the cloud when they are away.
    store = request.app.state.cloud
    if store is not None and store.get() is None:
        secret = body.access_secret.get_secret_value().strip()
        store.save(CloudLogin(body.access_id.strip(), secret))
        request.app.state.cloud_driver.reset()
    known = {d.tuya_device_id for d in devices}
    # Channel 1 is the heavy-load output on these devices. Suggesting "heater" for it means the
    # safe choice is already selected while the owner has not said what is connected.
    heavy_ids = get_settings().heavy_load_device_ids.split(",")
    return [
        {
            "tuya_id": f.tuya_id,
            "name": f.name,
            "ip": f.ip,
            "switches": len(f.dp_map),
            "heavy": [1] if f.tuya_id in heavy_ids else [],
            "added": f.tuya_id in known,
        }
        for f in found
    ]


@router.post("/devices", status_code=201)
async def add_device(body: DeviceIn, request: Request, service: Service) -> dict[str, int]:
    found: Found | None = request.app.state.found.get(body.tuya_id)
    if found is None:
        raise NotFoundError("Device dobara search karo.")
    if len(body.channels) != len(found.dp_map):
        raise HTTPException(422, "Send one entry per switch")
    request.app.state.keys.save(found.tuya_id, found.key)
    channels = [(c.name.strip(), c.appliance_type) for c in body.channels]
    return {"id": service.add_device(found, body.name, body.mount, channels)}
