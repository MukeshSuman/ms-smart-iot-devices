"""Failsafe behaviour against the simulator with a fake clock."""

import pytest
from sqlmodel import Session, select

from app.db.models import Device, Event, StateChange
from app.drivers.base import DriverError
from app.drivers.sim import SimDriver
from app.safety.policy import LimitError
from app.service import ControlService

HEATER, NAS, ROUTER, MOBILE = 1, 2, 3, 4
DEV = Device(id=1, site_id=1, name="test")


def events(db, **match) -> list[Event]:
    with Session(db) as session:
        rows = session.exec(select(Event)).all()
    return [e for e in rows if all(getattr(e, k) == v for k, v in match.items())]


async def test_heater_turns_off_when_engine_dies(service, sim, clock):
    await service.switch(HEATER, True, 60, "ui")
    clock.forward(59)
    assert (await sim.read(DEV)).on[HEATER]
    clock.forward(2)  # the service is never called again: the engine is "dead"
    assert not (await sim.read(DEV)).on[HEATER]


async def test_router_comes_back_when_engine_dies(service, sim, clock):
    await service.switch(ROUTER, False, 20, "ui")
    assert not (await sim.read(DEV)).on[ROUTER]
    clock.forward(21)
    assert (await sim.read(DEV)).on[ROUTER]


async def test_countdown_survives_sim_restart(tmp_path, clock):
    path = tmp_path / "sim.json"
    first = SimDriver(clock, path)
    await first.set_channel(DEV, HEATER, True)
    await first.set_countdown(DEV, HEATER, 600)
    clock.forward(11)
    assert not (await SimDriver(clock, path).read(DEV)).on[HEATER]


@pytest.mark.parametrize(
    ("channel", "on", "minutes"),
    [
        (HEATER, True, None),
        (HEATER, True, 91),
        (HEATER, False, 5),  # countdown would switch the heater ON later
        (ROUTER, False, None),
        (ROUTER, False, 31),
        (ROUTER, True, 5),
    ],
)
async def test_bad_commands_are_rejected_and_logged(service, sim, db, channel, on, minutes):
    before = dict(sim.state())
    with pytest.raises(LimitError):
        await service.switch(channel, on, minutes, "ui")
    assert sim.state() == before
    assert len(events(db, source="ui", ok=False)) == 1


async def test_repeated_on_cannot_stretch_a_run(service, clock):
    await service.switch(HEATER, True, 60, "ui")
    clock.forward(50)
    with pytest.raises(LimitError):
        await service.switch(HEATER, True, 60, "ui")
    await service.switch(HEATER, True, 40, "ui")


async def test_heater_must_rest_between_runs(service, clock):
    await service.switch(HEATER, True, 30, "ui")
    await service.switch(HEATER, False, None, "ui")
    clock.forward(0.5)
    with pytest.raises(LimitError):
        await service.switch(HEATER, True, 30, "ui")
    clock.forward(0.5)
    await service.switch(HEATER, True, 30, "ui")  # allowed after 1 min, while still warning


async def test_cool_down_warns_for_five_minutes_without_blocking(service, sim, clock):
    await service.switch(HEATER, True, 30, "ui")
    await service.switch(HEATER, False, None, "ui")
    channel, _ = service._load(HEATER)
    clock.forward(2)
    view = service.channel_view(channel)
    assert view["rest_seconds"] == 0 and 170 <= view["cool_seconds"] <= 180
    clock.forward(3)
    assert service.channel_view(channel)["cool_seconds"] == 0


