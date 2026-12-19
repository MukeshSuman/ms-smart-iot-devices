"""The engine's version and build time, shown by /api/health and the dashboard.

The version is read from pyproject.toml, which ships inside the image, so there is one place
to change it (see scripts/set-version.sh).
BUILD_TIME is written by the Dockerfile; a dev run has none.
"""

import tomllib
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent


def _version() -> str:
    try:
        with (_ROOT / "pyproject.toml").open("rb") as f:
            return str(tomllib.load(f)["project"]["version"])
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return "dev"


def _built_at() -> str | None:
    try:
        return (_ROOT / "BUILD_TIME").read_text().strip() or None
    except OSError:
        return None


VERSION = _version()
BUILT_AT = _built_at()
