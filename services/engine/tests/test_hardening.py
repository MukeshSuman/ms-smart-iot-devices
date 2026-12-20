"""Nothing that was asked to end may stay ON: broken network, dead engine, power cuts."""

import asyncio
import random

import pytest
from sqlmodel import Session

from app import heartbeat
from app import service as service_module
from app.config import Settings
from app.db.models import ChannelState, Device
from app.db.session import open_db, seed
from app.drivers.base import DriverError
from app.drivers.sim import SimDriver
from app.safety.policy import LimitError
from app.scheduler.runner import Scheduler
from app.service import ControlService

HEATER, NAS, ROUTER, MOBILE = 1, 2, 3, 4
DEV = Device(id=1, site_id=1, name="test")


class EngineDied(BaseException):
    """Like kill -9: no error handling may run."""


class Flaky(SimDriver):
    """Fails before or after a command took effect, or kills the engine there."""

    def __init__(self, clock, rng=None) -> None:
        super().__init__(clock, report_every_s=30)
        self.rng, self.fail, self.kill, self.offline = rng, 0.0, 0.0, False

    async def _do(self, work):
        if self.offline:
            raise DriverError("offline")
        roll = self.rng.random() if self.rng else 1
        if roll < self.fail / 2:
            raise DriverError("lost request")
        result = await work
        if roll < self.fail:
            raise DriverError("lost reply")
        if self.rng and self.rng.random() < self.kill:
            raise EngineDied
        return result

    async def read(self, device):
        return await self._do(super().read(device))

    async def set_channel(self, device, channel, on):
        await self._do(super().set_channel(device, channel, on))

    async def set_countdown(self, device, channel, seconds):
        await self._do(super().set_countdown(device, channel, seconds))


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    real = asyncio.sleep
    monkeypatch.setattr(service_module.asyncio, "sleep", lambda _: real(0))


async def test_engine_dies_between_on_and_timer(db, clock):
    class DiesBeforeTimer(SimDriver):
        async def set_countdown(self, device, channel, seconds):
            raise EngineDied

    broken = DiesBeforeTimer(clock)
    with pytest.raises(EngineDied):
        await ControlService(db, broken, clock).switch(MOBILE, True, 30, "ui")
    assert broken.state()[MOBILE]  # ON without a timer: the dangerous moment
    healthy = SimDriver(clock)
    healthy.state()[MOBILE] = True
    clock.forward(1)
    await ControlService(db, healthy, clock).refresh(1)  # Docker restarted the engine
    assert 28 * 60 <= await healthy.get_countdown(DEV, MOBILE) <= 30 * 60


async def test_engine_dies_while_adding_a_timer_to_a_socket_that_is_on(db, clock):
    class DiesBeforeTimer(SimDriver):
        async def set_countdown(self, device, channel, seconds):
            if seconds:
                raise EngineDied

    sim = DiesBeforeTimer(clock)
    service = ControlService(db, sim, clock)
    await service.switch(MOBILE, True, None, "ui")
    with pytest.raises(EngineDied):
        await service.switch(MOBILE, True, 30, "ui")
    healthy = SimDriver(clock)
    healthy.state()[MOBILE] = True
    await ControlService(db, healthy, clock).refresh(1)
    assert await healthy.get_countdown(DEV, MOBILE) > 29 * 60


async def test_lost_timer_is_restored_after_power_cut(service, sim, clock):
    await service.switch(MOBILE, True, 60, "ui")
    clock.forward(10)
    sim.power_cut()
    await service.refresh(1)
    assert 49 * 60 <= await sim.get_countdown(DEV, MOBILE) <= 50 * 60


async def test_overdue_socket_is_switched_off(service, sim, clock):
    await service.switch(MOBILE, True, 10, "ui")
    sim.power_cut()
    clock.forward(13)  # came back after the timer should have ended
    await service.refresh(1)
    assert not sim.state()[MOBILE]


async def test_untimed_on_is_left_alone(service, sim, clock):
    await service.switch(MOBILE, True, None, "ui")
    for _ in range(50):
        clock.forward(10)
        await service.refresh(1)
    assert sim.state()[MOBILE]


async def test_failed_timer_switches_a_normal_socket_back_off(db, clock):
    class NoTimer(SimDriver):
        async def set_countdown(self, device, channel, seconds):
            if seconds:
                raise DriverError("refused")

    sim = NoTimer(clock)
    with pytest.raises(DriverError):
        await ControlService(db, sim, clock).switch(MOBILE, True, 30, "ui")
    assert not sim.state()[MOBILE]


async def test_stuck_device_does_not_block_for_ever(db, clock, monkeypatch):
    class Stuck(SimDriver):
        async def read(self, device):
            await asyncio.Event().wait()

    monkeypatch.setattr(service_module, "DRIVER_TIMEOUT_S", 0.05)
    status = await asyncio.wait_for(ControlService(db, Stuck(clock), clock).refresh(1), 2)
    assert not status.online


async def test_starting_a_90_minute_heater_cycle_twice_at_once(service, sim):
    scheduler = Scheduler(service)
    rule = scheduler.save(HEATER, [{"on": 90}, {"off": 10}], None)
    scheduler.start(rule.id)
    await asyncio.gather(scheduler.tick(), scheduler.tick(), scheduler.tick())
    assert sim.state()[HEATER] and scheduler.view(HEATER)["status"] == "running"


def test_heartbeat_notices_a_silent_loop(monkeypatch):
    heartbeat._last.clear()
    heartbeat.beat("loop")
    assert heartbeat.silent() == []
    heartbeat._last["loop"] -= heartbeat.SILENT_S + 1
    assert heartbeat.silent() == ["loop"]
    heartbeat._last.clear()


