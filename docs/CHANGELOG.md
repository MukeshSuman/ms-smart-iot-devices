# Changelog

## 2026-12-28: Version 0.9.1, pages no longer wait for an offline switch
- **Problem:** with the switch unreachable, every page load read it again and also waited behind the
  watchdog's read. Each read of an unreachable switch takes 10-30 s, so the device (Edit) page seemed dead.
- **Fix:** while a device is offline, a page load answers at once from memory when the last read failed
  less than 30 s ago or another read is already running. The watchdog keeps trying every 30 s.
- **Device page:** the Tuya cloud form comes first while the switch is offline (that is when it is needed)
  and says "no contact" instead of "on the home Wi-Fi".
- Backup: `backups/2026-12-28-before-cloud/service-before-offline-fix.py`.

## 2026-12-28: Version 0.9.0, control a switch that is in another house (Tuya cloud route)
- **Why:** the extension board moved to a house with its own Wi-Fi. The engine only spoke the Tuya local
  protocol, which works on the same LAN, so the dashboard showed every socket Offline.
- **New route:** the engine tries the home Wi-Fi first. When the switch is not reachable there and a Tuya IoT
  Platform login is saved, it uses the Tuya cloud instead (`drivers/tuya_cloud.py`, `drivers/auto.py`). Every
  10 minutes it checks again whether the switch is back on the home Wi-Fi.
- **Same safety:** commands go through the same service layer; heater ON still sets the device countdown,
  which runs inside the switch. The switch command and the timer are separate messages, and every write is
  read back to confirm.
- **Quota care:** cloud readings are cached (one read about every 150 s, refreshed early when a countdown may
  have ended), and calls are counted per month against the trial quota (about 26,000).
- **Login:** saved from the device page or via `TUYA_ACCESS_ID` / `TUYA_ACCESS_SECRET`. Stored in
  `data/tuya-cloud.json` (file mode 600). API replies never return the secret.
- **Dashboard:** "Internet se" badge when a device is reached through the cloud, a clearer offline hint, and a
  cloud login form with the monthly call counter on the device page.
- **Limits:** the switch must be on Wi-Fi with internet; a switch that only talks Bluetooth to a phone cannot be
  reached by any server.
- Backup: `backups/2026-12-28-before-cloud/`.

## 2026-12-20: Version 0.8.0, switching ON by hand joins the schedule's slot
- **Owner's decision:** a channel switched ON by hand shortly before a slot stays ON and runs on through that
  slot, instead of going OFF just before it starts.
- **Before a slot (up to 2 h ahead):** the engine moves the device timer to the slot's end (touching slots count
  as one). More than 2 h ahead nothing changes.
- **Inside a slot that was skipped by hand OFF:** ON by hand joins the slot again, so it ends at the slot's end
  instead of staying ON with no timer.
- **Heater:** the joined run never passes its max ON (90 min) counted from when it went ON. If the max ON ends
  before the slot starts, the run is not stretched; the slot starts it after its rest.
- At a slot's start, a channel already ON with a timer to the slot's end gets no second command, and a heater
  at its max ON no longer marks the slot as failed.
- Hand OFF is unchanged: it skips the current slot only.
- Card: "Slot ke saath 7:02 pm par OFF". 5 new engine tests.
- Backup: `backups/2026-12-20-before-manual-join/`.

## 2026-12-20: Version 0.7.0, schedule: OFF gaps, JSON copy/paste, day list from the schedule start
- **OFF gaps:** between two slots a yellow chip shows the OFF time ("OFF 5m, 22:25 se 22:30 tak"). After the last
  slot a chip shows the OFF until the first slot comes round again ("OFF 14h 35m, 06:25 se 21:00 tak").
- **JSON:** "JSON copy karo" copies `{"slots": [...], "ranges": [...]}` (times only, nothing about the switch).
  "JSON daalo" takes pasted JSON; "Validate karo" checks the format (unknown keys, HH:MM times, days 0-6, 1-12 slots,
  at most 2 planned times, overlaps) and lists every problem. Valid JSON is put into the editor only on
  "Editor mein lagao"; switch limits such as the heater's 90 min are still checked on save. On plain http
  (a LAN address) copy falls back to the old copy command, or shows the text to copy by hand.
- **Day list:** "Aaj aise chalega" now starts where the schedule's day starts (the planned time, else after the
  longest OFF), e.g. 21:00 ... 06:25, and ends with the long OFF until 21:00. The colour bar stays 00-24.
- No OFF chip between two slots that run on different days: the clock gap between them is not a real OFF.
- Backup: `backups/2026-12-20-before-schedule-json/`.

## 2026-12-20: Version 0.6.1, slots ordered by the owner's day, not the clock
- **Bug:** with a night schedule (planned time 21:00-07:00), a slot at 00:00 or 00:30 jumped above the 21:00 slot,
  because slots were sorted from midnight.
