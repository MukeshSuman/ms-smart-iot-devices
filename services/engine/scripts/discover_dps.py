"""Print every data point (DP) of a real device. Read-only: it switches nothing.

Needs TUYA_DEVICE_ID in .env and a device that was added in the dashboard. Stop the engine
first, because a device accepts few connections:
    docker compose stop engine
    docker compose run --rm engine python scripts/discover_dps.py
    docker compose start engine
"""

import os
import sqlite3
import sys
from pathlib import Path

import tinytuya

from app.db.models import Device
from app.keys import KeyStore


def main() -> int:
    data = Path(os.environ.get("DATA_DIR", "data"))
    tuya_id = os.environ.get("TUYA_DEVICE_ID", "")
    key = KeyStore(data / "device-keys.json").get(
        Device(site_id=0, name="", tuya_device_id=tuya_id)
    )
    with sqlite3.connect(data / "iot.db") as db:
        row = db.execute(
            "SELECT ip, protocol_version FROM devices WHERE tuya_device_id = ?", (tuya_id,)
        ).fetchone()
    if not (tuya_id and key and row):
        print("Set TUYA_DEVICE_ID in .env and add the device in the dashboard first.")
        return 1
    device = tinytuya.Device(tuya_id, row[0], key, version=float(row[1]))
    device.set_socketTimeout(4)
    reply = device.status() or {}
    device.close()
    if not reply.get("dps"):
        print(f"No answer: {reply.get('Error', 'no data')}")
        return 1
    print(f"Protocol version: {row[1]}")
    for dp, value in sorted(reply["dps"].items(), key=lambda item: int(item[0])):
        print(f"  DP {dp:>4} = {value!r}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