@pytest.mark.parametrize("seed_number", range(60))
async def test_chaos(clock, seed_number):
    """Random failures, kills, power cuts and hand switching around running cycles."""
    rng = random.Random(seed_number)
    db = open_db(None)
    seed(db, Settings(_env_file=None))
    sim = Flaky(clock, rng)
    engine: ControlService | None = None
    on_since: dict[int, float] = {}
    minute = 0.0

    def boot():
        service = ControlService(db, sim, clock)
        return service, Scheduler(service)

    engine, scheduler = boot()
    for channel, steps in ((HEATER, [{"on": 60}, {"off": 10}]), (MOBILE, [{"on": 20}, {"off": 5}])):
        scheduler.start(scheduler.save(channel, steps, None).id)

    for _ in range(1200):
        clock.forward(0.5)
        minute += 0.5
        sim.fail = rng.choice([0, 0, 0, 0.3])
        sim.kill = 0.01
        if rng.random() < 0.01:
            sim.offline = not sim.offline
        elif sim.offline and rng.random() < 0.2:
            sim.offline = False
        if rng.random() < 0.005:
            sim.power_cut()
        try:
            if rng.random() < 0.01:
                channel, on = rng.choice([HEATER, MOBILE]), rng.random() < 0.7
                if channel == MOBILE:
                    on_since.pop(MOBILE, None)  # a new command starts a new period
                await engine.switch(channel, on, 15 if on else None, "ui")
            if rng.random() < 0.02:
                for channel in (HEATER, MOBILE):
                    if scheduler.view(channel)["status"] == "paused":
                        if channel == MOBILE:
                            on_since.pop(MOBILE, None)
                        scheduler.start(scheduler.view(channel)["id"])
            await engine.refresh(1)
            await scheduler.tick()
        except (DriverError, LimitError):
            pass
        except EngineDied:
            engine, scheduler = boot()  # restart: always
        state = sim._settle(1)[0]
        for channel, limit in ((HEATER, 90), (MOBILE, 20)):
            if not state[channel]:
                on_since.pop(channel, None)
            started = on_since.setdefault(channel, minute) if state[channel] else minute
            # Slack: time to come back online and notice.
            assert minute - started <= limit + 25, (seed_number, channel, minute)

    # Now let it settle for a minute, then everything dies for good.
    sim.offline, sim.fail, sim.kill = False, 0.0, 0.0
    for _ in range(4):
        clock.forward(0.5)
        await engine.refresh(1)
        await scheduler.tick()
    clock.forward(125)
    final = (await sim.read(DEV)).on
    assert not final[HEATER] and not final[MOBILE]
    with Session(db) as session:
        assert session.get(ChannelState, HEATER) is not None


async def test_refused_safety_fix_is_not_hammered(db, clock):
    """A device that refuses every command gets one attempt per 30 s, not one per refresh."""
    from sqlmodel import select

    from app.db.models import Event

    class Refuses(SimDriver):
        async def set_channel(self, device, channel, on):
            raise DriverError("refused")

        async def set_countdown(self, device, channel, seconds):
            raise DriverError("refused")

    sim = Refuses(clock)
    service = ControlService(db, sim, clock)
    await service.refresh(1)
    sim.state()[HEATER] = True  # switched on at the wall: needs a countdown

    def failures() -> int:
        with Session(db) as session:
            rows = session.exec(select(Event).where(Event.source == "failsafe")).all()
        return len([e for e in rows if not e.ok])

    clock.forward(0.1)
    await service.refresh(1)
    first = failures()
    assert first > 0
    for _ in range(4):  # dashboard refreshes every few seconds, for 24 s
        clock.forward(0.1)
        await service.refresh(1)
    assert failures() == first
    clock.forward(0.2)
    await service.refresh(1)
    assert failures() > first  # tried again after the pause


async def test_old_reading_after_a_command_is_not_a_hand_switch(db, clock):
    """The real switch can answer with the previous state once, just after a command."""
    from sqlmodel import select

    from app.db.models import Event

    class Echo(SimDriver):
        echo: dict[int, bool] | None = None

        async def set_channel(self, device, channel, on):
            await super().set_channel(device, channel, on)
            self.stale_next = True

        async def read(self, device):
            reading = await super().read(device)
            if getattr(self, "stale_next", False) and self.echo is not None:
                self.stale_next = False
                return type(reading)(on=dict(self.echo), countdown={c: 0 for c in self.echo})
            return reading

    sim = Echo(clock)
    service = ControlService(db, sim, clock)
    paused: list[int] = []
    service.on_manual_change = lambda channel_id, on: paused.append(channel_id)
    await service.refresh(1)
    sim.echo = dict(sim.state())  # what the switch looked like before the command
    await service.switch(MOBILE, True, 30, "ui")
    paused.clear()  # the command itself is a hand switch; only what follows matters
    sim.stale_next = True
    clock.forward(0.1)  # the dashboard refreshes 6 s later and gets the old answer
    await service.refresh(1)
    with Session(db) as session:
        assert session.get(ChannelState, MOBILE).on
        walls = session.exec(select(Event).where(Event.source == "wall_switch")).all()
    assert walls == [] and paused == []
    assert await sim.get_countdown(DEV, MOBILE) > 29 * 60  # the timer was not touched
    clock.forward(0.2)  # later readings count again: a real hand switch is noticed
    sim.state()[MOBILE] = False
    await service.refresh(1)
    with Session(db) as session:
        assert not session.get(ChannelState, MOBILE).on