def test_old_ten_minute_rest_becomes_one_minute_once(tmp_path):
    from sqlmodel import Session as DbSession

    from app.db.models import Channel as ChannelRow
    from app.db.models import Setting
    from app.db.session import open_db

    path = tmp_path / "old.db"
    db = open_db(path)
    with DbSession(db) as s:  # make it look like a database from before this version
        s.delete(s.get(Setting, "migrated:heater_rest_1min"))
        s.add(ChannelRow(id=9, device_id=1, index=1, name="H", appliance_type="heater",
                         safety_profile="heater", min_off_minutes=10))
        s.commit()
    db.dispose()
    db = open_db(path)  # first start of the new version
    with DbSession(db) as s:
        row = s.get(ChannelRow, 9)
        assert row.min_off_minutes == 1
        row.min_off_minutes = 10  # the owner chooses 10 again later
        s.commit()
    db.dispose()
    db = open_db(path)
    with DbSession(db) as s:
        assert s.get(ChannelRow, 9).min_off_minutes == 10  # respected



async def test_off_cancels_countdown(service, sim, clock):
    await service.switch(HEATER, True, 30, "ui")
    await service.switch(HEATER, False, None, "ui")
    clock.forward(31)
    assert not (await sim.read(DEV)).on[HEATER]


async def test_wall_switch_on_gets_a_countdown(service, sim, db):
    await service.refresh(1)
    await sim.set_channel(DEV, HEATER, True)
    service._status[1].read_at = None
    await service.refresh(1)
    assert await sim.get_countdown(DEV, HEATER) == 90 * 60
    assert events(db, source="wall_switch", action="on")


async def test_wall_switch_off_cancels_leftover_countdown(service, sim, clock):
    """Otherwise the device toggles the heater back ON with nobody around."""
    await service.switch(HEATER, True, 60, "ui")
    await sim.set_channel(DEV, HEATER, False)
    clock.forward(1)
    await service.refresh(1)
    clock.forward(120)
    assert not (await sim.read(DEV)).on[HEATER]


async def test_startup_fixes_heater_without_countdown(db, sim, clock):
    await sim.set_channel(DEV, HEATER, True)
    await ControlService(db, sim, clock).refresh(1)
    assert await sim.get_countdown(DEV, HEATER) == 90 * 60


async def test_restart_keeps_remaining_time(db, service, sim, clock):
    await service.switch(HEATER, True, 60, "ui")
    clock.forward(20)
    await sim.set_countdown(DEV, HEATER, 0)  # countdown lost
    await ControlService(db, sim, clock).refresh(1)
    assert await sim.get_countdown(DEV, HEATER) == 40 * 60


async def test_overlong_countdown_is_cut_and_overrun_is_stopped(service, sim, clock):
    await sim.set_channel(DEV, HEATER, True)
    await sim.set_countdown(DEV, HEATER, 10 * 3600)  # e.g. set in the vendor app
    await service.refresh(1)
    assert await sim.get_countdown(DEV, HEATER) == 90 * 60
    await sim.set_countdown(DEV, HEATER, 10 * 3600)
    clock.forward(95)
    await service.refresh(1)
    assert not sim.state()[HEATER]


async def test_failed_countdown_turns_heater_back_off(db, clock):
    class NoCountdown(SimDriver):
        async def set_countdown(self, device, channel, seconds):
            if seconds:
                raise DriverError("countdown refused")

    sim = NoCountdown(clock)
    with pytest.raises(DriverError):
        await ControlService(db, sim, clock).switch(HEATER, True, 30, "ui")
    assert not sim.state()[HEATER]


async def test_ignored_countdown_turns_heater_back_off(db, clock):
    class SilentCountdown(SimDriver):
        async def set_countdown(self, device, channel, seconds):
            pass

    sim = SilentCountdown(clock)
    with pytest.raises(DriverError):
        await ControlService(db, sim, clock).switch(HEATER, True, 30, "ui")
    assert not sim.state()[HEATER]


async def test_timer_switch_off_is_logged_as_timer(service, db, clock):
    await service.switch(HEATER, True, 30, "ui")
    clock.forward(35)
    await service.refresh(1)
    assert events(db, source="timer", action="off")
    assert not events(db, source="wall_switch")


async def test_caps_hold_for_settings(service):
    with pytest.raises(LimitError):
        await service.update_channel(HEATER, {"max_on_minutes": 121})
    with pytest.raises(LimitError):
        await service.update_channel(ROUTER, {"max_off_minutes": 61})
    await service.update_channel(HEATER, {"max_on_minutes": 120})


