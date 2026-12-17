"""Local keys of devices added from the dashboard.

Kept in data/ (git-ignored) with owner-only permission: never in the database, which gets
backed up and inspected, and never in logs or API replies.
"""

import json
import os
from pathlib import Path

from app.db.models import Device


class KeyStore:
    def __init__(self, path: Path) -> None:
        self._path = path

    def get(self, device: Device) -> str:
        from_env = os.environ.get(device.local_key_env_name or "", "")
        return self._load().get(device.tuya_device_id or "", "") or from_env

    def save(self, tuya_id: str, key: str) -> None:
        keys = {**self._load(), tuya_id: key}
        tmp = self._path.with_suffix(".tmp")
        tmp.touch(mode=0o600)
        tmp.write_text(json.dumps(keys))
        tmp.replace(self._path)

    def _load(self) -> dict[str, str]:
        return json.loads(self._path.read_text()) if self._path.exists() else {}
