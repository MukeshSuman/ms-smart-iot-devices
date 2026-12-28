"""Home Wi-Fi first, Tuya cloud when the switch is somewhere else.

Local control is faster and needs no internet, so it is always preferred. When the switch does not
answer on the home network (it was taken to another house, or its address changed), the same
commands go through the Tuya cloud. The home network is tried again every LOCAL_RETRY_S, with a
quick port check first, so a switch that is away costs no long local timeouts. The first reading
after the switch leaves takes the local timeouts once, then the cloud answers.
"""

import asyncio
import time
from typing import Literal

from app.db.models import Device
from app.drivers.base import Driver, DriverError, Reading
from app.drivers.tuya import TuyaDriver
from app.drivers.tuya_cloud import TuyaCloudDriver

TUYA_PORT = 6668
PORT_CHECK_S = 1.0
LOCAL_RETRY_S = 600
LOCAL_READ_S = 12

Route = Literal["local", "cloud"]


class AutoDriver(Driver):
    def __init__(self, local: TuyaDriver, cloud: TuyaCloudDriver) -> None:
        self._local = local
        self._cloud = cloud
        self._route: dict[int, Route] = {}
        self._retry_local_at: dict[int, float] = {}

    def route(self, device_id: int) -> Route:
        return self._route.get(device_id, "local")

    async def read(self, device: Device) -> Reading:
        key = device.id or 0
        if self._try_local(key):
            # On the local route the open connection is used as is: an extra probe connection
            # can upset a switch that allows only a few. The probe is for coming back from cloud.
            if self.route(key) == "local" or await self._port_open(device):
                try:
                    reading = await self._local_read(device)
                except DriverError as exc:
                    local_error = exc
                else:
                    self._route[key] = "local"
                    self._cloud.forget(key)
                    return reading
            else:
                local_error = DriverError(f"{device.name}: not on the home Wi-Fi")
            if not self._cloud.configured:
                raise local_error  # nothing else to try: behave as before
            # Decided before the cloud is asked: if that also times out, the next reading must
            # not spend its time on the home network again.
            self._route[key] = "cloud"
            self._retry_local_at[key] = time.monotonic() + LOCAL_RETRY_S
        return await self._cloud.read(device)

    async def _local_read(self, device: Device) -> Reading:
        if not self._cloud.configured:
            return await self._local.read(device)
        # Leave time for the cloud within the service's 25 s limit.
        try:
            return await asyncio.wait_for(self._local.read(device), LOCAL_READ_S)
        except TimeoutError:
            self._local.forget(device.id or 0)
            raise DriverError(f"{device.name}: no answer on the home Wi-Fi") from None

    async def set_channel(self, device: Device, channel: int, on: bool) -> None:
        await self._driver_for(device).set_channel(device, channel, on)

    async def set_countdown(self, device: Device, channel: int, seconds: int) -> None:
        await self._driver_for(device).set_countdown(device, channel, seconds)

    def forget(self, device_id: int) -> None:
        self._local.forget(device_id)
        self._cloud.forget(device_id)
        # Try the home Wi-Fi again soon (after the quick port check): the address may have changed.
        self._retry_local_at.pop(device_id, None)

    def _driver_for(self, device: Device) -> Driver:
        # Writes follow the last reading, which the service always takes first.
        return self._cloud if self.route(device.id or 0) == "cloud" else self._local

    def _try_local(self, key: int) -> bool:
        return self.route(key) == "local" or time.monotonic() >= self._retry_local_at.get(key, 0)

    @staticmethod
    async def _port_open(device: Device) -> bool:
        if not device.ip:
            return False
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(device.ip, TUYA_PORT), PORT_CHECK_S
            )
        except (OSError, TimeoutError):
            return False
        writer.close()
        return True
