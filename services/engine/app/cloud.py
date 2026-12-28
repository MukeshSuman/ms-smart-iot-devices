"""Tuya cloud login (Access ID and Secret) and a count of cloud API calls.

The login lets the engine reach a switch that is not on the home Wi-Fi, through the same Tuya cloud
the Smart Life app uses. It is kept like the device keys: in data/ (git-ignored), owner-only, never
in the database, logs or API replies. TUYA_ACCESS_ID / TUYA_ACCESS_SECRET in the environment are
used when nothing was saved from the dashboard.

The free Tuya plan allows about 26,000 API calls a month, so every call is counted per month.
"""

import json
import os
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

MONTHLY_FREE_CALLS = 26_000


@dataclass(frozen=True)
class CloudLogin:
    access_id: str
    secret: str = field(repr=False)
    region: str = "in"


class CloudStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._usage_path = path.with_name(path.stem + "-usage.json")
        self._lock = Lock()  # calls are counted from worker threads

    def get(self) -> CloudLogin | None:
        saved = json.loads(self._path.read_text()) if self._path.exists() else {}
        access_id = saved.get("access_id") or os.environ.get("TUYA_ACCESS_ID", "")
        secret = saved.get("secret") or os.environ.get("TUYA_ACCESS_SECRET", "")
        if not (access_id and secret):
            return None
        return CloudLogin(access_id, secret, saved.get("region", "in"))

    def save(self, login: CloudLogin) -> None:
        data = {"access_id": login.access_id, "secret": login.secret, "region": login.region}
        tmp = self._path.with_suffix(".tmp")
        tmp.touch(mode=0o600)
        tmp.write_text(json.dumps(data))
        tmp.replace(self._path)

    def count_call(self) -> None:
        month = datetime.now(UTC).strftime("%Y-%m")
        with self._lock:
            usage = self._usage()
            usage[month] = usage.get(month, 0) + 1
            self._usage_path.write_text(json.dumps({month: usage[month]}))  # this month only

    def calls_this_month(self) -> int:
        return self._usage().get(datetime.now(UTC).strftime("%Y-%m"), 0)

    def _usage(self) -> dict[str, int]:
        try:
            return json.loads(self._usage_path.read_text())
        except (OSError, ValueError):
            return {}
