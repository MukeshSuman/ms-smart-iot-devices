# ms-smart-iot-devices — Project brief for Claude Code

> Private details (owner, places, device ids) live in `CLAUDE.local.md`, which is git-ignored.
> This repo is public: never put names, places, device ids, MAC addresses or IPs in tracked files.
> Code, comments, commit messages, and docs inside the repo: English.

---

## 0. Working rules (read first, always follow)

1. **Never delete any file or folder**, not even by mistake, not even "unused" ones.
   If something looks unused, write a list in `docs/CAN_DELETE.md` and tell the owner, who deletes manually.
2. Adding and editing files is fine. Before any **big** change (large restructure, format change, rewriting a whole module),
   first make a backup copy (e.g. `backups/<date>-<what>/`) and add an entry to `docs/CHANGELOG.md` (date, what, why).
3. **Never commit secrets**: Tuya Local Key, Tuya Access ID/Secret, API tokens. They go in `.env` only (git-ignored).
   Provide `.env.example` with placeholders.
4. Safety logic lives in the **engine**, never only in the UI or in an AI/MCP client (see §5).
5. Work milestone by milestone (§11). After each milestone: run it, show the owner how to test, then continue.
6. Everything must be runnable **without the real device** using the simulator driver (§4.3).

---

## 1. What this project is

A personal, self-hosted home-automation system. The owner's own software controls the smart devices **locally**
(on home Wi-Fi, without the vendor cloud), with schedules, cycle timers and safety rules that the vendor app cannot do.

It will grow into many modules over time (more switches, ESP32 devices, sensors, cameras, solar, voice/MCP control)
across **two sites**:
- `home-1`: the first home
- `home-2`: a second home, later

The first version is for personal use only. Keep the design clean enough to support more sites/users later, but don't build multi-tenant features now.

---

## 2. First device (target of v1)

| Field | Value |
|---|---|
| Product | AZIOT 4 Node Plus Smart Switch (white-label Tuya / Smart Life Wi-Fi module) |
| Size | 91 × 50 × 22 mm, fitted inside an old switchboard |
| Tuya Device ID (Virtual ID) | in `CLAUDE.local.md` |
| MAC | in `CLAUDE.local.md` |
| Wi-Fi signal | about -57 dBm (good) |
| LAN IP | **TBD**: find in router by MAC, then set a DHCP reservation so it never changes |
| Local Key | **TBD**: obtained once via Tuya IoT Platform (see §9). Store in `.env` only. |
| Tuya protocol version | **TBD**: detect with `tinytuya` (likely 3.3, 3.4 or 3.5) |
| Wiring | Phase → L, Neutral → N, outputs Load 1–4. Old manual wall switches are wired as inputs (common live → switch → module S1–S4). **Load 1 is the heavy-load channel.** |

### Channels (default mapping; must be editable from the UI, not hard-coded)

| Channel | Default use | Notes |
|---|---|---|
| L1 (heavy) | Room heater | Currently a ~400 W heater; may be up to ~800 W. **Safety-critical.** |
| L2 | NAS charger | The NAS is an old laptop whose battery charges 24 h a day; cut charging periodically to protect the battery. |
| L3 | Router UPS input | Turn UPS input off 15–20 min periodically so the UPS battery cycles. The router keeps running on the UPS battery. |
| L4 | Mobile charging, misc | General use. |

The owner will confirm the real mapping. Store it in the DB as channel name + type + safety profile.

### Tuya data points (DPs): verify, don't assume

Typical for 4-gang Tuya switches, but **must be confirmed** by dumping `device.status()` and the DP list from the Tuya IoT Platform:
- DP 1–4: `switch_1..4` (bool)
- DP 7–10: `countdown_1..4` (int seconds). The countdown runs **inside the device** and toggles the channel when it reaches 0.
- A power-on-behaviour DP (often `relay_status`, values like `off` / `on` / `memory`) decides the state after a power cut.

