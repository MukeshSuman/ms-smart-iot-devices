"""Restarts the engine if it hangs.

Docker restarts a process that exits, but not one that is stuck. The background loops report
here, and a separate thread ends the process when one of them goes silent. Timers inside the
switches keep running meanwhile.
"""

import logging
import os
import threading
import time

log = logging.getLogger(__name__)
SILENT_S = 300  # far above the slowest honest pass, when a device is offline
CHECK_EVERY_S = 15

_last: dict[str, float] = {}


def beat(name: str) -> None:
    _last[name] = time.monotonic()


def silent() -> list[str]:
    now = time.monotonic()
    return [name for name, at in list(_last.items()) if now - at > SILENT_S]


def start() -> threading.Event:
    """Begin checking. Set the returned event to stop."""
    _last.clear()
    stop = threading.Event()

    def check() -> None:
        while not stop.wait(CHECK_EVERY_S):
            if stuck := silent():
                log.critical("Stuck: %s. Exiting so that Docker restarts the engine.", stuck)
                os._exit(1)

    threading.Thread(target=check, name="heartbeat", daemon=True).start()
    return stop
