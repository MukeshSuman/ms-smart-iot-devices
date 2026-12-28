"""Tuya cloud driver and the home-Wi-Fi-first auto driver, against a fake Tuya cloud."""

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session

from app.cloud import CloudLogin, CloudStore
from app.config import get_settings
from app.db.models import Device
from app.drivers import auto as auto_module
from app.drivers import tuya_cloud
from app.drivers.auto import AutoDriver
from app.drivers.base import DriverError, Reading
from app.drivers.tuya_cloud import TuyaCloudDriver
from app.main import app
from app.service import ControlService

DP_MAP = {str(n): {"switch": str(n), "timer": str(n + 6)} for n in range(1, 5)}


class FakeCloud:
    """Answers like the Tuya OpenAPI for one 4-gang switch."""

    def __init__(self, apiRegion, apiKey, apiSecret):  # noqa: N803 (tinytuya's names)
        self.error = None if apiSecret == "good" else {"Error": "login failed"}
        self.calls: list[str] = []

    online = True
    ignore_switch = False
    state = {f"switch_{n}": False for n in range(1, 5)} | {f"countdown_{n}": 0 for n in range(1, 5)}

    def _tuyaplatform(self, uri, action="GET", post=None, ver="v1.0"):
        self.calls.append(uri)
        cls = type(self)
        if uri.endswith("/specifications"):
            items = [{"dp_id": n, "code": f"switch_{n}"} for n in range(1, 5)]
            items += [{"dp_id": n + 6, "code": f"countdown_{n}"} for n in range(1, 5)]
            return {"success": True, "result": {"functions": items, "status": items}}
        if uri.endswith("/commands"):
            if not cls.online:
                return {"success": False, "code": 2001, "msg": "device is offline"}
            for command in post["commands"]:
                if command["code"].startswith("switch_") and cls.ignore_switch:
                    continue
                cls.state[command["code"]] = command["value"]
                if command["code"].startswith("switch_"):  # like the real switch
                    cls.state["countdown_" + command["code"][7:]] = 0
            return {"success": True}
        status = [{"code": k, "value": v} for k, v in cls.state.items()]
        return {"success": True, "result": {"online": cls.online, "status": status}}


@pytest.fixture(autouse=True)
def fresh_fake(monkeypatch):
    FakeCloud.online, FakeCloud.ignore_switch = True, False
    FakeCloud.state = {f"switch_{n}": False for n in range(1, 5)} | {
        f"countdown_{n}": 0 for n in range(1, 5)
    }
    monkeypatch.setattr(tuya_cloud, "ECHO_WAIT_S", 0)
    now = [1000.0]
    monkeypatch.setattr(tuya_cloud.time, "monotonic", lambda: now[0])
    return now


@pytest.fixture
def store(tmp_path):
    s = CloudStore(tmp_path / "tuya-cloud.json")
    s.save(CloudLogin("id", "good"))
    return s


def device() -> Device:
    return Device(id=1, site_id=1, name="Board", tuya_device_id="t1", ip="192.0.2.9", dp_map=DP_MAP)


async def test_reads_codes_and_reuses_a_recent_reading(store, fresh_fake):
    cloud = TuyaCloudDriver(store, FakeCloud)
    FakeCloud.state["switch_2"] = True
    reading = await cloud.read(device())
    assert reading.on == {1: False, 2: True, 3: False, 4: False}
    before = store.calls_this_month()
    fresh_fake[0] += 60
    await cloud.read(device())
    assert store.calls_this_month() == before  # within READ_EVERY_S: no API call
    fresh_fake[0] += tuya_cloud.READ_EVERY_S
    await cloud.read(device())
    assert store.calls_this_month() == before + 1


async def test_a_running_timer_is_aged_and_forces_a_read_when_it_ends(store, fresh_fake):
    cloud = TuyaCloudDriver(store, FakeCloud)
    FakeCloud.state |= {"switch_1": True, "countdown_1": 100}
    await cloud.read(device())
    fresh_fake[0] += 40
    assert (await cloud.read(device())).countdown[1] == 60
    FakeCloud.state |= {"switch_1": False, "countdown_1": 0}  # the switch's timer ran out
    fresh_fake[0] += 70
    assert (await cloud.read(device())).on[1] is False  # not the stale cached ON