Write a small script `services/engine/scripts/discover_dps.py` that prints all DPs and their current values, and
document the confirmed mapping in `docs/device-aziot-4node-plus.md`.

---

## 3. Tech stack (decided)

| Part | Choice | Why |
|---|---|---|
| Engine (core service) | **Python 3.12 + FastAPI + tinytuya** | `tinytuya` is the most reliable local Tuya library (supports protocol 3.4/3.5). The engine runs 24×7 and is independent of the UI. |
| Scheduler | APScheduler or a small custom asyncio loop (your call; keep it simple and testable) | Cycle and sequence rules |
| DB | **SQLite** (via SQLModel or SQLAlchemy) | One file, easy backup, light on the NAS. File at `data/iot.db` (git-ignored). |
| Dashboard | **Next.js (App Router, TypeScript)** + Tailwind, installable as a **PWA** | Works like an app on Android |
| MCP server | **Python FastMCP**, inside the engine service | Lets Claude/AI control devices (§8) |
| Deploy | **Docker Compose** on the owner's NAS (OpenMediaVault), `restart: always` | Auto-starts after a power cut |
| Remote access | **Tailscale** (no router port-forwarding) | Safe access from outside |
| Later | MQTT (Mosquitto) driver for ESP32 devices; voice | Keep the driver interface ready |

---

## 4. Architecture

```
            ┌──────────────┐      ┌──────────────┐
  Phone ───►│  apps/web    │      │  MCP client  │ (Claude etc., later)
  (PWA)     │  Next.js     │      └──────┬───────┘
            └──────┬───────┘             │ MCP (HTTP)
                   │ REST                │
            ┌──────▼─────────────────────▼───────┐
            │  services/engine (FastAPI)         │
            │  ├─ api/        REST routes        │
            │  ├─ mcp/        FastMCP tools      │
            │  ├─ scheduler/  rule runner        │
            │  ├─ safety/     limits + failsafe  │
            │  ├─ drivers/    tuya | sim | mqtt* │
            │  └─ db/         SQLite models      │
            └──────┬─────────────────────────────┘
                   │ LAN (Tuya local protocol)
            ┌──────▼───────┐
            │ AZIOT 4 Node │
            └──────────────┘
```

### 4.1 Repo layout

```
ms-smart-iot-devices/
├── CLAUDE.md                  # this file
├── README.md                  # how to run (Hinglish-friendly)
├── docker-compose.yml
├── .env.example
├── .gitignore                 # .env, data/, backups/, __pycache__, node_modules, .next
├── docs/
│   ├── CHANGELOG.md
│   ├── CAN_DELETE.md
│   ├── device-aziot-4node-plus.md
│   └── rules.md               # rule types explained with examples
├── data/                      # SQLite + logs (git-ignored)
├── services/
│   ├── engine/
│   │   ├── pyproject.toml
│   │   ├── Dockerfile
│   │   ├── app/
│   │   │   ├── main.py        # FastAPI app + scheduler startup + MCP mount
│   │   │   ├── config.py      # env settings (pydantic-settings)
│   │   │   ├── db/            # models, session, migrations (alembic optional)
│   │   │   ├── drivers/
│   │   │   │   ├── base.py    # Driver interface
│   │   │   │   ├── tuya.py    # tinytuya implementation
│   │   │   │   └── sim.py     # simulator for dev/tests
│   │   │   ├── scheduler/     # rule evaluation + job runner
│   │   │   ├── safety/        # limits, failsafe countdowns
│   │   │   ├── api/           # REST routes
│   │   │   ├── mcp/           # FastMCP server + tools
│   │   │   └── commands/      # /command text parser (simple rules, used later by voice)
│   │   ├── scripts/discover_dps.py
│   │   └── tests/
│   └── voice/                 # placeholder only (README "future")
└── apps/
    └── web/                   # Next.js dashboard (PWA)
        └── Dockerfile
```

### 4.2 Driver interface (keep it generic)

