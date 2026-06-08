# NET-CAT (Net-CAT Index)

A self-hosted **network device catalog** — an inventory of every device
across your colocations, with a Tailscale + standard dual-IP scheme,
Wake-on-LAN, and live ping status.

Each device tracks: label, MAC, reference link/note (`labelRef`),
colocation, type, Tailscale IP (`tsIp`), standard IP (`stdIp`), and a
`last_seen` heartbeat.

## Architecture

NET-CAT began life as a single self-contained `index.html` (pure
localStorage) and was refactored into the **HUSTON** full-stack app:

```
frontend/   PWA served by nginx
  landing.html   the catalog UI (offline-first, syncs to the API)
  sw.js          service worker (cache-first static; /api bypassed)
  manifest.json  PWA manifest
  nginxdockerconf  reverse-proxy template (frontend -> netcat-backend:5000)
backend/    Flask + MariaDB
  api.py         /api/devices, /api/sync, /api/wol, /api/ping (port 1409)
  Dockerfile     python:3.11-slim
  requirements.txt
sql-table.sql        MariaDB schema (netcat.devices)
docker-compose.yml   mariadb + api + nginx (web on :8080)
nginx.conf           serves the SPA, proxies /api/ -> api:1409
unraid-netcat-backend.xml   Unraid Community Apps template
```

The frontend keeps working offline against `localStorage` and queues
edits (`unsynced_changes`); a watchdog flushes them to `POST /api/sync`
when the backend is reachable. A header indicator shows *DB Connected /
Offline Mode / Unsynced Edits*. Per-device status dots poll
`POST /api/ping` every 60s, and the Wake button posts to `POST /api/wol`
(Tailscale IP first, then broadcast).

## Run it

```sh
docker compose up -d        # mariadb + api + nginx
# open http://<host>:8080
```

Two deployment targets ship intentionally: the Compose stack (`api`
service on :1409, network `netcat_net`) and the Unraid template
(`netcat-backend` on :5000, network `docnet`).

## Reconstructed history

This project predates the author's use of git: each iteration of the
single-page app was saved as a separate file (`v1.html` … `v14.html`),
then refactored into the HUSTON full-stack layout. The `main` branch
replays that evolution — 14 single-file versions on a root `index.html`,
which the HUSTON refactor moves into `frontend/landing.html` and wraps
with the backend and deployment configs.

**Dates are approximate.** The `v*.html` files share one mass-copy
`mtime`, so the first 14 commits carry that single timestamp; the HUSTON
commits use their real Feb-2026 file times. Trust the commit *order*, not
the timestamps.

## Notes

- `manifest.json` references icon assets (192/512 maskable, apple-touch)
  that were not present in the source; they are omitted (the PWA installs
  without custom icons until they're added).
- The `devices` table and API field names use the dual-IP model
  (`tsIp`/`stdIp`) introduced at v9.

## License

GPLv3. See [LICENSE](LICENSE).
