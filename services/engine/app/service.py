"""The only path to the devices. REST, rules and MCP all go through ControlService,
so the safety limits apply to every one of them."""

import asyncio
import logging
import re
from collections import defaultdict
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import Engine
from sqlmodel import Session, col, select

from app import heartbeat
from app.db.models import Channel, ChannelState, Device, Event, SafetyProfile, Site, StateChange
from app.drivers.base import Driver, DriverError, Reading
from app.drivers.discovery import Found
from app.safety import policy

log = logging.getLogger(__name__)
CACHE_S = 3
# A switch that just failed to answer is not asked again for this long by a page load. Reading an
# unreachable switch takes 10-30 s; pages must not wait for that. The watchdog keeps trying anyway.
OFFLINE_RETRY_S = 30
# No contact for longer than this means we cannot know what the switch did meanwhile.
GAP = timedelta(seconds=150)
VERIFY_ATTEMPTS = 3
# A driver call that takes longer is stuck. It must not hold the device lock for ever.
DRIVER_TIMEOUT_S = 25
# Real devices refresh the countdown they report only every 30 s or so, so it can be too high.
STALE = timedelta(seconds=90)
# After a failed safety correction, wait this long before sending it again. Otherwise every
# dashboard refresh (each few seconds) would hammer a device that keeps refusing.
FIX_BACKOFF = timedelta(seconds=30)
# Right after a command the real switch can still answer a status request with the old state
# (a queued message on the open connection). Within this time such a reading is not a hand
# switch, and nothing is corrected because of it.
SETTLE = timedelta(seconds=10)


class NotFoundError(Exception):
    pass


def outlet_word(mount: str | None) -> str:
    """An extension board has sockets; a wall board has switches."""
    return "Socket" if mount == "extension" else "Switch"


@dataclass
class Status:
    """Connection health and the last good reading of one device."""

    online: bool | None = None
    error: str | None = None
    read_at: datetime | None = None
    failed_at: datetime | None = None
    reading: Reading | None = field(default=None, repr=False)