```python
class Driver(Protocol):
    async def get_state(self, device) -> dict[int, bool]           # channel -> on/off
    async def set_channel(self, device, channel: int, on: bool) -> None
    async def set_countdown(self, device, channel: int, seconds: int) -> None   # 0 = cancel
    async def get_countdown(self, device, channel: int) -> int
    async def ping(self, device) -> bool
```

Implementations: `TuyaDriver` (tinytuya, LAN), `SimDriver` (in-memory, honours countdowns with real timers so
safety logic can be tested), later `MqttDriver`.
tinytuya calls are blocking: run them in a thread executor, keep a persistent connection per device, retry on failure,
and add per-device locking so two commands don't collide.

### 4.3 Simulator

`DRIVER=sim` in `.env` runs everything without hardware. The dashboard should show a "SIMULATOR" badge in this mode.

---

## 5. Safety design (most important part)

**Principle:** if the engine/NAS/Wi-Fi dies, the device must end up in the **safe state on its own.**
The device's built-in countdown is the failsafe; the engine only handles the "come back" part.

Each channel has a **safety profile**:

| Profile | Safe state | Failsafe behaviour | Used for |
|---|---|---|---|
| `heater` | OFF | Every time the engine turns it ON, it **also sets the device countdown** to the ON duration (≤ max). If the engine dies, the device turns itself OFF. | L1 |
| `keep_on` | ON | Every time the engine turns it OFF, it **sets the device countdown** to the OFF duration so the device turns itself back ON. If the router/Wi-Fi dies during the OFF period, power still comes back. | L3 router UPS, maybe L2 NAS |
| `normal` | none | No forced countdown | L4 |

