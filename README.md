# Verified Tracker

Live registry of Roblox accounts with the verified badge.  
Site: [verifieds.zeke.locker](https://verifieds.zeke.locker)

Static frontend + a small Python API/worker (stdlib only). Not set up as a polished self-host package.

```bash
# API
mkdir -p data
VT_DATA="$PWD/data" VT_PORT=8792 python3 server/main.py

# frontend (set API in public/app.js to http://127.0.0.1:8792 if needed)
python3 -m http.server 5500 --directory public
```

`public/` is the site. `server/` is the API + recheck worker. MIT. Not affiliated with Roblox.
