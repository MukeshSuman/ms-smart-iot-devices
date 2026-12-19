import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings, get_settings
from app.main import app
from app.version import VERSION


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DRIVER", "sim")
    monkeypatch.setenv("API_TOKEN", "secret")
    get_settings.cache_clear()
    with TestClient(app, headers={"Authorization": "Bearer secret"}) as c:
        yield c
    get_settings.cache_clear()


def test_switch_and_read_back(client):
    assert client.post("/api/channels/1/on", json={"minutes": 30}).status_code == 204
    state = client.get("/api/devices/1/state").json()
    heater = state["channels"][0]
    assert state["online"] and heater["on"]
    assert 1790 <= heater["seconds_left"] <= 1800
    newest = client.get("/api/events").json()[0]
    assert (newest["channel_name"], newest["action"], newest["source"]) == (
        "Switch 1", "on", "ui",
    )


def test_errors(client):
    assert client.post("/api/channels/1/on").status_code == 409
    assert client.post("/api/channels/1/on", json={"minutes": 0}).status_code == 422
    assert client.post("/api/channels/99/on").status_code == 404
    assert client.get("/api/devices/99/state").status_code == 404
    assert client.patch("/api/channels/1", json={"max_on_minutes": 500}).status_code == 409


def test_token_is_required(client):
    for headers in ({"Authorization": ""}, {"Authorization": "Bearer wrong"}):
        assert client.get("/api/devices", headers=headers).status_code == 401
        assert client.post("/api/channels/4/on", headers=headers).status_code == 401
    assert client.get("/api/health", headers={"Authorization": ""}).status_code == 200


def test_real_device_refuses_placeholder_token():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, driver="tuya", api_token="change-me")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="live", api_token="change-me")
    with pytest.raises(ValidationError):
        Settings(_env_file=None, app_env="production", api_token="secret")


def test_environment_follows_driver_when_unset():
    assert Settings(_env_file=None, driver="tuya", api_token="secret").environment == "live"
    assert Settings(_env_file=None).environment == "local"
    assert Settings(_env_file=None, app_env="local", driver="tuya").environment == "local"


def test_local_starts_with_simulator_and_can_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENV", "local")
    monkeypatch.setenv("DRIVER", "tuya")  # ignored for the start: local always begins simulated
    monkeypatch.setenv("API_TOKEN", "secret")
    get_settings.cache_clear()
    try:
        with TestClient(app, headers={"Authorization": "Bearer secret"}) as c:
            health = c.get("/api/health").json()
            assert health["simulator"] and health["can_switch"] and health["environment"] == "local"
            assert health["version"] == VERSION and health["version"] != "dev"
            assert c.post("/api/channels/4/on", json={}).status_code == 204
            real = c.post("/api/mode", json={"simulator": False}).json()
            assert not real["simulator"] and c.get("/api/devices").json() == []
            back = c.post("/api/mode", json={"simulator": True}).json()
            assert back["simulator"]
            assert c.get("/api/devices/1/state").json()["channels"][3]["on"]  # simulator kept
        assert (tmp_path / "iot.db").exists() and (tmp_path / "iot-sim.db").exists()
        with TestClient(app, headers={"Authorization": "Bearer secret"}) as c:
            assert c.get("/api/health").json()["simulator"]  # every start is simulated again
    finally:
        get_settings.cache_clear()