- **Fix:** slots are sorted from the start of the first enabled planned time. Without one, the day starts after the
  longest OFF stretch, so 21:00, 23:00, 00:00, 01:00 stay in that order, and day slots stay in clock order.
  Changing a planned time re-orders the slots too.

## 2026-12-20: Version 0.6.0, schedule editor: order, clashes, planned time
- **Order:** slots are sorted by start time when you leave a slot, not while typing (moving a slot between its
  start and end time sent the next tap to a different slot).
- **Clash:** of two overlapping slots, the newer one gets a red border and says which slot it hits; save is blocked.
- **Planned time:** up to two stretches such as 21:00-07:00, each with a toggle. Slots outside the enabled ones
  get an orange border (a warning only). A new slot is placed in a free hour inside the planned time. Overlapping
  planned times are refused. Stored with the schedule as `ranges`; the engine never acts on them.
- **Day list:** each ON/OFF stretch shows its length ("21h", "2h 30m"). Whole hours no longer show "0m".
- Engine: `POST /schedules` accepts `ranges`; `GET /channels/{id}/schedule` returns them. 4 new tests.
- Backup: `backups/2026-12-20-before-schedule-ranges/`.

## 2026-12-19: Version 0.5.0 and a version system
- **What:** engine and web share one version, now **0.5.0** (M0–M4 done, plus schedule and local/live modes).
  `scripts/set-version.sh X.Y.Z` sets it in `services/engine/pyproject.toml` and `apps/web/package.json` together.
- **Where it shows:** a `v0.5.0` tag next to the title; at the bottom of Home, the version and the web and engine
  build times; `GET /api/health` returns `version` and `built_at`.
- **Stale page:** a page opened before a redeploy shows "Naya version aa gaya, reload karo". If web and engine
  versions differ, an amber note asks for a full redeploy.
- **Why:** after a Portainer redeploy there was no way to tell whether the phone showed the new code.
- Backup: `backups/2026-12-19-before-version/`.

## 2026-12-19: Clearer logs page and durations
- **Logs:** events are grouped by day (Aaj, Kal, date), each with a coloured chip (ON, OFF, Timer, Fail…),
  the source in plain words ("Dashboard se", "Schedule se") and the error in a red box. A "Galtiyan" filter
  shows only failed commands. Why: the old list was a dense wall of text with raw sources like "ui".
- **Durations:** past a day they read "1d 15h" instead of "39h 30m".
- Source labels now live in one place (`lib/format.ts`), shared by the logs and switch pages.
- **Switch card:** ON/OFF now sits on the right, under the toggle. On phones the card, icon and toggle are
  smaller (about 15% shorter card). The four small buttons share one fixed size, and an active cycle or
  schedule fills its button instead of drawing a ring outside it. Card and buttons shrink slightly when pressed.
- Backup: `backups/2026-12-19-before-ui/`.

## 2026-12-19: No flip-flop after a tap; switch by hand from the schedule page
- **Engine:** for 10 s after its own confirmed command, a reading with the old state is ignored. It is not
  recorded as a wall switch, does not pause a cycle or schedule, and triggers no correction.
- **Dashboard:** after a tap the card keeps the chosen state for 6 s, so a late reading cannot flip it back.
- **Schedule page:** "Abhi ON/OFF karo" buttons. Switching by hand skips only the current slot; the card says so.
- **Phones:** smaller cards, icons, toggle and text below 640 px wide.

## 2026-12-18: Heater rest 1 min, then a 5 min warning
- **What:** after a heater goes OFF, ON is locked for 1 min (was 10). For the next minutes, up to 5 min after OFF,
  its card is red and says how long ago it went OFF, but ON works.
- **Why:** 10 min blocked normal use; 5 min is enough for an appliance to cool down.
- **Database:** heaters saved with the old 10 min default are changed to 1 min once, at startup. A value set
  later is kept.

## 2026-12-18: Daily schedule (time of day)
- **What:** ON slots by time of day and day of week per switch, OFF outside them. The card has its own Schedule button next to Timer,
  Cycle and Log, and the page lists the day as ON and OFF times. See `docs/rules.md`.
- **Look:** the day bar shows the sky (night, sunrise, noon, sunset) with sun and moon icons, and each time has
  a time-of-day icon.
- **Safety:** each slot is ended by the timer inside the switch. Heater limits are checked when saving.
- **Database:** new table `schedules`, created automatically. Backup: `backups/2026-12-18-before-schedule/`

## 2026-12-18: Local and live environments
- **What:** `APP_ENV=local|live`. Live always runs the real devices. Local starts with the simulator every time and
  has a dashboard button to switch to the real devices until the next restart. `DRIVER` still works when
  `APP_ENV` is not set (`tuya` means live).
- **Why:** a development copy on the Mac was controlling the real switch at the same time as the NAS.
- **Backup:** `backups/2026-12-18-before-modes/`

