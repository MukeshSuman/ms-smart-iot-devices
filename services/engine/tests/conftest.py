from datetime import UTC, datetime, timedelta

import pytest

from app.config import Settings
from app.db.session import open_db, seed
from app.drivers.sim import SimDriver
from app.service import ControlService


class FakeClock:
    def __init__(self) -> None:
        self.time = datetime(2026, 1, 1, 12, tzinfo=UTC)

    def __call__(self) -> datetime:
        return self.time

    def forward(self, minutes: float) -> None:
        self.time += timedelta(minutes=minutes)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def db():
    engine = open_db(None)
    seed(engine, Settings(_env_file=None))
    return engine


@pytest.fixture
def sim(clock) -> SimDriver:
    return SimDriver(clock)


@pytest.fixture
def service(db, sim, clock) -> ControlService:
    return ControlService(db, sim, clock)
