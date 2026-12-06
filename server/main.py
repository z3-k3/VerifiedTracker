#!/usr/bin/env python3
"""HTTP API for Verified Tracker."""

from __future__ import annotations

import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

from config import DATA_DIR, HOST, PORT  # noqa: E402
from roblox import RobloxClient  # noqa: E402
from store import Store  # noqa: E402
from worker import Worker  # noqa: E402

STORE = Store(DATA_DIR)
WORKER = Worker(STORE)
RBX = RobloxClient()


def _parse_ids(raw: str, limit: int = 100) -> list[int]:
    ids: list[int] = []
    for part in raw.split(","):
        part = part.strip()
        if part.isdigit():
            ids.append(int(part))
        if len(ids) >= limit:
            break
    return ids


class Handler(BaseHTTPRequestHandler):
    server_version = "verified-tracker/1"

    def log_message(self, fmt: str, *args) -> None:
        return

    def _cors(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Cache-Control", "no-store")

    def _json(self, code: int, payload: object) -> None:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self._cors()
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self._cors()
        self.end_headers()

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        query = parse_qs(parsed.query)

        if path in ("/health", "/api/health"):
            self._json(200, {"ok": True, "count": STORE.count()})
            return
        if path in ("/api/meta", "/meta"):
            self._json(200, STORE.meta())
            return
        if path in ("/api/data", "/data"):
            self._json(200, STORE.snapshot())
            return
        if path in ("/api/thumbs", "/thumbs"):
            ids = _parse_ids((query.get("ids") or [""])[0])
            try:
                data = RBX.thumbnails(ids)
            except Exception:
                data = []
            self._json(200, {"data": data})
            return

        self._json(404, {"error": "not found"})


def main() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    WORKER.start()
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    print(
        f"verified tracker on http://{HOST}:{PORT} data={DATA_DIR} users={STORE.count()}",
        flush=True,
    )
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        WORKER.stop()
        STORE.flush(force=True)
        httpd.server_close()


if __name__ == "__main__":
    main()
