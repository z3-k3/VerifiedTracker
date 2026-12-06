"""Thread-safe JSON registry for verified accounts and change history."""

from __future__ import annotations

import json
import threading
import time
from copy import deepcopy
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any

from config import CHANGES_KEEP, DATA_DIR


def _today() -> str:
    return date.today().isoformat()


def _now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"


def _user_record(raw: dict[str, Any]) -> dict[str, Any] | None:
    try:
        user_id = int(raw["id"])
    except (KeyError, TypeError, ValueError):
        return None
    username = str(raw.get("username") or "")
    return {
        "id": user_id,
        "username": username,
        "displayName": str(raw.get("displayName") or username),
        "added": str(raw.get("added") or _today()),
    }


def _change_record(raw: dict[str, Any]) -> dict[str, Any] | None:
    try:
        user_id = int(raw["id"])
    except (KeyError, TypeError, ValueError):
        return None
    return {
        "id": user_id,
        "username": str(raw.get("username") or ""),
        "type": str(raw.get("type") or "added"),
        "date": str(raw.get("date") or _today()),
    }


class Store:
    def __init__(self, data_dir: Path | None = None) -> None:
        self.data_dir = Path(data_dir or DATA_DIR)
        self.path = self.data_dir / "registry.json"
        self._lock = threading.RLock()
        self._users: dict[int, dict[str, Any]] = {}
        self._changes: list[dict[str, Any]] = []
        self._updated = _now_iso()
        self._dirty = False
        self._last_flush = 0.0
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self._load()

    def _load(self) -> None:
        if not self.path.exists():
            return
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError, TypeError):
            return

        users: dict[int, dict[str, Any]] = {}
        for item in raw.get("users") or []:
            if not isinstance(item, dict):
                continue
            record = _user_record(item)
            if record:
                users[record["id"]] = record

        changes: list[dict[str, Any]] = []
        for item in raw.get("changes") or []:
            if not isinstance(item, dict):
                continue
            record = _change_record(item)
            if record:
                changes.append(record)

        self._users = users
        self._changes = changes[:CHANGES_KEEP]
        self._updated = str(raw.get("updated") or _now_iso())

    def flush(self, force: bool = False) -> None:
        with self._lock:
            if not self._dirty and not force:
                return
            payload = {
                "updated": self._updated,
                "users": sorted(
                    self._users.values(),
                    key=lambda u: (u.get("added") or "", u.get("username") or ""),
                    reverse=True,
                ),
                "changes": list(self._changes),
            }
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n",
                encoding="utf-8",
            )
            tmp.replace(self.path)
            self._dirty = False
            self._last_flush = time.time()

    def maybe_flush(self, every: float = 2.0) -> None:
        if time.time() - self._last_flush >= every:
            self.flush()

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "updated": self._updated,
                "users": list(self._users.values()),
                "changes": list(self._changes),
            }

    def meta(self) -> dict[str, Any]:
        with self._lock:
            return {"updated": self._updated, "count": len(self._users)}

    def count(self) -> int:
        with self._lock:
            return len(self._users)

    def ids(self) -> list[int]:
        with self._lock:
            return list(self._users.keys())

    def get(self, user_id: int) -> dict[str, Any] | None:
        with self._lock:
            user = self._users.get(user_id)
            return deepcopy(user) if user else None

    def contains(self, user_id: int) -> bool:
        with self._lock:
            return user_id in self._users

    def _touch(self) -> None:
        self._updated = _now_iso()
        self._dirty = True

    def _push_change(self, user_id: int, username: str, kind: str) -> None:
        self._changes.insert(
            0,
            {
                "id": int(user_id),
                "username": username,
                "type": kind,
                "date": _today(),
            },
        )
        del self._changes[CHANGES_KEEP:]

    def upsert_verified(
        self,
        user_id: int,
        username: str,
        display_name: str,
        *,
        announce: bool = True,
    ) -> bool:
        """Insert or refresh a verified user. Returns True when newly added."""
        with self._lock:
            existing = self._users.get(user_id)
            if existing:
                changed = False
                if username and existing["username"] != username:
                    existing["username"] = username
                    changed = True
                if display_name and existing["displayName"] != display_name:
                    existing["displayName"] = display_name
                    changed = True
                if changed:
                    self._touch()
                return False

            self._users[user_id] = {
                "id": int(user_id),
                "username": username,
                "displayName": display_name or username,
                "added": _today(),
            }
            if announce:
                self._push_change(user_id, username, "added")
            self._touch()
            return True

    def remove(self, user_id: int, kind: str = "unverified") -> bool:
        with self._lock:
            existing = self._users.pop(user_id, None)
            if not existing:
                return False
            self._push_change(
                user_id,
                existing.get("username") or str(user_id),
                kind,
            )
            self._touch()
            return True

    def bulk_seed(
        self,
        users: list[dict[str, Any]],
        changes: list[dict[str, Any]] | None = None,
    ) -> int:
        """Import users without writing one change event per account."""
        added = 0
        with self._lock:
            for item in users:
                if not isinstance(item, dict):
                    continue
                record = _user_record(item)
                if not record or record["id"] in self._users:
                    continue
                self._users[record["id"]] = record
                added += 1

            if changes is not None:
                cleaned: list[dict[str, Any]] = []
                for item in changes:
                    if not isinstance(item, dict):
                        continue
                    record = _change_record(item)
                    if record:
                        cleaned.append(record)
                self._changes = cleaned[:CHANGES_KEEP]

            if added:
                self._touch()
        return added
