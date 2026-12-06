"""Minimal Roblox HTTP client (stdlib only)."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from config import USER_AGENT


def _dict_list(payload: Any, key: str = "data") -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        data = payload.get(key) or []
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
    return []


class RobloxClient:
    def __init__(self, timeout: float = 20.0) -> None:
        self.timeout = timeout

    def _request(
        self,
        method: str,
        url: str,
        *,
        body: dict[str, Any] | None = None,
        retries: int = 4,
    ) -> Any:
        data = None
        headers = {
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
        }
        if body is not None:
            data = json.dumps(body).encode("utf-8")
            headers["Content-Type"] = "application/json"

        last_err: Exception | None = None
        for attempt in range(retries):
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=self.timeout) as resp:
                    raw = resp.read().decode("utf-8")
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as exc:
                last_err = exc
                if exc.code == 429:
                    retry_after = float(exc.headers.get("Retry-After") or (2**attempt))
                    time.sleep(min(max(retry_after, 1.0), 60.0))
                    continue
                if exc.code >= 500:
                    time.sleep(1.5 * (attempt + 1))
                    continue
                try:
                    payload = json.loads(exc.read().decode("utf-8"))
                except Exception:
                    payload = None
                if exc.code in (400, 404):
                    return payload
                raise
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_err = exc
                time.sleep(1.2 * (attempt + 1))

        if last_err:
            raise last_err
        return None

    def users_by_ids(self, user_ids: list[int]) -> list[dict[str, Any]]:
        if not user_ids:
            return []
        payload = self._request(
            "POST",
            "https://users.roblox.com/v1/users",
            body={"userIds": user_ids, "excludeBannedUsers": False},
        )
        return _dict_list(payload)

    def friends(self, user_id: int) -> list[dict[str, Any]]:
        payload = self._request(
            "GET",
            f"https://friends.roblox.com/v1/users/{user_id}/friends",
        )
        return _dict_list(payload)

    def group_members(self, group_id: int, pages: int = 5) -> list[dict[str, Any]]:
        members: list[dict[str, Any]] = []
        cursor = ""
        for _ in range(pages):
            params: dict[str, str] = {"limit": "100", "sortOrder": "Asc"}
            if cursor:
                params["cursor"] = cursor
            payload = self._request(
                "GET",
                f"https://groups.roblox.com/v1/groups/{group_id}/users?"
                + urllib.parse.urlencode(params),
            )
            if not isinstance(payload, dict):
                break
            for row in payload.get("data") or []:
                if not isinstance(row, dict):
                    continue
                user = row.get("user")
                if isinstance(user, dict):
                    members.append(user)
            cursor = payload.get("nextPageCursor") or ""
            if not cursor:
                break
            time.sleep(0.4)
        return members

    def thumbnails(
        self,
        user_ids: list[int],
        size: str = "150x150",
    ) -> list[dict[str, Any]]:
        if not user_ids:
            return []
        query = urllib.parse.urlencode(
            {
                "userIds": ",".join(str(i) for i in user_ids),
                "size": size,
                "format": "Png",
                "isCircular": "false",
            }
        )
        payload = self._request(
            "GET",
            f"https://thumbnails.roblox.com/v1/users/avatar-headshot?{query}",
        )
        return _dict_list(payload)
