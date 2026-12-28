"""Everything that depends on simulator or real mode: database, keys, driver and background loops.

Each mode has its own files, so simulator history never mixes with the real devices' history.
Only a local (development) engine may change mode; a live engine always runs the real devices,
because leaving them would stop the watchdog that guards them.
"""

import asyncio
from contextlib import suppress
from datetime import UTC, datetime
from typing import Any

from app.cloud import CloudStore
from app.config import Settings
from app.db.session import open_db, seed
from app.drivers.auto import AutoDriver
from app.drivers.base import Driver
from app.drivers.discovery import SimDiscovery, TuyaDiscovery
from app.drivers.sim import SimDriver
from app.drivers.tuya import TuyaDriver
from app.drivers.tuya_cloud import TuyaCloudDriver
from app.keys import KeyStore
from app.scheduler.runner import Scheduler
from app.service import ControlService


class ModeError(Exception):
    pass


def utc_now() -> datetime:
    return datetime.now(UTC)


class Runtime:
    def __init__(self, state: Any, settings: Settings) -> None:
        self._state = state  # FastAPI app.state: routes read the service from there
        self._settings = settings
        self._tasks: list[asyncio.Task[None]] = []
        self._changing = asyncio.Lock()
        self.simulated = True

    @property
    def can_switch(self) -> bool:
        return self._settings.environment == "local"

    async def start(self) -> None:
        self._open(self._settings.environment == "local")

    async def set_simulated(self, simulated: bool) -> None:
        if not self.can_switch:
            raise ModeError(
                "Live server hamesha asli switch chalata hai. Mode sirf local par badalta hai."
            )
        if not simulated and not self._settings.real_token:
            raise ModeError("Asli switch ke liye .env mein asli API_TOKEN chahiye.")
        async with self._changing:
            if simulated != self.simulated:
                await self.stop()
                self._open(simulated)

    async def stop(self) -> None:
        for task in self._tasks:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task
        self._tasks = []

    def _open(self, simulated: bool) -> None:
        settings, state, data = self._settings, self._state, self._settings.data_dir
        db = open_db(data / ("iot-sim.db" if simulated else "iot.db"))
        seed(db, settings, simulated)
        keys = KeyStore(data / ("sim-keys.json" if simulated else "device-keys.json"))
        driver: Driver
        if simulated:
            driver = SimDriver(utc_now, data / "sim-devices.json", 30)
            state.discovery = SimDiscovery()
            state.cloud = state.cloud_driver = None
        else:
            # Home Wi-Fi first; the Tuya cloud when a switch is elsewhere (and a login is saved).
            state.cloud = CloudStore(data / "tuya-cloud.json")
            state.cloud_driver = TuyaCloudDriver(state.cloud)
            driver = AutoDriver(TuyaDriver(keys), state.cloud_driver)
            state.discovery = TuyaDiscovery(settings.lan_subnet)
        state.driver = driver
        state.keys, state.found = keys, {}
        state.service = ControlService(db, driver, utc_now)
        state.scheduler = Scheduler(state.service)
        self.simulated = simulated
        self._tasks = [
            asyncio.create_task(state.service.watch(settings.poll_seconds)),
            asyncio.create_task(state.scheduler.run_forever()),
        ]