def test_live_cannot_switch(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("APP_ENV", "live")
    monkeypatch.setenv("API_TOKEN", "secret")
    get_settings.cache_clear()
    try:
        with TestClient(app, headers={"Authorization": "Bearer secret"}) as c:
            health = c.get("/api/health").json()
            assert not health["simulator"] and not health["can_switch"]
            assert c.post("/api/mode", json={"simulator": True}).status_code == 409
            anonymous = c.post("/api/mode", json={"simulator": True}, headers={"Authorization": ""})
            assert anonymous.status_code == 401
    finally:
        get_settings.cache_clear()


def test_add_device_flow(client, tmp_path):
    login = {"access_id": "id", "access_secret": "cloud-secret"}
    bad = client.post("/api/discover", json={**login, "access_id": "wrong"})
    assert bad.status_code == 422 and "cloud-secret" not in bad.text
    unknown = {"tuya_id": "nope", "name": "X", "channels": []}
    assert client.post("/api/devices", json=unknown).status_code == 404

    reply = client.post("/api/discover", json=login)
    (found,) = reply.json()
    assert "key" not in found and found["switches"] == 4 and not found["added"]

    new = {
        "tuya_id": found["tuya_id"],
        "name": "Bedroom",
        "channels": [
            {"name": "", "appliance_type": "heater"},
            {"name": "Fan", "appliance_type": "fan"},
            {"name": "", "appliance_type": "router"},
            {"name": "", "appliance_type": "other"},
        ],
    }
    assert client.post("/api/devices", json={**new, "channels": []}).status_code == 422
    device_id = client.post("/api/devices", json=new).json()["id"]
    state = client.get(f"/api/devices/{device_id}/state").json()
    assert [c["name"] for c in state["channels"]] == ["Switch 1", "Fan", "Switch 3", "Switch 4"]
    assert [c["safety_profile"] for c in state["channels"]] == [
        "heater", "normal", "keep_on", "normal",
    ]
    assert (tmp_path / "sim-keys.json").stat().st_mode & 0o077 == 0

    (again,) = client.post("/api/discover", json=login).json()
    assert again["added"]
    assert client.post("/api/devices", json={**new, "name": "Y"}).json()["id"] == device_id
    assert client.get(f"/api/devices/{device_id}/state").json()["name"] == "Bedroom"


def test_rename_and_history(client):
    assert client.patch("/api/devices/1", json={"name": "Hall"}).json()["name"] == "Hall"
    changed = client.patch("/api/channels/4", json={"name": "Geyser", "appliance_type": "geyser"})
    assert changed.json()["safety_profile"] == "heater"
    client.post("/api/channels/4/on", json={"minutes": 5})
    history = client.get("/api/channels/4/history").json()
    assert history["channel"]["name"] == "Geyser" and len(history["days"]) == 7
    assert [s["on"] for s in history["sessions"]] == [True, False]
    assert history["sessions"][0]["source"] == "ui"


def test_extension_board_has_sockets(client):
    client.patch("/api/channels/2", json={"name": "Mobile"})
    assert client.patch("/api/devices/1", json={"mount": "extension"}).status_code == 200
    names = [c["name"] for c in client.get("/api/devices/1/state").json()["channels"]]
    assert names == ["Socket 1", "Mobile", "Socket 3", "Socket 4"]
    assert client.patch("/api/devices/1", json={"mount": "roof"}).status_code == 422


def test_old_database_gets_new_columns(tmp_path):
    import sqlite3

    from app.db.session import open_db

    old = sqlite3.connect(tmp_path / "old.db")
    old.execute("CREATE TABLE sites (id INTEGER PRIMARY KEY, slug VARCHAR, name VARCHAR)")
    old.execute("INSERT INTO sites VALUES (1, 's', 'kept')")
    old.commit()
    open_db(tmp_path / "old.db").dispose()
    assert old.execute("SELECT name, timezone FROM sites").fetchall() == [("kept", None)]


def test_cycle_api(client):
    body = {"channel_id": 4, "steps": [{"on": 60}, {"off": 10}], "repeat": None}
    rule_id = client.post("/api/rules", json=body).json()["id"]
    assert client.post(f"/api/rules/{rule_id}/enable").status_code == 204
    channel = client.get("/api/devices/1/state").json()["channels"][3]
    assert channel["on"] and channel["rule"]["status"] == "running"
    assert client.post(f"/api/rules/{rule_id}/disable").status_code == 204
    assert client.get("/api/channels/4/rule").json()["status"] == "stopped"
    assert client.post("/api/rules", json={**body, "steps": [{"on": 60}]}).status_code == 422
