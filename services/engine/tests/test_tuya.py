"""TuyaDriver against a fake tinytuya connection (no hardware)."""

from pathlib import Path

import pytest

from app.db.models import Device
from app.drivers import tuya
from app.drivers.base import DriverError
from app.drivers.discovery import detect_dps
from app.keys import KeyStore

NO_KEYS = KeyStore(Path("/nonexistent/keys.json"))
FULL = {"1": True, "2": False, "3": True, "4": False, "7": 60, "8": 0, "9": 0, "10": 0}


class FakeConnection:
    def __init__(self, replies):
        self.replies = replies
        self.calls = []

    def status(self):
        return self.replies.pop(0)

    def set_value(self, dp, value):
        self.calls.append((dp, value))
        return self.replies.pop(0)

    def __getattr__(self, name):  # set_socket*, close
        return lambda *args: None


@pytest.fixture
def connect(monkeypatch):
    monkeypatch.setenv("KEY", "top-secret")

    def make(*replies):
        fake = FakeConnection(list(replies))
        monkeypatch.setattr(tuya.tinytuya, "Device", lambda *a, **k: fake)
        return fake

    return make


DEVICE = Device(id=1, site_id=1, name="AZIOT", tuya_device_id="x", ip="192.0.2.1",
                protocol_version="3.4", local_key_env_name="KEY", dp_map=detect_dps(FULL))


async def test_read_retries_partial_reply(connect):
    connect({"dps": {"1": True}}, {"dps": FULL})
    reading = await tuya.TuyaDriver(NO_KEYS).read(DEVICE)
    assert reading.on == {1: True, 2: False, 3: True, 4: False}
    assert reading.countdown[1] == 60


async def test_write_retries_then_fails_without_leaking_key(connect):
    fake = connect(*[{"Error": "Network Error"}] * 3)
    with pytest.raises(DriverError) as error:
        await tuya.TuyaDriver(NO_KEYS).set_countdown(DEVICE, 1, 900)
    assert fake.calls == [("7", 900)] * 3
    assert "top-secret" not in str(error.value)


async def test_missing_config_is_explained():
    with pytest.raises(DriverError, match="Add the device again"):
        await tuya.TuyaDriver(NO_KEYS).read(Device(id=1, site_id=1, name="AZIOT"))


def test_detect_dps():
    nine = {"1": True, "2": False, "9": 0, "10": 0, "38": "memory"}
    assert detect_dps(nine) == {
        "1": {"switch": "1", "timer": "9"},
        "2": {"switch": "2", "timer": "10"},
    }
    assert detect_dps(FULL)["4"] == {"switch": "4", "timer": "10"}
    assert detect_dps({"1": True}) == {"1": {"switch": "1", "timer": None}}
    assert detect_dps({"1": "hot"}) == {}