async def test_normal_channel_is_free(service, sim, clock):
    await service.switch(MOBILE, True, None, "ui")
    await service.switch(MOBILE, False, None, "ui")
    await service.switch(MOBILE, True, 10, "ui")
    clock.forward(11)
    assert not (await sim.read(DEV)).on[MOBILE]


async def test_auto_off_lives_in_the_device(service, sim, clock):
    await service.update_channel(MOBILE, {"auto_off_minutes": 15})
    await service.switch(MOBILE, True, None, "ui")
    clock.forward(16)  # engine dead
    assert not (await sim.read(DEV)).on[MOBILE]


async def test_auto_off_also_covers_the_wall_switch(service, sim, clock):
    await service.update_channel(MOBILE, {"auto_off_minutes": 15})
    await sim.set_channel(DEV, MOBILE, True)
    clock.forward(1)
    await service.refresh(1)
    assert await sim.get_countdown(DEV, MOBILE) == 15 * 60


async def test_wall_switch_off_cancels_a_normal_timer(service, sim, clock):
    await service.switch(MOBILE, True, 30, "ui")
    await sim.set_channel(DEV, MOBILE, False)
    clock.forward(1)
    await service.refresh(1)
    clock.forward(60)
    assert not (await sim.read(DEV)).on[MOBILE]


async def test_auto_off_respects_the_profile(service, clock):
    await service.update_channel(HEATER, {"auto_off_minutes": 20})
    await service.switch(HEATER, True, None, "ui")  # no need to ask for minutes any more
    with pytest.raises(LimitError):
        await service.update_channel(HEATER, {"auto_off_minutes": 91})
    with pytest.raises(LimitError):
        await service.update_channel(ROUTER, {"auto_off_minutes": 20})


def changes(db, channel):
    with Session(db) as session:
        rows = session.exec(select(StateChange).where(StateChange.channel_id == channel)).all()
    return [("?" if r.unknown else r.on, r.source) for r in rows]


async def test_power_cut_is_recorded_as_unknown(service, db, clock):
    await service.switch(MOBILE, True, None, "ui")
    clock.forward(180)
    await service.refresh(1)
    assert changes(db, MOBILE)[-2:] == [("?", "offline"), (True, "back_online")]


async def test_device_timer_fills_the_gap(service, db, clock):
    """The engine was away, but the timer in the device tells what happened."""
    await service.switch(HEATER, True, 60, "ui")
    clock.forward(20)
    await service.refresh(1)  # timer still running as planned: it was ON all the time
    assert changes(db, HEATER)[-1] == (True, "ui")
    clock.forward(300)
    await service.refresh(1)
    assert changes(db, HEATER)[-1] == (False, "timer")
    assert ("?", "offline") not in changes(db, HEATER)


async def test_offline_switch_does_not_keep_pages_waiting(db, clock):
    """Reading an unreachable switch takes 10-30 s; a page load must not wait for it every time."""
    import asyncio

    class Unreachable(SimDriver):
        reads = 0
        gate: asyncio.Event | None = None

        async def read(self, device):
            Unreachable.reads += 1
            if self.gate:
                await self.gate.wait()
            raise DriverError("Device Unreachable")

    sim = Unreachable(clock)
    service = ControlService(db, sim, clock)
    assert (await service.refresh(1)).online is False
    assert Unreachable.reads == 1

    # Right after a failure: answered from memory, no new read.
    assert (await service.refresh(1)).online is False
    assert Unreachable.reads == 1

    # Later a page tries again...
    clock.forward(1)
    sim.gate = asyncio.Event()
    watchdog = asyncio.create_task(service.refresh(1))
    await asyncio.sleep(0)
    assert Unreachable.reads == 2
    # ...and while that read is still running, another page does not wait behind it.
    status = await asyncio.wait_for(service.refresh(1), timeout=1)
    assert status.online is False and Unreachable.reads == 2
    sim.gate.set()
    await watchdog
