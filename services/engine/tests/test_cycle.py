"""ON/OFF cycles with the simulator and a fake clock."""

import pytest
from sqlmodel import Session, select

from app.db.models import Device, Event
from app.drivers.sim import SimDriver
from app.safety.policy import LimitError
from app.scheduler.runner import Scheduler
from app.service import ControlService

HEATER, ROUTER, MOBILE = 1, 3, 4
DEV = Device(id=1, site_id=1, name="test")
HOUR_10 = [{"on": 60}, {"off": 10}]


@pytest.fixture
def scheduler(service) -> Scheduler:
    return Scheduler(service)


async def run(scheduler, clock, minutes: float) -> None:
    """Let time pass in small steps, ticking like the real loop."""
    for _ in range(round(minutes * 12)):
        clock.forward(5 / 60)
        await scheduler.tick()


async def start(scheduler, channel, steps, repeat=None) -> int:
    rule = scheduler.save(channel, steps, repeat)
    scheduler.start(rule.id)
    await scheduler.tick()
    return rule.id


@pytest.mark.parametrize("channel", [HEATER, MOBILE])
async def test_hour_on_ten_off_repeats(scheduler, sim, clock, channel):
    await start(scheduler, channel, HOUR_10)
    for _ in range(3):
        assert sim.state()[channel]
        assert await sim.get_countdown(DEV, channel) > 50 * 60  # the device will end it itself
        await run(scheduler, clock, 61)
        assert not sim.state()[channel]
        await run(scheduler, clock, 10)


async def test_different_steps_and_repeat_count(scheduler, sim, clock):
    steps = [{"on": 30}, {"off": 10}, {"on": 15}, {"off": 5}]
    await start(scheduler, MOBILE, steps, repeat=2)
    seen = []
    for _ in range(130):
        await run(scheduler, clock, 1)
        if not seen or seen[-1][0] != sim.state()[MOBILE]:
            seen.append([sim.state()[MOBILE], 0])
        seen[-1][1] += 1
    assert [s[0] for s in seen] == [True, False] * 4
    # The last OFF has no end, so it is not compared.
    assert [s[1] for s in seen[:-1]] == pytest.approx([30, 10, 15, 5, 30, 10, 15], abs=1)
    assert scheduler.view(MOBILE)["status"] == "done"


async def test_engine_dead_leaves_it_off(scheduler, sim, clock):
    await start(scheduler, HEATER, HOUR_10)
    clock.forward(300)
    assert not (await sim.read(DEV)).on[HEATER]


async def test_restart_continues_by_the_clock(scheduler, db, sim, clock):
    await start(scheduler, MOBILE, HOUR_10)
    clock.forward(90)  # 60 ON + 10 OFF + 20 into the next ON
    again = Scheduler(ControlService(db, sim, clock))
    await again.tick()
    assert sim.state()[MOBILE]
    assert await sim.get_countdown(DEV, MOBILE) == 40 * 60


async def test_manual_change_pauses(scheduler, service, sim, clock):
    rule = await start(scheduler, MOBILE, HOUR_10)
    await service.switch(MOBILE, False, None, "ui")
    await run(scheduler, clock, 90)
    assert not sim.state()[MOBILE] and scheduler.view(MOBILE)["status"] == "paused"
    scheduler.start(rule)
    await scheduler.tick()
    await sim.set_channel(DEV, MOBILE, False)  # wall switch
    clock.forward(1)
    await service.refresh(1)
    assert scheduler.view(MOBILE)["status"] == "paused"


async def test_stop(scheduler, sim, clock):
    rule = await start(scheduler, MOBILE, HOUR_10)
    scheduler.stop(rule)
    await run(scheduler, clock, 100)
    assert not (await sim.read(DEV)).on[MOBILE]  # the device timer ended the last ON


async def test_router_cycle_comes_back_on(scheduler, sim, clock):
    await start(scheduler, ROUTER, [{"on": 60}, {"off": 15}])
    await run(scheduler, clock, 61)
    assert not sim.state()[ROUTER]
    clock.forward(20)  # engine dead
    assert (await sim.read(DEV)).on[ROUTER]


async def test_heater_start_waits_for_rest_without_log_noise(scheduler, service, sim, clock, db):
    await service.switch(HEATER, True, 20, "ui")
    await service.switch(HEATER, False, None, "ui")
    await start(scheduler, HEATER, HOUR_10)
    await run(scheduler, clock, 9)
    assert not sim.state()[HEATER]
    await run(scheduler, clock, 2)
    assert sim.state()[HEATER]
    with Session(db) as session:
        assert not session.exec(select(Event).where(Event.ok == False)).all()  # noqa: E712


@pytest.mark.parametrize(
    ("channel", "steps"),
    [
        (HEATER, [{"on": 91}, {"off": 10}]),
        (HEATER, [{"on": 60}, {"off": 9}]),
        (ROUTER, [{"on": 60}, {"off": 31}]),
        (MOBILE, [{"on": 60}, {"on": 10}]),
        (MOBILE, [{"on": 60}, {"off": 0}]),
        (MOBILE, [{"on": 60}]),
    ],
)
async def test_unsafe_plans_are_rejected(scheduler, channel, steps):
    with pytest.raises(LimitError):
        scheduler.save(channel, steps, None)


async def test_coarse_countdown_is_not_a_manual_change(db, clock):
    """The real switch reports 60, 60, 60, 30, ...: its OFF must still count as the timer."""
    sim = SimDriver(clock, report_every_s=30)
    service = ControlService(db, sim, clock)
    scheduler = Scheduler(service)
    await start(scheduler, MOBILE, [{"on": 1}, {"off": 1}], repeat=3)
    for _ in range(24 * 60 // 5):
        clock.forward(5 / 60)
        await service.refresh(1)  # the open dashboard polls all the time
        await scheduler.tick()
        assert scheduler.view(MOBILE)["status"] != "paused"
    assert scheduler.view(MOBILE)["status"] == "done"
    with Session(db) as session:
        assert not session.exec(select(Event).where(Event.source == "wall_switch")).all()