class ControlService:
    def __init__(self, db: Engine, driver: Driver, now: Callable[[], datetime]) -> None:
        self.db = db
        self.now = now
        self._driver = driver
        # Called with (channel id, new state) when a person switches a channel: automation adapts.
        self.on_manual_change: Callable[[int, bool], None] = lambda channel_id, on: None
        self._locks: defaultdict[int, asyncio.Lock] = defaultdict(asyncio.Lock)
        self._status: defaultdict[int, Status] = defaultdict(Status)
        self._fix_after: dict[int, datetime] = {}  # channel id -> earliest next correction
        self._commanded: dict[int, tuple[bool, datetime]] = {}  # channel id -> (state, until)

    async def switch(self, channel_id: int, on: bool, minutes: int | None, source: str) -> None:
        channel, device = self._load(channel_id)
        if on and minutes is None:
            minutes = channel.auto_off_minutes
        action = "on" if on else "off"
        details: dict[str, Any] = {"minutes": minutes} if minutes else {}
        async with self._locks[device.id]:
            try:
                # Look at the real device first: a wall switch may have changed it.
                await self._sync(device)
                state = self._state(channel.id)
                policy.check_command(channel, on, minutes, state.on, self._age(state))
                await self._apply(device, channel, on, (minutes or 0) * 60, source)
            except (policy.LimitError, DriverError) as exc:
                self._log(channel.id, action, source, False, **details, error=str(exc))
                raise
            self._log(channel.id, action, source, True, **details)
            if not source.startswith("rule:"):
                self.on_manual_change(channel.id, on)

    async def refresh(self, device_id: int) -> Status:
        """Return a recent status, reading the device if the last reading is old."""
        with Session(self.db) as db:
            device = db.get(Device, device_id)
        if device is None:
            raise NotFoundError("Device not found")
        status = self._status[device_id]
        if status.online is False:
            # Offline: answer at once with what we know. Wait neither for another read already in
            # progress (the watchdog) nor for a new one right after a failure.
            lock = self._locks[device_id]
            failed_recently = status.failed_at and (
                self.now() - status.failed_at < timedelta(seconds=OFFLINE_RETRY_S)
            )
            if lock.locked() or failed_recently:
                return status
        async with self._locks[device_id]:
            status = self._status[device_id]
            fresh = status.read_at and self.now() - status.read_at < timedelta(seconds=CACHE_S)
            if not (status.online and fresh):
                try:
                    await self._sync(device)
                except DriverError:
                    pass  # recorded in the status and the event log
            return self._status[device_id]

    async def update_channel(self, channel_id: int, changes: dict[str, Any]) -> Channel:
        channel, device = self._load(channel_id)
        async with self._locks[device.id]:
            if "appliance_type" in changes and "safety_profile" not in changes:
                changes["safety_profile"] = policy.profile_for(changes["appliance_type"])
                if changes["safety_profile"] == SafetyProfile.KEEP_ON:
                    changes.setdefault("auto_off_minutes", None)
            for key, value in changes.items():
                setattr(channel, key, value)
            policy.validate_limits(channel)
            if channel.auto_off_minutes and not self.has_timer(channel):
                raise policy.LimitError(f"{device.name} has no built-in timer for auto OFF.")
            with Session(self.db, expire_on_commit=False) as db:
                channel = db.merge(channel)
                db.commit()
            self._log(channel_id, "settings", "ui", True, **changes)
            try:
                await self._sync(device)  # new limits apply to a run already in progress
            except DriverError:
                pass
        return channel

    def update_device(self, device_id: int, changes: dict[str, Any]) -> Device:
        with Session(self.db, expire_on_commit=False) as db:
            device = db.get(Device, device_id)
            if device is None:
                raise NotFoundError("Device not found")
            for key, value in changes.items():
                setattr(device, key, value)
            word = outlet_word(device.mount)
            for channel in db.exec(select(Channel).where(Channel.device_id == device_id)):
                # Only names nobody has chosen yet follow the way the device is installed.
                if re.fullmatch(r"(Switch|Socket) \d+", channel.name):
                    channel.name = f"{word} {channel.index}"
            db.commit()
        return device

    def add_device(
        self, found: Found, name: str, mount: str | None, channels: list[tuple[str, str]]
    ) -> int:
        """Save a discovered device with (name, appliance type) for each switch.

        For a device that is already saved, only the connection details are updated."""
        with Session(self.db) as db:
            device = db.exec(
                select(Device).where(Device.tuya_device_id == found.tuya_id)
            ).first()
            is_new = device is None
            if device is None:
                site = db.exec(select(Site).order_by(col(Site.id))).first()
                assert site is not None and site.id is not None  # created by seed()
                device = Device(site_id=site.id, name=name, tuya_device_id=found.tuya_id)
            device.ip, device.protocol_version = found.ip, found.version
            device.dp_map = found.dp_map
            db.add(device)
            db.flush()
            assert device.id is not None
            if is_new:
                device.mount = mount
                for index, (channel_name, kind) in enumerate(channels, start=1):
                    channel = Channel(
                        device_id=device.id,
                        index=index,
                        name=channel_name or f"{outlet_word(mount)} {index}",
                        appliance_type=kind,
                        safety_profile=policy.profile_for(kind),
                    )
                    policy.validate_limits(channel)
                    db.add(channel)
            device_id = device.id
            db.commit()
        self._driver.forget(device_id)
        self._status.pop(device_id, None)
        self._log(None, "device_added" if is_new else "device_updated", "ui", True, device=name)
        return device_id

    async def watch(self, interval_s: int) -> None:
        """Watchdog. The first pass is the startup reconciliation."""
        while True:
            heartbeat.beat("watchdog")
            try:
                with Session(self.db) as db:
                    ids = db.exec(select(Device.id).where(col(Device.enabled))).all()
                for device_id in ids:
                    heartbeat.beat("watchdog")
                    await self.refresh(device_id)
            except Exception:
                log.exception("Watchdog pass failed; retrying")  # it must never die
            await asyncio.sleep(interval_s)

    def has_timer(self, channel: Channel) -> bool:
        with Session(self.db) as db:
            device = db.get(Device, channel.device_id)
        dps = device.dp_map.get(str(channel.index)) if device else None
        return dps is None or bool(dps["timer"])  # the simulator has no DPs, but has timers

    def channel_view(self, channel: Channel) -> dict[str, Any]:
        with Session(self.db) as db:
            state = db.get(ChannelState, channel.id)
        if state is None:
            return {
                "on": None, "seconds_left": 0, "rest_seconds": 0, "cool_seconds": 0,
                "state_seconds": None,
            }
        left = (state.countdown_until - self.now()).total_seconds() if state.countdown_until else 0
        age = self._age(state)
        return {
            "on": state.on,
            "seconds_left": max(0, round(left)),
            "rest_seconds": policy.rest_left(channel, state.on, age),
            "cool_seconds": policy.cool_left(channel, state.on, age),
            "state_seconds": None if age is None else round(age),
        }

    # --- internals: the device lock must be held ---

    async def _sync(self, device: Device) -> None:
        """Read the device, record changes made elsewhere, and repair failsafe countdowns."""
        status = self._status[device.id]
        try:
            reading = await self._call(device, self._driver.read(device))
        except DriverError as exc:
            if status.online is not False:
                self._log(None, "offline", "watchdog", False, device=device.name, error=str(exc))
            status.online, status.error, status.failed_at = False, str(exc), self.now()
            raise
        if status.online is False:
            self._log(None, "online", "watchdog", True, device=device.name)
        status.online, status.error = True, None
        status.reading, status.read_at = reading, self.now()

        with Session(self.db) as db:
            channels = db.exec(select(Channel).where(Channel.device_id == device.id)).all()
        for channel in channels:
            on, countdown = reading.on[channel.index], reading.countdown[channel.index]
            if self._stale(channel.id, on):
                continue
            state, changed = self._observe(channel, on, countdown, device.last_seen)
            await self._enforce(device, channel, state, countdown, changed)
        with Session(self.db) as db:
            seen = db.get(Device, device.id)
            assert seen is not None
            seen.last_seen = device.last_seen = self.now()
            db.commit()

    def _observe(
        self, channel: Channel, on: bool, countdown: int, last_seen: datetime | None
    ) -> tuple[ChannelState, str | None]:
        """Compare with the last known state. Returns the source of a change, if any."""
        now = self.now()
        changed: str | None = None
        gap = last_seen is not None and now - last_seen > GAP
        with Session(self.db, expire_on_commit=False) as db:
            state = db.get(ChannelState, channel.id)
            if state is None:
                # OFF since an unknown time must not make a heater wait for its rest period.
                # Everything else starts its clock now.
                self._record(db, channel.id, on, now, "first_seen")
                unknown = not on and policy.safe_state(channel) is not True
                state = ChannelState(
                    channel_id=channel.id, on=on, changed_at=None if unknown else now
                )
            # End time of our own command that got through although we never heard back.
            ours = state.intent_until if on != (policy.safe_state(channel) or False) else None
            if state.on != on:
                until = state.countdown_until
                if gap and not (until and until <= now):
                    self._record(db, channel.id, state.on, last_seen, "offline", unknown=True)
                by_timer = until is not None and until <= now + timedelta(seconds=5)
                state.on = on
                state.changed_at = min(until, now) if by_timer and until else now
                state.countdown_until = ours
                # After a power cut the new state is nobody's decision.
                source = (
                    "timer" if by_timer
                    else "recovered" if ours
                    else "back_online" if gap
                    else "wall_switch"
                )
                self._record(db, channel.id, on, state.changed_at, source)
                changed = source
            elif gap and not self._timer_ran_on(state, countdown):
                self._record(db, channel.id, on, last_seen, "offline", unknown=True)
                self._record(db, channel.id, on, now, "back_online")
            if countdown:
                reported = now + timedelta(seconds=countdown)
                known = state.countdown_until
                # Keep our own end time unless the timer was clearly changed elsewhere.
                if known is None or not known <= reported <= known + STALE:
                    state.countdown_until = reported
            elif on == (policy.safe_state(channel) or False):
                state.countdown_until = None  # nothing left to end
            elif ours:
                state.countdown_until = ours
            state.intent_until = None
            db.add(state)
            db.commit()
        if changed:
            self._log(channel.id, "on" if on else "off", changed, True)
        if changed == "wall_switch":
            self.on_manual_change(channel.id, on)
        return state, changed

    def _timer_ran_on(self, state: ChannelState, countdown: int) -> bool:
        """The device timer is where it should be, so nothing happened while out of contact."""
        if not (countdown and state.countdown_until):
            return False
        expected = (state.countdown_until - self.now()).total_seconds()
        return abs(expected - countdown) <= STALE.total_seconds()

    async def _enforce(
        self,
        device: Device,
        channel: Channel,
        state: ChannelState,
        countdown: int,
        changed: str | None,
    ) -> None:
        planned = None
        if state.countdown_until:
            planned = (state.countdown_until - self.now()).total_seconds()
        fix = policy.failsafe(channel, state.on, countdown, self._age(state) or 0, planned)
        if changed in ("wall_switch", "back_online") and not state.on and countdown:
            # Switched off by hand before its timer ended: the timer would switch it ON again.
            fix = fix or policy.SetCountdown(0)
        if fix is None:
            self._fix_after.pop(channel.id, None)
            return
        if self.now() < self._fix_after.get(channel.id, self.now()):
            return  # the last attempt failed moments ago
        if isinstance(fix, policy.GoSafe):
            target, seconds, action = not state.on, 0, "forced_safe"
        else:
            target, seconds, action = state.on, fix.seconds, "countdown"
        try:
            await self._apply(device, channel, target, seconds, "failsafe")
            self._log(channel.id, action, "failsafe", True, seconds=seconds)
            self._fix_after.pop(channel.id, None)
        except DriverError as exc:
            # Keep going: the other channels still need their checks. Retried after a pause.
            self._log(channel.id, action, "failsafe", False, error=str(exc))
            self._fix_after[channel.id] = self.now() + FIX_BACKOFF

    async def _apply(
        self, device: Device, channel: Channel, on: bool, seconds: int, source: str
    ) -> None:
        """Switch, set the countdown, then read back to prove that both really happened.

        The order matters. On the real switch a change of state cancels its countdown, so
        sending both in one message leaves it ON with no timer (tested on 2026-12-17)."""
        self._save_intent(channel.id, seconds)
        try:
            await self._call(device, self._driver.set_channel(device, channel.index, on))
            await self._call(device, self._driver.set_countdown(device, channel.index, seconds))
            await self._verify(device, channel, on, seconds)
        except DriverError:
            safe = policy.safe_state(channel)
            if safe is None and on and seconds:
                safe = False  # asked for a limited time: without the timer it must not stay ON
            if safe is not None and on != safe:
                # Never leave a channel unsafe without a proven failsafe. Even a failed
                # "on" may have reached the device.
                await self._retreat(device, channel, safe)
            raise
        self._save_state(channel.id, on, seconds, source)

    async def _call[T](self, device: Device, work: Awaitable[T]) -> T:
        try:
            async with asyncio.timeout(DRIVER_TIMEOUT_S):
                return await work
        except TimeoutError:
            self._driver.forget(device.id)
            raise DriverError(f"{device.name}: the device did not answer in time") from None

    def _save_intent(self, channel_id: int, seconds: int) -> None:
        with Session(self.db) as db:
            state = db.get(ChannelState, channel_id)
            if state:
                until = self.now() + timedelta(seconds=seconds) if seconds else None
                state.intent_until = until
                db.commit()

    async def _verify(self, device: Device, channel: Channel, on: bool, seconds: int) -> None:
        for attempt in range(VERIFY_ATTEMPTS):
            if attempt:
                await asyncio.sleep(0.3)  # the device may report the old value briefly
            reading = await self._call(device, self._driver.read(device))
            left = reading.countdown[channel.index]
            timer_ok = seconds - 15 <= left <= seconds and (left > 0) == (seconds > 0)
            if reading.on[channel.index] == on and timer_ok:
                return
        raise DriverError(f"{channel.name}: the device did not confirm the command")

    async def _retreat(self, device: Device, channel: Channel, safe: bool) -> None:
        try:
            await self._call(device, self._driver.set_channel(device, channel.index, safe))
            await self._call(device, self._driver.set_countdown(device, channel.index, 0))
        except DriverError as exc:
            self._log(channel.id, "forced_safe", "failsafe", False, error=str(exc))
            return
        self._save_state(channel.id, safe, 0, "failsafe")
        self._log(channel.id, "forced_safe", "failsafe", True)

    @staticmethod
    def _record(
        db: Session, channel_id: int, on: bool, at: datetime, source: str, unknown: bool = False
    ) -> None:
        db.add(StateChange(channel_id=channel_id, on=on, at=at, source=source, unknown=unknown))

    def _stale(self, channel_id: int, on: bool) -> bool:
        commanded = self._commanded.get(channel_id)
        if commanded is None:
            return False
        state, until = commanded
        if self.now() >= until:
            del self._commanded[channel_id]
            return False
        if on != state:
            log.info("Channel %s: ignoring an old reading right after a command", channel_id)
        return on != state

    def _save_state(self, channel_id: int, on: bool, seconds: int, source: str) -> None:
        now = self.now()
        self._commanded[channel_id] = (on, now + SETTLE)
        with Session(self.db) as db:
            state = db.get(ChannelState, channel_id) or ChannelState(channel_id=channel_id, on=on)
            if state.on != on:
                state.on, state.changed_at = on, now
                self._record(db, channel_id, on, now, source)
            state.countdown_until = now + timedelta(seconds=seconds) if seconds else None
            state.intent_until = None
            db.add(state)
            db.commit()

    def _load(self, channel_id: int) -> tuple[Channel, Device]:
        with Session(self.db) as db:
            channel = db.get(Channel, channel_id)
            device = db.get(Device, channel.device_id) if channel else None
        if channel is None or device is None:
            raise NotFoundError("Channel not found")
        return channel, device

    def _state(self, channel_id: int) -> ChannelState:
        with Session(self.db) as db:
            state = db.get(ChannelState, channel_id)
        assert state is not None  # _sync always creates it
        return state

    def _age(self, state: ChannelState) -> float | None:
        return (self.now() - state.changed_at).total_seconds() if state.changed_at else None

    def _log(
        self, channel_id: int | None, action: str, source: str, ok: bool, **details: Any
    ) -> None:
        with Session(self.db) as db:
            db.add(Event(ts=self.now(), channel_id=channel_id, action=action, source=source,
                         ok=ok, details=details))
            db.commit()
