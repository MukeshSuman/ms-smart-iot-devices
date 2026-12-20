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
- **Limits:** heater at most 90 min ON and at least 1 min OFF (defaults); Router/UPS at most 30 min OFF.
  For 5 min after a heater goes OFF the dashboard shows a red "may still be hot" warning, but ON is allowed after
  the first minute.
- **By hand:** a tap in the dashboard, or on the wall switch or Smart Life app, pauses the cycle until it is started again.
- **After a power cut or restart:** the cycle continues where the clock says it should be.

API: `POST /api/rules`, `POST /api/rules/{id}/enable`, `POST /api/rules/{id}/disable`, `GET /api/channels/{id}/rule`.

## Not built yet

Active time window (for example 22:00 to 06:00), fixed daily times, and OFF every few hours.


## Schedule (time of day)

ON during chosen times of day, OFF the rest of the time. Example: ON 21:00 to 23:00 every day, OFF from
23:00 until 21:00 the next day.

```json
{"slots": [{"start": "21:00", "end": "23:00", "days": [0, 1, 2, 3, 4, 5, 6]}]}
```

- Up to 12 slots. Days are the days a slot starts on, Monday = 0, in the site's time zone (IST).
- An end at or before the start crosses midnight: `23:00` to `03:00` runs into the next morning.
- At the start of a slot the engine switches ON with the **device timer set to the end of the slot**, so the switch
  turns itself OFF even if the server is down. Slots that touch get one timer, so there is no OFF in between.
  The timer counts whole minutes, so a slot started part-way through a minute ends up to a minute early.
- Started inside a slot (or the engine was down at its start): ON for the time the slot has left.
- Switched OFF by hand during a slot: that slot is skipped. The next slot runs as usual.
- Switched ON by hand during a slot (after a hand OFF) or up to 2 hours before one: it joins that slot and
  stays ON until the slot's end (the device timer is moved there). A heater still stops at its max ON.
- Heater: no ON stretch longer than its max ON (touching slots count as one), and at least its min OFF between
  slots. Router/UPS sockets cannot have a schedule.
- A channel runs either a schedule or a cycle. Starting one stops the other.
- Stopping a schedule leaves the switch as it is. A slot that is ON ends on its device timer.
- **Planned time** (optional): up to two stretches of the day, each with an on/off toggle, saved as
  `"ranges": [{"start": "21:00", "end": "07:00", "enabled": true}]`. They must not overlap. They only guide the
  dashboard while making slots: a slot outside every enabled range is marked orange. The engine never switches
  anything because of them.
- In the editor, slots are kept in the order the day runs (re-sorted when you leave a slot), counted from the
  start of the first enabled planned time, else from the end of the longest OFF stretch: 23:00 comes before 00:30.
  Of two overlapping slots the one added later is marked red, and the schedule cannot be saved until it is fixed.
- Between slots the editor shows the OFF time in a yellow chip, and after the last slot the OFF until the first.
- **JSON:** the editor can copy and paste a schedule as `{"slots": [...], "ranges": [...]}`. Pasted JSON is
  validated for format first; the channel's own limits are checked when it is saved.
