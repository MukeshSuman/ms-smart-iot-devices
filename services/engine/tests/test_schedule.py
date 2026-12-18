"""Daily schedules: time math, safety checks, and the runner against the simulator."""

from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

import pytest

from app.db.models import Channel, Device
from app.drivers.sim import SimDriver
from app.safety.policy import LimitError
from app.scheduler import timetable
from app.scheduler.runner import Scheduler
from app.service import ControlService

IST = ZoneInfo("Asia/Kolkata")
EVERY_DAY = [0, 1, 2, 3, 4, 5, 6]
HEATER, MOBILE, ROUTER = 1, 4, 3
DEV = Device(id=1, site_id=1, name="test")


def slot(start: str, end: str, days=EVERY_DAY) -> dict:
    return {"start": start, "end": end, "days": days}


def at(day: int, hhmm: str) -> datetime:
    """A time in IST on a day of January 2026; 1 January 2026 is a Thursday."""
    hour, minute = map(int, hhmm.split(":"))
    return datetime(2026, 1, day, hour, minute, tzinfo=IST).astimezone(UTC)


def channel(profile: str = "normal") -> Channel:
    return Channel(
        device_id=1, index=1, name="Socket", appliance_type="x", safety_profile=profile,
        max_on_minutes=90, min_off_minutes=10, max_off_minutes=30,
    )


# --- time math ---

def test_slot_crossing_midnight_belongs_to_the_day_it_starts():
    slots = timetable.parse({"slots": [slot("23:00", "03:00", [3])]})  # Thursday night
    window = timetable.current(slots, IST, at(2, "01:30"))  # Friday 01:30
    assert window and window.start == at(1, "23:00") and window.end == at(2, "03:00")
    assert timetable.current(slots, IST, at(2, "03:00")) is None
    assert timetable.current(slots, IST, at(2, "23:30")) is None  # Friday is not chosen


def test_next_window():
    slots = timetable.parse({"slots": [slot("21:00", "23:00"), slot("05:00", "06:00", [5, 6])]})
    assert timetable.upcoming(slots, IST, at(1, "22:00")).start == at(2, "21:00")  # Fri: no 05:00
    assert timetable.upcoming(slots, IST, at(2, "23:30")).start == at(3, "05:00")  # Saturday


@pytest.mark.parametrize("slots, message", [
    ([slot("21:00", "23:00"), slot("22:30", "23:30")], "chadh"),
    ([slot("21:00", "21:00")], "alag"),
    ([slot("9:00", "10:00")], "HH:MM"),
    ([slot("21:00", "22:00", [])], "din"),
    ([], "1 se"),
])
def test_rejected_plans(slots, message):
    with pytest.raises(LimitError, match=message):
        timetable.validate(channel(), timetable.parse({"slots": slots}))


def test_heater_limits():
    heater = channel("heater")
    def check(*slots):
        timetable.validate(heater, timetable.parse({"slots": list(slots)}))

    check(slot("21:00", "22:30"), slot("22:40", "23:30"))
    with pytest.raises(LimitError, match="90 min ON"):
        check(slot("21:00", "23:00"))
    with pytest.raises(LimitError, match="90 min ON"):  # touching slots run as one
        check(slot("21:00", "22:00"), slot("22:00", "23:00"))
    with pytest.raises(LimitError, match="10 min OFF"):
        check(slot("21:00", "22:00"), slot("22:05", "23:00"))


def test_router_has_no_schedule():
    with pytest.raises(LimitError, match="hamesha ON"):
        timetable.validate(channel("keep_on"), timetable.parse({"slots": [slot("21:00", "22:00")]}))


def test_a_normal_socket_may_be_on_all_week_long_slots():
    timetable.validate(channel(), timetable.parse({"slots": [slot("09:00", "08:59")]}))


# --- runner ---

async def is_on(sim: SimDriver, channel: int) -> bool:
    """Read like the engine would, so due device timers fire first."""
    return (await sim.read(DEV)).on[channel]

@pytest.fixture
def scheduler(service):
    return Scheduler(service)


async def run(scheduler, clock, until: datetime, step_s: int = 30):
    while clock.time < until:
        clock.time = min(until, clock.time + timedelta(seconds=step_s))
        await scheduler.tick()


async def test_on_at_slot_start_and_off_by_the_device_timer(scheduler, service, sim, clock):
    clock.time = at(1, "20:00")
    schedule = scheduler.save_schedule(MOBILE, [slot("21:00", "23:00")])
    scheduler.start_schedule(schedule.id)
    await run(scheduler, clock, at(1, "20:59"))
    assert not sim.state()[MOBILE]
    await run(scheduler, clock, at(1, "21:01"))
    assert sim.state()[MOBILE]
    left = await sim.get_countdown(DEV, MOBILE)
    assert 118 * 60 <= left <= 120 * 60  # the device itself ends it at 23:00
    await run(scheduler, clock, at(1, "22:59"))
    assert sim.state()[MOBILE]
    clock.time = at(1, "23:00") + timedelta(seconds=30)
    assert not await is_on(sim, MOBILE)  # no engine involved: the switch's own timer


async def test_server_dead_during_slot_still_ends_on_time(scheduler, sim, clock):
    clock.time = at(1, "20:59")
    scheduler.start_schedule(scheduler.save_schedule(MOBILE, [slot("21:00", "22:00")]).id)
    await run(scheduler, clock, at(1, "21:01"))
    clock.time = at(1, "22:01")  # nothing ticks: the engine is dead
    assert not await is_on(sim, MOBILE)


