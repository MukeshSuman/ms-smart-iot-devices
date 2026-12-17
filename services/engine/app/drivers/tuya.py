"""Local (LAN) Tuya driver using tinytuya."""

import asyncio
import time
from typing import Any

import tinytuya

from app.db.models import Device
from app.drivers.base import Driver, DriverError, Reading
from app.keys import KeyStore

ATTEMPTS = 3
# The service gives up after DRIVER_TIMEOUT_S (25 s) and makes the switch safe. No attempt may
# start near that moment, or an old "on" could arrive after the "off".
LAST_ATTEMPT_S = 10


class TuyaDriver(Driver):
    def __init__(self, keys: KeyStore) -> None:
        self._keys = keys
        self._connections: dict[int, Any] = {}

    async def read(self, device: Device) -> Reading:
        return await asyncio.to_thread(self._read, device)

    async def set_channel(self, device: Device, channel: int, on: bool) -> None:
        dp = device.dp_map[str(channel)]["switch"]
        await asyncio.to_thread(self._write, device, dp, on)

    async def set_countdown(self, device: Device, channel: int, seconds: int) -> None:
        dp = device.dp_map[str(channel)]["timer"]
        if dp is not None:
            await asyncio.to_thread(self._write, device, dp, seconds)
        elif seconds:
            raise DriverError(f"{device.name}: switch {channel} has no built-in timer")

    def forget(self, device_id: int) -> None:
        connection = self._connections.pop(device_id, None)
        if connection:
            connection.close()

    def _read(self, device: Device) -> Reading:
        wanted = [dp for dps in device.dp_map.values() for dp in dps.values() if dp]
        problem = "no answer"
        for _ in range(ATTEMPTS):
            reply = self._call(device, "status")
            dps = reply.get("dps") or {}
            # A persistent socket can return a partial push message first, so ask again.
            missing = [dp for dp in wanted if dp not in dps]
            if not missing:
                return Reading(
                    on={int(ch): bool(dps[m["switch"]]) for ch, m in device.dp_map.items()},
                    countdown={
                        int(ch): int(dps[m["timer"]]) if m["timer"] else 0
                        for ch, m in device.dp_map.items()
                    },
                )
            problem = reply.get("Error") or f"DPs missing from status: {', '.join(missing)}"
        raise DriverError(f"{device.name}: {problem}")

    def _write(self, device: Device, dp: str, value: bool | int) -> None:
        # Values are absolute, so repeating a write is harmless.
        problem = ""
        started = time.monotonic()
        for _ in range(ATTEMPTS):
            if time.monotonic() - started > LAST_ATTEMPT_S:
                break
            reply = self._call(device, "set_value", dp, value)
            if "Error" not in reply:
                return
            problem = reply["Error"]
        raise DriverError(f"{device.name}: {problem}")

    def _call(self, device: Device, method: str, *args: Any) -> dict[str, Any]:
        connection = self._connect(device)
        try:
            reply = getattr(connection, method)(*args) or {}
        except Exception as exc:  # tinytuya leaks socket and decode errors of many types
            reply = {"Error": f"{type(exc).__name__} while talking to the device"}
        if "Error" in reply:
            self.forget(device.id)
        return reply

    def _connect(self, device: Device) -> Any:
        if device.id in self._connections:
            return self._connections[device.id]
        key = self._keys.get(device)
        if not (device.ip and device.protocol_version and key and device.dp_map):
            raise DriverError(f"{device.name}: connection details missing. Add the device again.")
        connection = tinytuya.Device(
            device.tuya_device_id, device.ip, key, version=float(device.protocol_version)
        )
        connection.set_socketPersistent(True)
        connection.set_socketTimeout(3)
        connection.set_socketRetryLimit(1)
        self._connections[device.id] = connection
        return connection