## 2026-12-18: Installed app kept asking for the password
- **What:** the login cookie is now `SameSite=Lax` instead of `Strict`, and `Secure` when the page is opened over https.
- **Why:** opening the installed app from the Android home screen could leave a strict cookie out.
  Users who logged in before must log in once more.

## 2026-12-17: Deploy from Portainer
- **What:** settings reach the engine from the stack's environment variables, not only from an `.env` file.
  `DATA_PATH` chooses the data folder. The engine gets 90 s to start before it counts as unhealthy.
- **Why:** without an `.env` file the engine got no `API_TOKEN`, stopped at startup, and the whole stack failed.

## 2026-12-17: Hardening against crashes, hangs and lost timers (part of M2)
- **Timed ON, every socket type:** the end time is saved before the command is sent. If the engine dies before the
  timer starts, the next start sets it. If the timer cannot be confirmed, the socket is switched OFF.
- **Lost timer** (power cut): set again with the time that was left, or switched OFF if the end has passed.
- **Hangs:** a device call is given up after 25 s. If a background loop is silent for 5 min, the engine exits and
  Docker restarts it.
- **Cycles:** steps can no longer run twice at once, and one broken cycle no longer stops the others.
- **Tests:** 60 random runs with lost messages, engine kills and power cuts. On the real switch (L4): engine killed
  during a 2 min ON, the switch turned itself OFF on time.
- **Remaining gaps:** see `docs/device-aziot-4node-plus.md`.
- **Backup:** `backups/2026-12-17-before-hardening/`

## 2026-12-17: ON/OFF cycles (part of M3)
- **What:** repeat ON and OFF periods per switch, with a preview, a repeat count and live status. See `docs/rules.md`.
- **Why:** for example 1 hour ON, 10 min OFF, repeated.
- **Backup:** `backups/2026-12-17-before-cycle/`

## 2026-12-17: Prepared for a public repo
- **What:** names, places and device identifiers removed from tracked files. Private notes moved to
  `CLAUDE.local.md` and device ids to `.env`, both git-ignored.
- **Backup:** `backups/2026-12-17-before-public/`

## 2026-12-17: Board type, socket purpose, auto OFF in the device, offline-aware history
- **What:** board type (extension, modular, old board); purpose per socket including "heavy load"; green/grey/amber
  states; auto OFF per switch; time without contact is recorded as unknown instead of ON or OFF.
- **Why:** the first device is an extension board, where the plugged-in load changes. The OFF timer runs inside the
  switch, so it works when the router or this system fails.
- **Limit:** for auto OFF after a wall-switch press, the engine must be running to start the timer.
- **Database:** new columns are added automatically at startup. Backup: `backups/2026-12-17-before-automation/`.

## 2026-12-17: New UI, add-device flow, naming, history, login, PWA
- **What:** colourful mobile-first dashboard; Add device (Tuya cloud for keys + LAN scan for the address); device
  and switch names; per-switch ON/OFF history (`state_changes` table); single-user login; installable PWA.
- **Names and types:** nothing is guessed. Switches are "Switch 1..4" until named. The type chosen for a switch sets its
  safety profile. Load 1 of the AZIOT is preselected as heater because it is the heavy-load channel.
- **Keys:** keys of devices added in the dashboard are stored in `data/device-keys.json` (git-ignored, owner-only),
  not in `.env`, because the engine has to write them.
- **DPs:** detected per device when it is added, instead of a fixed mapping.
- **Data:** the simulator now uses `data/iot-sim.db`. The old simulator database was moved to the backup.
- **Backup:** `backups/2026-12-17-before-ui/`, `backups/2026-12-17-replaced-files/`

## 2026-12-17: Real device setup
- **What:** switch found on the LAN, Tuya cloud project linked to it (read permission only), new
  `scripts/fetch_local_key.py`.
- **Why:** the script replaces the tinytuya wizard, which prints keys and writes them to extra files.

## 2026-12-17: M1 device control, M2 safety layer, Home and Logs screens
- **What:** SQLite models and defaults, simulator and Tuya drivers, REST control, event log, safety
  limits, failsafe countdowns, startup reconciliation, watchdog, `discover_dps.py`, Home and Logs pages.
- **Why:** the M0 page was almost empty. M2 was built together with M1 so that the heater
  button never exists without its safety limits.
- **Added to the planned data model:** `channel_states` (last seen state, needed to detect wall-switch
  presses and measure run time).
- **Backup:** `backups/2026-12-17-m0/`
- **Not done:** nothing has been tested on the real device; DPs and power-on behaviour are unconfirmed.

## 2026-12-17: M0 scaffold
- **What:** repo layout, `.gitignore`, `.env.example`, Docker Compose, FastAPI `/api/health`,
  minimal Next.js app, README and docs.
- **Why:** base for the milestones in `CLAUDE.md` section 11.
