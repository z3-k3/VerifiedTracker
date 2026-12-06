"""Background recheck and discovery loop."""

from __future__ import annotations

import json
import random
import threading
import time
import urllib.request
from typing import Any

from config import (
    BOOTSTRAP_URL,
    DISCOVER_PAUSE_SEC,
    FLUSH_INTERVAL_SEC,
    RECHECK_PAUSE_SEC,
    SEED_GROUPS,
    USER_AGENT,
    USER_BATCH,
)
from roblox import RobloxClient
from store import Store


def _fetch_json(url: str, timeout: float = 60.0) -> Any:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _names(user: dict[str, Any]) -> tuple[str, str]:
    username = str(user.get("name") or "")
    display = str(user.get("displayName") or username)
    return username, display


class Worker:
    def __init__(self, store: Store) -> None:
        self.store = store
        self.rbx = RobloxClient()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._recheck_cursor = 0
        self._friend_cursor = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._run,
            name="vt-worker",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _run(self) -> None:
        try:
            self._bootstrap_if_empty()
        except Exception as exc:
            print(f"bootstrap error: {exc}", flush=True)

        while not self._stop.is_set():
            try:
                self._recheck_slice()
                self.store.maybe_flush(FLUSH_INTERVAL_SEC)
                if self._stop.wait(RECHECK_PAUSE_SEC):
                    break
                self._discover_pass()
                self.store.maybe_flush(FLUSH_INTERVAL_SEC)
                if self._stop.wait(DISCOVER_PAUSE_SEC):
                    break
            except Exception as exc:
                print(f"worker error: {exc}", flush=True)
                if self._stop.wait(5.0):
                    break

        self.store.flush(force=True)

    def _bootstrap_if_empty(self) -> None:
        if self.store.count() > 0:
            return
        if not BOOTSTRAP_URL:
            print("registry empty; no bootstrap url set", flush=True)
            return

        print(f"bootstrapping from {BOOTSTRAP_URL}", flush=True)
        data = _fetch_json(BOOTSTRAP_URL)
        if not isinstance(data, dict) or not isinstance(data.get("users"), list):
            print("bootstrap payload missing users", flush=True)
            return

        changes = data.get("changes")
        added = self.store.bulk_seed(
            data["users"],
            changes if isinstance(changes, list) else None,
        )
        self.store.flush(force=True)
        print(f"bootstrapped {added} users (total {self.store.count()})", flush=True)

    def _accept_verified(self, user: dict[str, Any], *, announce: bool) -> None:
        if not user.get("hasVerifiedBadge") or user.get("isBanned"):
            return
        user_id = user.get("id")
        if user_id is None:
            return
        username, display = _names(user)
        self.store.upsert_verified(
            int(user_id),
            username,
            display,
            announce=announce,
        )

    def _recheck_slice(self) -> None:
        ids = self.store.ids()
        if not ids:
            return

        ids.sort()
        start = self._recheck_cursor % len(ids)
        chunk = ids[start : start + USER_BATCH]
        if len(chunk) < USER_BATCH:
            chunk = chunk + ids[: USER_BATCH - len(chunk)]
        self._recheck_cursor = (start + USER_BATCH) % max(len(ids), 1)

        remote = {
            int(user["id"]): user
            for user in self.rbx.users_by_ids(chunk)
            if user.get("id") is not None
        }

        for user_id in chunk:
            info = remote.get(user_id)
            if info is None or info.get("isBanned"):
                self.store.remove(user_id, "banned")
                continue
            if not info.get("hasVerifiedBadge"):
                self.store.remove(user_id, "unverified")
                continue
            username, display = _names(info)
            self.store.upsert_verified(user_id, username, display, announce=False)

    def _discover_pass(self) -> None:
        if random.random() < 0.55:
            self._discover_friends()
        else:
            self._discover_groups()

    def _window(self, ids: list[int], cursor: int, size: int) -> tuple[list[int], int]:
        start = cursor % len(ids)
        sample = ids[start : start + size]
        if len(sample) < size:
            sample = sample + ids[: size - len(sample)]
        next_cursor = (start + size) % max(len(ids), 1)
        return sample, next_cursor

    def _discover_friends(self) -> None:
        ids = self.store.ids()
        if not ids:
            return

        sample, self._friend_cursor = self._window(ids, self._friend_cursor, 3)
        candidates: list[int] = []

        for user_id in sample:
            try:
                friends = self.rbx.friends(user_id)
            except Exception:
                continue

            for friend in friends:
                friend_id = friend.get("id")
                if friend_id is None:
                    continue
                friend_id = int(friend_id)
                if self.store.contains(friend_id):
                    continue
                if friend.get("hasVerifiedBadge"):
                    username, display = _names(friend)
                    self.store.upsert_verified(
                        friend_id,
                        username,
                        display,
                        announce=True,
                    )
                else:
                    candidates.append(friend_id)
            time.sleep(0.35)

        candidates = list(dict.fromkeys(candidates))[:USER_BATCH]
        if not candidates:
            return
        for user in self.rbx.users_by_ids(candidates):
            self._accept_verified(user, announce=True)

    def _discover_groups(self) -> None:
        if not SEED_GROUPS:
            return

        group_id = random.choice(SEED_GROUPS)
        try:
            members = self.rbx.group_members(group_id, pages=3)
        except Exception as exc:
            print(f"group {group_id} error: {exc}", flush=True)
            return

        unknown_ids: list[int] = []
        for member in members:
            member_id = member.get("id")
            if member_id is None:
                continue
            member_id = int(member_id)
            if self.store.contains(member_id):
                continue
            if member.get("hasVerifiedBadge"):
                username, display = _names(member)
                self.store.upsert_verified(
                    member_id,
                    username,
                    display,
                    announce=True,
                )
            else:
                unknown_ids.append(member_id)

        unknown_ids = unknown_ids[:USER_BATCH]
        if not unknown_ids:
            return
        for user in self.rbx.users_by_ids(unknown_ids):
            self._accept_verified(user, announce=True)