async def test_write_is_read_back(store):
    cloud = TuyaCloudDriver(store, FakeCloud)
    await cloud.set_channel(device(), 1, True)
    await cloud.set_countdown(device(), 1, 1800)
    reading = await cloud.read(device())
    assert reading.on[1] and reading.countdown[1] == 1800
    FakeCloud.ignore_switch = True
    with pytest.raises(DriverError, match="did not change"):
        await cloud.set_channel(device(), 1, False)


async def test_offline_in_the_cloud_is_an_error(store):
    FakeCloud.online = False
    with pytest.raises(DriverError, match="internet par nahi"):
        await TuyaCloudDriver(store, FakeCloud).read(device())


async def test_no_login_or_a_bad_one(tmp_path):
    with pytest.raises(DriverError, match="login save nahi"):
        await TuyaCloudDriver(CloudStore(tmp_path / "x.json"), FakeCloud).read(device())
    bad = CloudStore(tmp_path / "bad.json")
    bad.save(CloudLogin("id", "wrong"))
    with pytest.raises(DriverError, match="login nahi hua"):
        await TuyaCloudDriver(bad, FakeCloud).read(device())


class DeadLocal:
    """The home Wi-Fi driver for a switch that is in another house."""

    def __init__(self) -> None:
        self.reads = 0

    async def read(self, device):
        self.reads += 1
        raise DriverError("no answer")

    def forget(self, device_id):
        pass


async def test_auto_falls_back_to_the_cloud_and_retries_home_later(store, fresh_fake, monkeypatch):
    local = DeadLocal()
    driver = AutoDriver(local, TuyaCloudDriver(store, FakeCloud))
    assert isinstance(await driver.read(device()), Reading)
    assert driver.route(1) == "cloud" and local.reads == 1

    async def closed(device):
        return False

    monkeypatch.setattr(AutoDriver, "_port_open", staticmethod(closed))
    monkeypatch.setattr(auto_module.time, "monotonic", lambda: fresh_fake[0])
    fresh_fake[0] += 60
    await driver.read(device())
    assert local.reads == 1  # not tried again so soon
    fresh_fake[0] += auto_module.LOCAL_RETRY_S
    await driver.read(device())
    assert local.reads == 1 and driver.route(1) == "cloud"  # port closed: no slow local try


async def test_auto_without_a_cloud_login_behaves_as_before(tmp_path):
    driver = AutoDriver(DeadLocal(), TuyaCloudDriver(CloudStore(tmp_path / "none.json"), FakeCloud))
    with pytest.raises(DriverError, match="no answer"):
        await driver.read(device())
    assert driver.route(1) == "local"


async def test_heater_on_through_the_cloud_keeps_its_failsafe(db, clock, store):
    with Session(db) as session:
        board = session.get(Device, 1)
        board.dp_map, board.ip = DP_MAP, "192.0.2.9"
        session.add(board)
        session.commit()
    service = ControlService(db, AutoDriver(DeadLocal(), TuyaCloudDriver(store, FakeCloud)), clock)
    await service.switch(1, True, 30, "ui")
    assert FakeCloud.state["switch_1"] is True
    assert FakeCloud.state["countdown_1"] == 30 * 60  # the switch ends it by itself


def test_cloud_api_never_returns_the_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENV", "live")
    monkeypatch.setenv("API_TOKEN", "secret")
    monkeypatch.setattr("app.api.cloud._works", lambda login: login.secret == "good")
    get_settings.cache_clear()
    try:
        with TestClient(app, headers={"Authorization": "Bearer secret"}) as c:
            assert c.get("/api/cloud").json()["configured"] is False
            bad = c.post("/api/cloud", json={"access_id": "id", "access_secret": "nope"})
            assert bad.status_code == 409 and "nope" not in bad.text
            good = c.post("/api/cloud", json={"access_id": "id", "access_secret": "good"})
            assert good.status_code == 200 and good.json()["configured"] is True
            assert "good" not in good.text
            assert c.get("/api/cloud", headers={"Authorization": ""}).status_code == 401
        saved = (tmp_path / "tuya-cloud.json")
        assert saved.stat().st_mode & 0o077 == 0  # owner only
    finally:
        get_settings.cache_clear()
