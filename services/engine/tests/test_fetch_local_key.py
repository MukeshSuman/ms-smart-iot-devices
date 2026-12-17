import importlib.util
from pathlib import Path

import pytest

PATH = Path(__file__).parents[1] / "scripts" / "fetch_local_key.py"
spec = importlib.util.spec_from_file_location("fetch_local_key", PATH)
script = importlib.util.module_from_spec(spec)
spec.loader.exec_module(script)


def fake_cloud(reply, error=None):
    class Cloud:
        def __init__(self, **kwargs):
            self.error = error

        def cloudrequest(self, url):
            return reply

    return Cloud


def test_saves_key_without_printing_it(tmp_path, monkeypatch, capsys):
    env = tmp_path / ".env"
    env.write_text("API_TOKEN=keep\nTUYA_LOCAL_KEY_AZIOT1=\nTZ=Asia/Kolkata\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(script, "DEVICE_ID", "test-device")
    monkeypatch.setattr("builtins.input", lambda _: "id")
    monkeypatch.setattr(script, "getpass", lambda _: "cloud-secret")
    monkeypatch.setattr(
        script.tinytuya, "Cloud", fake_cloud({"result": {"local_key": r"a$b\1#c"}})
    )
    assert script.main() == 0
    expected = "API_TOKEN=keep\nTUYA_LOCAL_KEY_AZIOT1='a$b\\1#c'\nTZ=Asia/Kolkata\n"
    assert env.read_text() == expected
    output = capsys.readouterr().out
    assert "a$b" not in output and "cloud-secret" not in output


@pytest.mark.parametrize(
    "cloud",
    [
        fake_cloud({}, error={"Payload": "sign invalid"}),
        fake_cloud({"success": False, "msg": "permission deny"}),
        fake_cloud(None),
    ],
)
def test_cloud_failures_are_reported(monkeypatch, cloud):
    monkeypatch.setattr(script.tinytuya, "Cloud", cloud)
    with pytest.raises(RuntimeError):
        script.fetch_key("id", "secret")
