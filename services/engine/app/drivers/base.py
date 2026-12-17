"""Driver interface. The service layer holds a per-device lock around every call."""

from abc import ABC, abstractmethod
from dataclasses import dataclass

from app.db.models import Device


class DriverError(Exception):
    """The device could not be reached or did not do what it was told."""


@dataclass(frozen=True)
class Reading:
    on: dict[int, bool]
    countdown: dict[int, int]  # seconds left; the channel toggles when it reaches 0


class Driver(ABC):
    @abstractmethod
    async def read(self, device: Device) -> Reading:
        """Read all channels and countdowns in one round trip."""

    @abstractmethod
    async def set_channel(self, device: Device, channel: int, on: bool) -> None: ...

    @abstractmethod
    async def set_countdown(self, device: Device, channel: int, seconds: int) -> None:
        """Start the countdown that runs inside the device. 0 cancels it."""

    def forget(self, device_id: int) -> None:  # noqa: B027 (optional hook)
        """Drop any open connection, because the address or key changed."""

    async def get_state(self, device: Device) -> dict[int, bool]:
        return (await self.read(device)).on

    async def get_countdown(self, device: Device, channel: int) -> int:
        return (await self.read(device)).countdown[channel]

    async def ping(self, device: Device) -> bool:
        try:
            await self.read(device)
        except DriverError:
            return False
        return True
