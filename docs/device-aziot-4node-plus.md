# AZIOT 4 Node Plus Smart Switch

| Field | Value |
|---|---|
| Tuya Device ID | private, shown in the Tuya app |
| MAC | private, shown in the Tuya app |
| LAN IP | e.g. `192.168.1.50`; reserve it in the router |
| Protocol version | 3.5 (from the LAN broadcast) |

## Data points

Detected on the real device on 2026-12-17 from the type of each value. L4 was tested: ON with a 60 s
countdown, engine stopped, and the switch turned itself OFF on time.

| DP | Meaning | Present | Behaviour tested |
|---|---|---|---|
| 1-4 | switch L1-L4 (bool) | yes | L4 only |
| 7-10 | countdown L1-L4 (seconds, toggles the channel at 0) | yes | L4 only |
| 14 | probably power-on behaviour, whole device; value `memory` | yes | no |
| 19 | unknown, empty value | yes | no |

The countdown is reported in 30 s jumps (60, 60, 60, 30, ...), so the engine keeps its own end time.

Installed as an extension board: 4 sockets and 4 switches.

## To check on the real device before using the heater

- Countdown with the Wi-Fi router off (so far tested only with the engine stopped).
- What happens to a running countdown when the wall switch is pressed.
- State after a power cut. DP 14 is `memory`, so a socket that was ON probably comes back ON, without its
  countdown. The engine then sets the countdown again, but only if it is running. Setting DP 14 to `off` would also
  keep a router or UPS socket OFF after a power cut, so it is not changed without the owner's decision.

## Known limits

- Switch and countdown must be two messages. Sent together, the socket turned ON with countdown 0 and stayed ON
  (tested on L4). If the engine dies between the two, there is no timer until the engine restarts.
- An ON without minutes and without auto OFF has no end. After a wall-switch ON, the engine must be running to start
  the auto OFF timer.
