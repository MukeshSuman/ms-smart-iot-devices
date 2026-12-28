"""Tuya cloud driver: the same switch, reached over the internet like the Smart Life app does.

Used when the switch is not on the home Wi-Fi (for example, the extension board taken to another
house). The countdown still runs inside the switch, so the safety design is unchanged: an ON with a
timer ends on the switch even if the internet or this server goes away.

The free Tuya plan allows about 26,000 calls a month, so a reading is reused for READ_EVERY_S
(about 17,000 reads a month for one device) unless a timer may have ended in between.
"""

import asyncio
import threading
import time
from dataclasses import dataclass
from typing import Any

import tinytuya

from app.cloud import CloudStore
from app.db.models import Device
from app.drivers.base import Driver, DriverError, Reading

READ_EVERY_S = 150
ECHO_WAIT_S = 1.5  # the switch reports a change to the cloud within about a second
ECHO_TRIES = 2


@dataclass
class _Cached:
    reading: Reading
    at: float  # time.monotonic() of the reading


class TuyaCloudDriver(Driver):
    def __init__(self, store: CloudStore, cloud_factory: Any = None) -> None:
        self._store = store
        self._factory = cloud_factory or tinytuya.Cloud
        self._client: Any = None
        self._lock = threading.Lock()
        self._codes: dict[str, dict[str, str]] = {}  # tuya id -> DP number -> code
        self._cache: dict[int, _Cached] = {}

    @property
    def configured(self) -> bool:
        return self._store.get() is not None

    async def read(self, device: Device) -> Reading:
        cached = self._cache.get(device.id or 0)
        if cached and self._still_good(cached):
            return self._aged(cached)
        return await asyncio.to_thread(self._read_now, device)

    async def set_channel(self, device: Device, channel: int, on: bool) -> None:
        dp = device.dp_map[str(channel)]["switch"]
        await asyncio.to_thread(self._write, device, channel, dp, on)

    async def set_countdown(self, device: Device, channel: int, seconds: int) -> None:
        dp = device.dp_map[str(channel)]["timer"]
        if dp is None:
            if seconds:
                raise DriverError(f"{device.name}: switch {channel} has no built-in timer")
            return
        await asyncio.to_thread(self._write, device, channel, dp, seconds)

    def forget(self, device_id: int) -> None:
        self._cache.pop(device_id, None)

    def reset(self) -> None:
        """A new login was saved: log in again on the next call."""
        with self._lock:
            self._client = None
        self._cache.clear()

    # --- internals (worker threads) ---

    @staticmethod
    def _still_good(cached: _Cached) -> bool:
        age = time.monotonic() - cached.at
        if age >= READ_EVERY_S:
            return False
        # A timer that ran out has switched the channel: the old reading is wrong now.
        return all(left == 0 or left > age for left in cached.reading.countdown.values())

    @staticmethod
    def _aged(cached: _Cached) -> Reading:
        age = int(time.monotonic() - cached.at)
        countdown = {
            ch: max(0, left - age) if left else 0 for ch, left in cached.reading.countdown.items()
        }
        return Reading(on=dict(cached.reading.on), countdown=countdown)

    def _read_now(self, device: Device) -> Reading:
        reply = self._request(f"devices/{device.tuya_device_id}")
        result = reply.get("result") or {}
        if not result.get("online"):
            raise DriverError(
                f"{device.name}: switch internet par nahi hai (Tuya cloud ke hisaab se offline)"
            )
        values = {item.get("code"): item.get("value") for item in result.get("status", [])}
        codes = self._codes_for(device)
        on: dict[int, bool] = {}
        countdown: dict[int, int] = {}
        for ch, dps in device.dp_map.items():
            switch_code = codes.get(dps["switch"], f"switch_{ch}")
            if switch_code not in values:
                raise DriverError(f"{device.name}: cloud did not report {switch_code}")
            on[int(ch)] = bool(values[switch_code])
            timer = dps.get("timer")
            timer_code = codes.get(timer, f"countdown_{ch}") if timer else None
            countdown[int(ch)] = int(values.get(timer_code) or 0) if timer_code else 0
        reading = Reading(on=on, countdown=countdown)
        if device.id is not None:
            self._cache[device.id] = _Cached(reading, time.monotonic())
        return reading

    def _write(self, device: Device, channel: int, dp: str, value: bool | int) -> None:
        code = self._codes_for(device).get(dp)
        if code is None:
            code = f"switch_{channel}" if isinstance(value, bool) else f"countdown_{channel}"
        self._request(
            f"devices/{device.tuya_device_id}/commands",
            post={"commands": [{"code": code, "value": value}]},
            ver="v1.0",
            iot03=True,
        )
        # Read back so a lost command is noticed now, not at the next reading.
        for _ in range(ECHO_TRIES):
            time.sleep(ECHO_WAIT_S)
            reading = self._read_now(device)
            if isinstance(value, bool):
                if reading.on[channel] == value:
                    return
            else:
                left = reading.countdown[channel]
                if value - 15 <= left <= value and (left > 0) == (value > 0):
                    return
        if isinstance(value, bool):
            raise DriverError(f"{device.name}: switch {channel} did not change (via cloud)")
        # The cloud accepted the timer but the switch has not reported it yet. Keep what was sent;
        # the next real reading shows the truth, and the watchdog repairs a missing timer.
        cached = self._cache.get(device.id or 0)
        if cached:
            countdown = {**cached.reading.countdown, channel: int(value)}
            reading = Reading(cached.reading.on, countdown)
            self._cache[device.id or 0] = _Cached(reading, time.monotonic())

    def _codes_for(self, device: Device) -> dict[str, str]:
        """DP number -> code (such as "1" -> "switch_1"), asked once per device."""
        tuya_id = device.tuya_device_id or ""
        if tuya_id not in self._codes:
            try:
                reply = self._request(f"devices/{tuya_id}/specifications", ver="v1.1")
            except DriverError:
                return {}  # fall back to switch_N / countdown_N
            spec = reply.get("result") or {}
            codes = {
                str(item["dp_id"]): item["code"]
                for kind in ("status", "functions")
                for item in spec.get(kind, [])
                if "dp_id" in item and "code" in item
            }
            self._codes[tuya_id] = codes
        return self._codes[tuya_id]

    def _request(
        self, uri: str, post: Any = None, ver: str = "v1.0", iot03: bool = False
    ) -> dict[str, Any]:
        with self._lock:
            client = self._connect()
            path = f"iot-03/{uri}" if iot03 else uri
            try:
                self._store.count_call()
                action = "POST" if post else "GET"
                reply = client._tuyaplatform(path, action=action, post=post, ver=ver)
            except Exception as exc:  # network errors of many types
                self._client = None
                problem = type(exc).__name__
                raise DriverError(f"Tuya cloud se baat nahi ho payi ({problem})") from None
        if not reply or not reply.get("success"):
            message = (reply or {}).get("msg") or "no answer"
            if (reply or {}).get("code") in (1010, 1011):  # token expired or invalid
                self._client = None
            raise DriverError(f"Tuya cloud: {message}")
        return reply

    def _connect(self) -> Any:
        if self._client is not None:
            return self._client
        login = self._store.get()
        if login is None:
            raise DriverError("Tuya cloud login save nahi hai (Device page par jodo)")
        try:
            self._store.count_call()  # the login itself is a call
            client = self._factory(
                apiRegion=login.region, apiKey=login.access_id, apiSecret=login.secret
            )
        except Exception as exc:
            raise DriverError(f"Tuya cloud login nahi hua ({type(exc).__name__})") from None
        if getattr(client, "error", None):
            raise DriverError("Tuya cloud login nahi hua. Access ID aur Secret dobara jodo.")
        self._client = client
        return client