async def test_starting_inside_a_slot_runs_the_rest_of_it(scheduler, sim, clock):
    clock.time = at(1, "22:00")
    scheduler.start_schedule(scheduler.save_schedule(MOBILE, [slot("21:00", "23:00")]).id)
    await scheduler.tick()
    assert sim.state()[MOBILE]
    assert 59 * 60 <= await sim.get_countdown(DEV, MOBILE) <= 60 * 60


async def test_hand_switch_skips_only_this_slot(scheduler, service, sim, clock):
    clock.time = at(1, "20:59")
    scheduler.start_schedule(scheduler.save_schedule(MOBILE, [slot("21:00", "22:00")]).id)
    await run(scheduler, clock, at(1, "21:05"))
    await service.switch(MOBILE, False, None, "ui")
    await run(scheduler, clock, at(1, "21:30"))
    assert not sim.state()[MOBILE]  # not switched back on
    view = scheduler.view_schedule(MOBILE)
    assert view["enabled"] and view["handled"]
    await run(scheduler, clock, at(2, "21:01"), step_s=600)
    assert sim.state()[MOBILE]  # the next day's slot runs again


async def test_restart_does_not_repeat_a_slot(service, sim, clock):
    clock.time = at(1, "20:59")
    first = Scheduler(service)
    first.start_schedule(first.save_schedule(MOBILE, [slot("21:00", "22:00")]).id)
    await run(first, clock, at(1, "21:01"))
    await service.switch(MOBILE, False, None, "ui")  # skipped by hand
    again = Scheduler(ControlService(service.db, sim, clock))  # engine restarted
    await run(again, clock, at(1, "21:10"))
    assert not sim.state()[MOBILE]


async def test_missed_start_while_engine_was_down(service, sim, clock):
    clock.time = at(1, "20:00")
    first = Scheduler(service)
    first.start_schedule(first.save_schedule(MOBILE, [slot("21:00", "22:00")]).id)
    clock.time = at(1, "21:40")  # back at 21:40
    await Scheduler(service).tick()
    assert sim.state()[MOBILE]
    assert 19 * 60 <= await sim.get_countdown(DEV, MOBILE) <= 20 * 60


async def test_touching_slots_get_one_timer(scheduler, sim, clock):
    clock.time = at(1, "20:59")
    touching = [slot("21:00", "22:00"), slot("22:00", "23:00")]
    scheduler.start_schedule(scheduler.save_schedule(MOBILE, touching).id)
    await run(scheduler, clock, at(1, "21:01"))
    assert 118 * 60 <= await sim.get_countdown(DEV, MOBILE) <= 120 * 60


async def test_heater_slot_respects_the_limits(scheduler, sim, clock):
    clock.time = at(1, "20:59")
    scheduler.start_schedule(scheduler.save_schedule(HEATER, [slot("21:00", "22:30")]).id)
    await run(scheduler, clock, at(1, "21:01"))
    assert sim.state()[HEATER] and await sim.get_countdown(DEV, HEATER) <= 90 * 60
    clock.time = at(1, "22:31")
    assert not await is_on(sim, HEATER)


async def test_cycle_and_schedule_exclude_each_other(scheduler, clock):
    clock.time = at(1, "12:00")
    schedule = scheduler.save_schedule(MOBILE, [slot("21:00", "22:00")])
    scheduler.start_schedule(schedule.id)
    rule = scheduler.save(MOBILE, [{"on": 10}, {"off": 5}], None)
    scheduler.start(rule.id)
    assert not scheduler.view_schedule(MOBILE)["enabled"]
    scheduler.start_schedule(schedule.id)
    assert scheduler.view(MOBILE)["status"] == "stopped"


async def test_stopping_keeps_the_device_timer(scheduler, sim, clock):
    clock.time = at(1, "20:59")
    schedule = scheduler.save_schedule(MOBILE, [slot("21:00", "22:00")])
    scheduler.start_schedule(schedule.id)
    await run(scheduler, clock, at(1, "21:01"))
    scheduler.stop_schedule(schedule.id)
    clock.time = at(1, "22:01")
    assert not await is_on(sim, MOBILE)


def test_api_round_trip(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from app.config import get_settings
    from app.main import app

    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("API_TOKEN", "secret")
    get_settings.cache_clear()
    try:
        with TestClient(app, headers={"Authorization": "Bearer secret"}) as c:
            def save(channel_id, start):
                body = {"channel_id": channel_id, "slots": [slot(start, "23:00")]}
                return c.post("/api/schedules", json=body)

            bad = save(1, "21:00")
            assert bad.status_code == 409 and "90 min" in bad.json()["detail"]
            assert save(4, "25:00").status_code == 422
            saved = save(4, "21:00")
            schedule_id = saved.json()["id"]
            assert c.post(f"/api/schedules/{schedule_id}/enable").status_code == 204
            view = c.get("/api/devices/1/state").json()["channels"][3]["schedule"]
            assert view["enabled"] and view["slots"][0]["start"] == "21:00" and view["next"]
            assert c.post(f"/api/schedules/{schedule_id}/disable").status_code == 204
    finally:
        get_settings.cache_clear()
