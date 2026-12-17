"""Simulated 4-channel switches.

State is kept in a file with absolute deadlines, so countdowns keep running while the
engine is dead, exactly like the real device. That is what makes failsafe testing honest.
"""

import json
from collections.abc import Callable
from datetime import datetime
from math import ceil
from pathlib import Path

from app.db.models import Device
from app.drivers.base import Driver, Reading


class SimDriver(Driver):
    def __init__(
        self, now: Callable[[], datetime], path: Path | None = None, report_every_s: int = 1
    ) -> None:
        self._now = now
        # The real switch reports its countdown in 30 s jumps, always rounded up.
        self._report_every = report_every_s
        self._path = path
        self._on: dict[int, dict[int, bool]] = {}
        self._until: dict[int, dict[int, float]] = {}
        if path and path.exists():
            saved = json.loads(path.read_text())
            self._on = _int_keys(saved["on"])
            self._until = _int_keys(saved["until"])

    def state(self, device_id: int = 1) -> dict[int, bool]:
        """Live ON/OFF of one simulated device."""
        return self._on.setdefault(device_id, {1: False, 2: False, 3: True, 4: False})

    async def read(self, device: Device) -> Reading:
        on, until = self._settle(device.id)
        now = self._now().timestamp()
        jump = self._report_every
        left = {ch: ceil((until[ch] - now) / jump) * jump if ch in until else 0 for ch in on}
        return Reading(on=dict(on), countdown=left)

    async def set_channel(self, device: Device, channel: int, on: bool) -> None:
        state, until = self._settle(device.id)
        if state[channel] != on:
            until.pop(channel, None)  # like the real switch: a change cancels the countdown
        state[channel] = on
        self._save()

    async def set_countdown(self, device: Device, channel: int, seconds: int) -> None:
        _, until = self._settle(device.id)
        if seconds:
            until[channel] = self._now().timestamp() + seconds
        else:
            until.pop(channel, None)
        self._save()

    def power_cut(self, device_id: int = 1) -> None:
        """Like the real switch: ON/OFF is remembered, running countdowns are lost."""
        self._settle(device_id)[1].clear()
        self._save()

    def _settle(self, device_id: int) -> tuple[dict[int, bool], dict[int, float]]:
        """Fire countdowns whose deadline has passed."""
        on, until = self.state(device_id), self._until.setdefault(device_id, {})
        now = self._now().timestamp()
        due = [ch for ch, deadline in until.items() if deadline <= now]
        for channel in due:
            on[channel] = not on[channel]
            del until[channel]
        if due:
            self._save()
        return on, until

    def _save(self) -> None:
        if self._path is None:
            return
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"on": self._on, "until": self._until}))
        tmp.replace(self._path)


def _int_keys(saved: dict) -> dict:
    return {int(d): {int(ch): v for ch, v in channels.items()} for d, channels in saved.items()}
