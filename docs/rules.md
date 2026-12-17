# Rules

## Cycle (`sequence`)

Repeats ON and OFF periods on one switch. One cycle per switch; saving a new one replaces it.

```json
{"steps": [{"on": 60}, {"off": 10}], "repeat": null}
```

1 hour ON, 10 min OFF, until stopped. Periods can differ, and `repeat` limits the number of rounds:

```json
{"steps": [{"on": 60}, {"off": 30}, {"on": 45}, {"off": 15}], "repeat": 2}
```

- Steps go ON, OFF, ON, OFF; 1 to 10 pairs; 1 to 720 min each.
- **Who switches:** every ON is ended by the timer inside the switch. The next ON needs the engine. If the engine
  dies, the switch goes OFF on time and stays OFF. For Router/UPS it is the other way round: the switch itself comes back ON.
- **Limits:** heater at most 90 min ON and at least 10 min OFF (defaults); Router/UPS at most 30 min OFF.
- **By hand:** a tap in the dashboard, or on the wall switch or Smart Life app, pauses the cycle until it is started again.
- **After a power cut or restart:** the cycle continues where the clock says it should be.

API: `POST /api/rules`, `POST /api/rules/{id}/enable`, `POST /api/rules/{id}/disable`, `GET /api/channels/{id}/rule`.

## Not built yet

Active time window (for example 22:00 to 06:00), fixed daily times, and OFF every few hours.
