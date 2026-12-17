"""Fetch the switch's Local Key from the Tuya cloud and save it in .env.

No longer needed: Add device in the dashboard fetches and stores the key itself.

Run by the owner in a terminal. Neither the Access Secret nor the Local Key is printed,
and the Access Secret is not stored. Run:
    docker compose run --rm -v "$PWD/.env:/app/.env" engine python scripts/fetch_local_key.py
"""

import os
import re
import sys
from getpass import getpass
from pathlib import Path

import tinytuya

DEVICE_ID = os.environ.get("TUYA_DEVICE_ID", "")
REGION = "in"
ENV_FILE = Path(".env")
ENV_NAME = "TUYA_LOCAL_KEY_AZIOT1"


def fetch_key(access_id: str, secret: str) -> str:
    cloud = tinytuya.Cloud(
        apiRegion=REGION, apiKey=access_id, apiSecret=secret, apiDeviceID=DEVICE_ID
    )
    if cloud.error:
        raise RuntimeError(f"Tuya login failed: {cloud.error.get('Payload', cloud.error)}")
    reply = cloud.cloudrequest(f"/v1.0/devices/{DEVICE_ID}") or {}
    key = (reply.get("result") or {}).get("local_key")
    if not key:
        raise RuntimeError(f"Tuya sent no key: {reply.get('msg', 'no reason given')}")
    return key


def save_key(key: str) -> None:
    # Written in place: .env is a single mounted file, so it cannot be swapped for a new one.
    # Single quotes stop Docker Compose from expanding characters such as $ in the key.
    text = ENV_FILE.read_text()
    line = f"{ENV_NAME}='{key}'"
    new, count = re.subn(rf"^{ENV_NAME}=.*$", lambda _: line, text, flags=re.MULTILINE)
    ENV_FILE.write_text(new if count else f"{text.rstrip()}\n{line}\n")


def main() -> int:
    if not DEVICE_ID:
        print("Set TUYA_DEVICE_ID in .env first.")
        return 1
    if not ENV_FILE.is_file():
        print(".env not found. Run the command at the top of this script.")
        return 1
    access_id = input("Access ID paste karo, phir Enter: ").strip()
    secret = getpass("Access Secret paste karo, phir Enter (kuch dikhega nahi): ").strip()
    try:
        key = fetch_key(access_id, secret)
    except RuntimeError as exc:
        print(f"\nFAILED: {exc}")
        return 1
    if "'" in key:
        print("\nFAILED: the key contains a single quote. Put it in .env by hand.")
        return 1
    save_key(key)
    print("\nDONE: Local Key .env mein save ho gayi.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
