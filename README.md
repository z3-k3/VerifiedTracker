# Verified Tracker

Tracks Roblox accounts that currently hold the verified badge.

Live site: https://verifieds.zeke.locker

## What it is

A small static frontend plus a Python service that:

- stores a searchable registry of verified accounts
- rechecks them against Roblox’s users API
- finds new accounts via group members and friends of known verified users
- proxies avatar headshots for the page

No third-party Python packages — stdlib only.

## Repo layout

```text
public/    frontend
server/    API and background worker
nginx/     example nginx site
systemd/   example systemd unit
install.sh production install helper
```

## API

| Method | Path | Response |
|--------|------|----------|
| GET | `/api/health` | `{ "ok", "count" }` |
| GET | `/api/meta` | `{ "updated", "count" }` |
| GET | `/api/data` | registry snapshot |
| GET | `/api/thumbs?ids=` | headshots (up to 100 ids) |

## Run locally

```bash
mkdir -p data
VT_DATA="$PWD/data" VT_PORT=8792 python3 server/main.py
```

```bash
python3 -m http.server 5500 --directory public
```

For local UI → API calls, set `API` in `public/app.js` to `http://127.0.0.1:8792`.

## Self-host

1. Point DNS for your domain at the host.
2. Set `VT_DOMAIN` (and optionally `CERTBOT_EMAIL`) if they differ from the defaults in `install.sh`.
3. Run `bash install.sh`.

Environment knobs used by the service:

| Variable | Default | Purpose |
|----------|---------|---------|
| `VT_DATA` | `/var/lib/verified-tracker` | registry directory |
| `VT_HOST` | `127.0.0.1` | bind address |
| `VT_PORT` | `8792` | bind port |
| `VT_BOOTSTRAP_URL` | (optional seed URL) | initial import when empty |
| `VT_SEED_GROUPS` | built-in list | group IDs for discovery |

## License

MIT. Not affiliated with Roblox.