Hard limits (stored in DB per channel, enforced in the engine for **every** source: UI, API, MCP, rules):
- `heater`: max continuous ON = **90 min** (configurable, but the engine rejects values above an absolute cap of 120 min). Minimum OFF between runs = 1 min (hard lock, owner's decision on 2026-12-18), then a 5 min "still hot" warning in the dashboard that does not block.
- `keep_on`: max continuous OFF = **30 min** (absolute cap 60 min).
- Any command that breaks a limit is rejected with a clear error (and logged). It is never silently "fixed".

Other safety requirements:
- **Power-on behaviour**: set the device's power-on state per channel if the DP exists (heater → `off`, router UPS → `on`). Document what you found.
- **Startup reconciliation**: when the engine starts, read the real device state and countdowns. If a heater channel is ON with no countdown, set one immediately (remaining time of the active rule, or the max). Never assume DB state = real state.
- **Watchdog**: poll device state every 30–60 s. If the device state differs from what's expected, log it and re-apply failsafe countdowns.
- Manual wall-switch presses also change state; treat them as valid. If someone turns the heater ON by the wall switch, the engine should detect it at the next poll and apply the heater countdown.
- Every action is logged: time, channel, action, source (`ui` / `rule:<id>` / `mcp` / `wall_switch` / `failsafe`), result.

---

## 6. Data model (SQLite)

- `sites`: id, slug (`home-1`, `home-2`), name, timezone (default `Asia/Kolkata`)
- `devices`: id, site_id, name, driver (`tuya` | `sim` | `mqtt`), tuya_device_id, ip, protocol_version, local_key_env_name (the **name** of the env var, not the key itself), enabled
- `channels`: id, device_id, index (1–4), name, appliance_type, safety_profile, max_on_minutes, max_off_minutes, min_off_minutes, power_on_state, enabled
- `rules`: id, channel_id, name, type, params (JSON), active_window (JSON, optional), enabled, priority, created_at
- `rule_runs`: id, rule_id, state (current step, next fire time), started_at, ended_at
- `events`: id, ts, channel_id, action, source, details (JSON), ok
- `settings`: key/value

Timezone: all scheduling in `Asia/Kolkata`. Store timestamps in UTC and show them in IST.

---

## 7. Rule types (v1)

Document all of these with examples in `docs/rules.md`.

1. **cycle**: repeat ON for X min, OFF for Y min.
   `{"on_min": 60, "off_min": 15}`
   Example: heater runs 60 min, rests 15 min, repeats.
2. **sequence**: run a list of steps once or in a loop.
   `{"steps": [{"on": 60}, {"off": 30}, {"on": 45}, {"off": 15}], "loop": false}`
   Example: "1 hour on, half an hour rest, then 45 min on".
3. **window**: wraps any rule with an active time window, which can cross midnight.
   `{"start": "22:00", "end": "06:00", "days": [0,1,2,3,4,5,6]}`
   Outside the window the channel goes to its **safe state**.
4. **daily**: turn ON/OFF at fixed times. `{"on_at": "18:00", "off_at": "23:00"}`
5. **interval_off** (for `keep_on` channels): every N hours, turn OFF for M minutes.
   `{"every_hours": 4, "off_min": 20}`
   Example: router UPS or NAS charger.
6. **timer** (one-shot): ON now for N minutes, then OFF (or the reverse).

Rule engine requirements:
- Only one active rule per channel at a time (by priority). A manual UI action pauses the rule for that channel until "Resume" (or for a configurable time).
- Every ON/OFF the rule performs goes through the safety layer (§5), so countdowns are set automatically.
- Survives restarts: on boot, recompute where each rule should be now from `rule_runs` and the clock, then reconcile.
- Unit-test the time math, including crossing midnight, DST-free IST, and engine restarts mid-step. Use the simulator and a fake clock.

---

## 8. Interfaces

### 8.1 REST API (FastAPI, prefix `/api`)

- `GET /health`
- `GET /sites`, `GET /devices`, `GET /devices/{id}/state`
- `POST /channels/{id}/on` `{ "minutes": 60 }` (minutes required for `heater` profile)
- `POST /channels/{id}/off` `{ "minutes": 20 }` (minutes required for `keep_on` profile)
- `PATCH /channels/{id}` (rename, profile, limits)
- `GET/POST/PATCH /rules`, `POST /rules/{id}/enable`, `POST /rules/{id}/disable`
- `POST /channels/{id}/pause-rules`, `POST /channels/{id}/resume-rules`
- `GET /events?channel_id=&limit=`
- `POST /command` `{ "text": "heater 1 ghanta chalao" }` (simple rule-based parser in v1; returns the parsed action and the result. Future voice/LLM input uses this.)

Auth: single bearer token from `.env` (`API_TOKEN`). The dashboard holds it server-side. The API is LAN/Tailscale only.

### 8.2 Dashboard (Next.js PWA)

Pages:
- **Home**: site switcher (home 1 / home 2); card per channel with name, ON/OFF, time left on countdown, active rule, quick buttons (ON 30/60 min, OFF, pause rule)
- **Rules**: list + create/edit form for each rule type, with a preview timeline ("next 6 hours: ON 22:00–23:00, OFF 23:00–23:15 …")
- **Devices**: device info, connection status, last seen, DP debug view
- **Logs**: events table with filters
- **Settings**: limits per channel, API status, simulator badge

UX: mobile-first, large touch targets, dark mode, Hindi/English labels are fine. Auto-refresh state every 10 s (or SSE).

### 8.3 MCP server (build now, connect later)

Use **FastMCP** (Python), mounted in the engine (streamable HTTP transport, e.g. `/mcp`), protected by `MCP_TOKEN`.
Tools call the **same service layer** as REST, so the safety limits apply automatically.

| Tool | Purpose |
|---|---|
| `list_sites()` | Sites |
| `list_devices(site?)` | Devices + channels + live state |
| `get_channel_status(channel)` | ON/OFF, countdown left, active rule |
| `switch_channel(channel, on, minutes?)` | Turn ON/OFF; minutes required per safety profile |
| `list_rules(channel?)` | Rules |
| `create_rule(channel, type, params, window?)` | Create a rule (validated) |
| `set_rule_enabled(rule_id, enabled)` | Enable/disable |
| `pause_rules(channel, minutes?)` / `resume_rules(channel)` | Manual override |
| `get_events(channel?, limit=20)` | Recent log |
| `get_usage(channel, period)` | ON time today/week (e.g. "heater kitna chala?") |

Channel arguments accept an id or a friendly name ("heater", "L1"). Tool descriptions must clearly state the limits.
**No tool may delete anything**: there is no delete tool for rules or devices (disable only).
Add `docs/mcp.md` with connection instructions for Claude Desktop / Claude Code (to be used later via Tailscale).

---

## 9. One-time setup the owner does (write these steps in README, in simple Hinglish)

1. **Router**: find the device by its MAC address and set a **DHCP reservation** (fixed IP).
2. **Tuya IoT Platform** (iot.tuya.com, free developer account):
   - Create a Cloud project (data centre: **India**).
   - Under Devices → Link App Account, scan the QR code with the app the device is paired in (AZIOT / Smart Life / Tuya).
3. Run `python -m tinytuya wizard` with the project's Access ID/Secret. It gives the device's **Local Key**.
   Put it in `.env` (`TUYA_LOCAL_KEY_AZIOT1=...`). It's never printed in logs or committed.
4. Note: **re-pairing the device in the app changes the Local Key.** Then repeat step 3.
5. Run `scripts/discover_dps.py`, confirm DPs and protocol version, and update the device doc.

---

## 10. Deployment

- `docker-compose.yml` with services `engine` (port 8100) and `web` (port 3100). `restart: always`. Mount `./data` as a volume.
- Engine container uses `network_mode: host` if needed for LAN device discovery/UDP; otherwise bridge with the device IP configured.
- Works on the NAS (x86_64 Debian/OpenMediaVault) and on a Mac for development.
- Daily SQLite backup into `data/backups/` (keep the last 14; never delete older user files outside this folder).
- `README.md`: dev run (`DRIVER=sim`), production run, how to add a device, how to update.

---

## 11. Milestones (do them in order)

**M0: Scaffold**
Repo layout, `.gitignore`, `.env.example`, Docker Compose, empty FastAPI `/health`, empty Next.js app, CHANGELOG.
✅ `docker compose up` works with `DRIVER=sim`.

**M1: Driver + device control**
`SimDriver`, `TuyaDriver`, `discover_dps.py`, REST on/off + state, events log.
✅ With the real device: L1–L4 toggle from curl. Countdown DP verified.

**M2: Safety layer**
Profiles, limits, failsafe countdowns, startup reconciliation, watchdog, wall-switch detection.
✅ Tests: kill the engine while the heater is ON → the simulator turns it OFF via countdown. Router-UPS OFF → comes back ON by itself.

**M3: Rule engine**
cycle, sequence, window, daily, interval_off, timer; pause/resume; restart-safe.
✅ Heater rule "60 ON / 15 OFF, 22:00–06:00" runs correctly in the simulator with a fake clock and on the real device.

**M4: Dashboard (PWA)**
Home, Rules (with preview timeline), Devices, Logs, Settings.
✅ The owner controls everything from an Android phone, installed as a PWA.

**M5: MCP server**
FastMCP tools from §8.3, token auth, `docs/mcp.md`.
✅ MCP Inspector can list devices and switch a channel. Limits are enforced (an over-limit request is rejected).

**M6: Deploy on NAS + Tailscale**
✅ Runs after a NAS reboot without manual steps. Reachable from outside via Tailscale.

**Later (not now)**: second site, MQTT/ESP32 driver, `/command` with an LLM fallback, voice (Android / ESP32-S3 listener), notifications (Telegram/ntfy), energy estimates.

---

## 12. Code quality

- Python: type hints, `ruff` + `pytest`; async FastAPI; settings via `pydantic-settings`.
- TypeScript: strict mode, ESLint; API client typed from the FastAPI OpenAPI schema if convenient.
- Small focused modules. Comments explain *why*, especially in safety code.
- Never log secrets. Mask the device key in debug output.