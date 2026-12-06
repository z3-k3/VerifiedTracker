"""Environment-backed settings for the API and worker."""

from __future__ import annotations

import os
from pathlib import Path


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    return float(raw)


def _env_int_list(name: str, default: str) -> list[int]:
    raw = os.environ.get(name, default)
    out: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            out.append(int(part))
    return out


DATA_DIR = Path(os.environ.get("VT_DATA", "/var/lib/verified-tracker"))
HOST = os.environ.get("VT_HOST", "127.0.0.1")
PORT = int(os.environ.get("VT_PORT", "8792"))

USER_BATCH = 100
RECHECK_PAUSE_SEC = _env_float("VT_RECHECK_PAUSE", 1.2)
DISCOVER_PAUSE_SEC = _env_float("VT_DISCOVER_PAUSE", 2.0)
FLUSH_INTERVAL_SEC = 2.0
CHANGES_KEEP = 300

BOOTSTRAP_URL = os.environ.get(
    "VT_BOOTSTRAP_URL",
    "https://verifieds.pages.dev/api/data",
)

SEED_GROUPS = _env_int_list("VT_SEED_GROUPS", "7,1200769,3412143,4199740")

USER_AGENT = "VerifiedTracker/1.0 (+https://verifieds.zeke.locker)"
