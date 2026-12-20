"use client";

import { CalendarClock, Moon, Plus, Square, Sun, Sunrise, Sunset, Trash2 } from "lucide-react";
import { Fragment, useEffect, useRef, useState } from "react";
import { JsonTools } from "./ScheduleJson";
import { call } from "@/lib/api";
import { formatDuration, formatTime } from "@/lib/format";
import type { Channel, HomeData, PlannedRange, Schedule, Slot } from "@/lib/types";
import { Alert, INPUT, PANEL, PRIMARY } from "./ui";

const DAYS = ["Som", "Mangal", "Budh", "Guru", "Shukra", "Shani", "Ravi"]; // Monday = 0
const EVERY_DAY = [0, 1, 2, 3, 4, 5, 6];
const MAX_SLOTS = 12;
const MAX_RANGES = 2;

/** A slot being edited. The id is its creation order: on an overlap the newer slot is the one marked. */
type Row = Slot & { id: number };

export function ScheduleEditor({ initial }: { initial: Channel }) {
  const [channel, setChannel] = useState(initial);
  const [ranges, setRanges] = useState<PlannedRange[]>(initial.schedule?.ranges ?? []);
  const [slots, setSlots] = useState<Row[]>(() =>
    inDayOrder(
      (initial.schedule?.slots ?? [{ start: "21:00", end: "23:00", days: EVERY_DAY }]).map((slot, i) => ({
        ...slot,
        id: i + 1,
      })),
      initial.schedule?.ranges ?? [],
    ),
  );
  const nextId = useRef(1000); // above any id given to a saved slot
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  async function refresh() {
    const { data } = await call<HomeData>("/api/home");
    const next = data?.devices.flatMap((d) => d.channels).find((c) => c.id === initial.id);
    if (next) setChannel(next);
  }

  useEffect(() => {
    // Only while the page is visible: a forgotten tab must not keep reading the switch.
    const poll = setInterval(() => {
      if (!document.hidden) void refresh();
    }, 10_000);
    return () => clearInterval(poll);
    // refresh only uses the channel id, which never changes here
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const schedule = channel.schedule;
  const heater = channel.safety_profile === "heater";
  const routerLike = channel.safety_profile === "keep_on";

  async function saveAndStart() {
    setBusy(true);
    setError(null);
    setSaved(false);
    const ordered = inDayOrder(slots, ranges);
    setSlots(ordered);
    const result = await call<{ id: number }>("/api/engine/schedules", "POST", {
      channel_id: channel.id,
      slots: ordered.map(({ start, end, days }) => ({ start, end, days })),
      ranges,
    });
    const started =
      result.error === null
        ? await call(`/api/engine/schedules/${result.data.id}/enable`, "POST", {})
        : result;
    setError(started.error);
    setSaved(started.error === null);
    await refresh();
    setBusy(false);
  }

  async function stop() {
    if (!schedule) return;
    setBusy(true);
    setSaved(false);
    const result = await call(`/api/engine/schedules/${schedule.id}/disable`, "POST", {});
    setError(result.error);
    await refresh();
    setBusy(false);
  }

  const change = (id: number, part: Partial<Slot>) =>
    setSlots((all) => all.map((s) => (s.id === id ? { ...s, ...part } : s)));
  // Put the slots back in time order once a slot is left, not on every keystroke.
  const settle = () => setSlots((all) => inDayOrder(all, ranges));
  // A new planned time can move the start of the day, so the slots are re-ordered with it.
  function changeRanges(next: PlannedRange[]) {
    setRanges(next);
    setSlots((all) => inDayOrder(all, next));
  }

  const problems = findProblems(slots, ranges);
  const origin = dayStart(slots, ranges);
  const rangesClash = rangesOverlap(ranges);
  const blocked = [...problems.values()].some((p) => p.clashWith !== null) || rangesClash;

  function addSlot() {
    const { start, end } = freeHour(slots, ranges);
    const id = nextId.current++;
    setSlots((all) => inDayOrder([...all, { id, start, end, days: EVERY_DAY }], ranges));
  }

  return (
    <div className="max-w-xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold">{channel.name}: Schedule</h1>
        <p className="mt-1 text-slate-300">
          Ghadi ke time se chalega: jitne baje se jitne baje tak ON likhoge, utna ON rahega, baaki
          time OFF. OFF switch ke andar ka timer karta hai, server band ho tab bhi.
        </p>
      </div>

      {routerLike ? (
        <Alert>Router/UPS socket hamesha ON rehna chahiye, isliye iska schedule nahi banta.</Alert>
      ) : (
        <>
          {channel.rule?.status === "running" && (
            <p className="rounded-xl bg-amber-400/15 px-4 py-3 text-sm text-amber-100">
              Is switch ka cycle chal raha hai. Schedule chalu karne par cycle band ho jayega.
            </p>
          )}
          {schedule && <Status schedule={schedule} on={channel.on} />}
          <ManualControl channel={channel} onDone={refresh} />
          {error && <Alert>{error}</Alert>}
          {saved && !error && (
            <p role="status" className="rounded-xl bg-emerald-800/60 px-4 py-3 text-sm">
              Save ho gaya, schedule chalu hai.
            </p>
          )}
          {heater && (
            <p className="rounded-xl bg-orange-500/15 px-4 py-3 text-sm text-orange-100">
              Heater: ek baar mein zyada se zyada {channel.max_on_minutes ?? 90} min ON, aur do
              slot ke beech kam se kam {channel.min_off_minutes ?? 1} min OFF.
            </p>
          )}

          <form
            onSubmit={(event) => {
              event.preventDefault();
              void saveAndStart();
            }}
            className="space-y-4"
          >
            <PlannedTimes ranges={ranges} clash={rangesClash} onChange={changeRanges} />
            {slots.map((slot, i) => (
              <Fragment key={slot.id}>
              <SlotRow
                slot={slot}
                number={i + 1}
                problem={problems.get(slot.id) ?? null}
                numberOf={(id) => slots.findIndex((s) => s.id === id) + 1}
                onChange={(part) => change(slot.id, part)}
                onSettle={settle}
                onRemove={
                  slots.length > 1 ? () => setSlots((all) => all.filter((s) => s.id !== slot.id)) : undefined
                }
              />
              <Gap slots={slots} index={i} origin={origin} />
              </Fragment>
            ))}
            {slots.length < MAX_SLOTS && (
              <button
                type="button"
                onClick={addSlot}
                className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl border border-dashed border-slate-500 font-medium hover:bg-slate-800"
              >
                <Plus className="size-5" aria-hidden />
                Aur ek ON slot jodo
              </button>
            )}
            <DayBar slots={slots} ranges={ranges} origin={origin} />
            {blocked && (
              <p role="alert" className="rounded-xl bg-red-500/15 px-4 py-3 text-sm text-red-200">
                {rangesClash
                  ? "Dono planned time ek-doosre par chadh rahe hain. Pehle unhe theek karo."
                  : "Laal slot doosre slot se takra raha hai. Uska time badlo ya use hatao, phir save hoga."}
              </p>
            )}
            <button type="submit" disabled={busy || blocked} className={`${PRIMARY} w-full`}>
              <CalendarClock className="size-5" aria-hidden />
              {busy ? "Save ho raha hai…" : schedule?.enabled ? "Badlav save karo" : "Save karke chalu karo"}
            </button>
          </form>

          <JsonTools
            slots={slots}
            ranges={ranges}
            conflicts={(next, nextRanges) => {
              const rows = next.map((slot, i) => ({ ...slot, id: i + 1 }));
              const found = [...findProblems(rows, nextRanges).entries()]
                .filter(([, p]) => p.clashWith !== null)
                .map(([id, p]) => `Slot ${id} (${next[id - 1].start}-${next[id - 1].end}) slot ${p.clashWith} se takra raha hai (${p.clashAt}).`);
              if (rangesOverlap(nextRanges)) found.push("Dono planned time ek-doosre par chadh rahe hain.");
              return found;
            }}
            onApply={(next, nextRanges) => {
              const rows = next.map((slot) => ({ ...slot, id: nextId.current++ }));
              setRanges(nextRanges);
              setSlots(inDayOrder(rows, nextRanges));
              setSaved(false);
            }}
          />

          {schedule?.enabled && (
            <>
              <button
                type="button"
                disabled={busy}
                onClick={stop}
                className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-red-700 font-semibold text-white hover:bg-red-600 disabled:opacity-50"
              >
                <Square className="size-5" aria-hidden />
                Schedule band karo
              </button>
              <p className="text-sm text-slate-300">
                Band karne par switch abhi jis state mein hai wahi rahega. Slot chal raha ho to
                switch apne timer par slot ke end par OFF hoga.
              </p>
            </>
          )}
        </>
      )}
    </div>
  );
}

/** Switch by hand from this page. The schedule then skips its current slot only. */
function ManualControl({ channel, onDone }: { channel: Channel; onDone: () => Promise<void> }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const heater = channel.safety_profile === "heater";
  const max = channel.max_on_minutes ?? 90;
  const choices = [30, 60, 90].filter((m) => m <= max);

  async function send(on: boolean, minutes?: number) {
    setBusy(true);
    setError(null);
    const path = `/api/engine/channels/${channel.id}/${on ? "on" : "off"}`;
    const result = await call(path, "POST", minutes ? { minutes } : {});
    setError(result.error);
    await onDone();
    setBusy(false);
  }

  const button =
    "flex min-h-12 flex-1 items-center justify-center rounded-xl px-3 font-semibold disabled:opacity-50";
  return (
    <section className={`${PANEL} space-y-3`} aria-label="Abhi haath se">
      <p className="flex items-center justify-between gap-3">
        <span className="font-medium">Abhi switch</span>
        <strong className={channel.on ? "text-emerald-300" : "text-slate-300"}>
          {channel.on === null ? "Offline" : channel.on ? "ON" : "OFF"}
        </strong>
      </p>
      <div className="flex flex-wrap gap-2">
        {channel.on ? (
          <button type="button" disabled={busy} onClick={() => send(false)} className={`${button} bg-slate-700`}>
            Abhi OFF karo
          </button>
        ) : heater ? (
          choices.map((m) => (
            <button
              key={m}
              type="button"
              disabled={busy || channel.rest_seconds > 0}
              onClick={() => send(true, m)}
              className={`${button} bg-emerald-700 text-white`}
            >
              {m} min ON
            </button>
          ))
        ) : (
          <button type="button" disabled={busy} onClick={() => send(true)} className={`${button} bg-emerald-700 text-white`}>
            Abhi ON karo
          </button>
        )}
      </div>
      {error && <Alert>{error}</Alert>}
      <p className="text-sm text-slate-300">
        Haath se OFF: abhi wala slot chhoot jaata hai, agla apne time par chalega. Haath se ON: slot
        chal raha ho ya 2 ghante ke andar aane wala ho, to usse jud jaata hai aur slot ke end par OFF
        hota hai (heater apne max ON tak hi).
      </p>
    </section>
  );
}

type Problem = {
  /** Id of an older slot this one runs into, with the clashing time of day. */
  clashWith: number | null;
  clashAt: string | null;
  /** Part of the slot lies outside every planned time that is switched on. */
  outside: boolean;
};

function SlotRow(props: {
  slot: Row;
  number: number;
  problem: Problem | null;
  numberOf: (id: number) => number;
  onChange: (part: Partial<Slot>) => void;
  onSettle: () => void;
  onRemove?: () => void;
}) {
  const { problem } = props;
  const { slot } = props;
  const minutes = length(slot);
  const crosses = toMinutes(slot.end) <= toMinutes(slot.start);
  const everyDay = slot.days.length === 7;

  function toggleDay(day: number) {
    const days = slot.days.includes(day) ? slot.days.filter((d) => d !== day) : [...slot.days, day];
    props.onChange({ days: days.sort() });
  }

  return (
    <fieldset
      // Re-sort only when focus leaves this slot: moving it while its end time is still being typed
      // would send the next tap to a different slot.
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget as Node | null)) props.onSettle();
      }}
      aria-invalid={problem?.clashWith != null}
      className={`${PANEL} min-w-0 space-y-3 ${
        problem?.clashWith != null
          ? "border-2 border-red-500! bg-red-950/40!"
          : problem?.outside
            ? "border-2 border-orange-400!"
            : ""
      }`}
    >
      <legend className="sr-only">Slot {props.number}</legend>
      {/* Remove sits on its own row, so both times keep their full width on a phone. */}
      <div className="flex min-h-10 items-center justify-between">
        <span className="font-medium">Slot {props.number}</span>
        {props.onRemove && (
          <button
            type="button"
            aria-label={`Slot ${props.number} hatao`}
            onClick={props.onRemove}
            className="flex min-h-10 items-center gap-1.5 rounded-lg bg-slate-900 px-3 text-sm hover:bg-slate-700"
          >
            <Trash2 className="size-4" aria-hidden />
            Hatao
          </button>
        )}
      </div>
      <div className="flex items-end gap-3">
        <label className="block min-w-0 flex-1 space-y-1.5">
          <span className="text-sm font-medium">ON kab se</span>
          <input
            type="time"
            required
            value={slot.start}
            onChange={(e) => props.onChange({ start: e.target.value })}
            className={INPUT}
          />
        </label>
        <label className="block min-w-0 flex-1 space-y-1.5">
          <span className="text-sm font-medium">OFF kab</span>
          <input
            type="time"
            required
            value={slot.end}
            onChange={(e) => props.onChange({ end: e.target.value })}
            className={INPUT}
          />
        </label>
      </div>
      <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-slate-300">
        {minutes > 0 ? (
          <>
            <TimeOfDay minutes={toMinutes(slot.start)} />
            <span className="tabular-nums">{slot.start}</span>
            <span aria-hidden>→</span>
            <TimeOfDay minutes={toMinutes(slot.end)} />
            <span className="tabular-nums">{slot.end}</span>
            <span>
              ({formatDuration(minutes * 60)} ON{crosses ? ", raat 12 ke baad agle din tak" : ""})
            </span>
          </>
        ) : (
          "Shuru aur khatam alag rakho"
        )}
      </p>
      {problem?.clashWith != null && (
        <p className="rounded-lg bg-red-500/20 px-3 py-2 text-sm font-medium text-red-100">
          Slot {props.numberOf(problem.clashWith)} se takra raha hai ({problem.clashAt}).
        </p>
      )}
      {problem?.outside && problem.clashWith == null && (
        <p className="rounded-lg bg-orange-500/15 px-3 py-2 text-sm text-orange-100">
          Planned time se bahar hai. Chalega, bas dhyan rakhna.
        </p>
      )}
      <div className="flex flex-wrap gap-1.5" role="group" aria-label="Din">
        <button
          type="button"
          aria-pressed={everyDay}
          onClick={() => props.onChange({ days: EVERY_DAY })}
          className="min-h-10 rounded-lg bg-slate-900 px-3 text-sm aria-[pressed=true]:bg-sky-600 aria-[pressed=true]:text-white"
        >
          Roz
        </button>
        {DAYS.map((name, day) => (
          <button
            key={name}
            type="button"
            aria-pressed={!everyDay && slot.days.includes(day)}
            onClick={() => toggleDay(day)}
            className="min-h-10 rounded-lg bg-slate-900 px-2.5 text-sm aria-[pressed=true]:bg-sky-600 aria-[pressed=true]:text-white"
          >
            {name}
          </button>
        ))}
      </div>
    </fieldset>
  );
}

function Status({ schedule, on }: { schedule: Schedule; on: boolean | null }) {
  if (!schedule.enabled) {
    return <p role="status" className={PANEL}>Schedule save hai, par band hai.</p>;
  }
  const { current, next } = schedule;
  let line: string;
  if (current && schedule.handled && !on) {
    line = `Is slot ko haath se band kiya. Agla ON: ${when(next)}`;
  } else if (current) {
    line = `Abhi ON slot, ${formatTime(current.end)} par OFF`;
  } else {
    line = `Agla ON: ${when(next)}`;
  }
  return (
    <div role="status" className="rounded-2xl bg-emerald-800 p-4">
      <p className="font-semibold">Schedule chalu hai</p>
      <p className="text-xl font-bold">{line}</p>
      {schedule.error && <p className="mt-1 text-sm text-amber-200">Pichhla slot: {schedule.error}</p>}
    </div>
  );
}

/** Today's ON times on a 24-hour bar, so overlaps and gaps are easy to see. */
function DayBar({ slots, ranges, origin }: { slots: Slot[]; ranges: PlannedRange[]; origin: number }) {
  const today = (new Date().getDay() + 6) % 7; // Monday = 0, like the engine
  const yesterday = (today + 6) % 7;
  const parts: { from: number; to: number }[] = [];
  for (const slot of slots) {
    const start = toMinutes(slot.start);
    const end = start + length(slot);
    if (slot.days.includes(today)) parts.push({ from: start, to: Math.min(end, 1440) });
    if (slot.days.includes(yesterday) && end > 1440) parts.push({ from: 0, to: end - 1440 });
  }
  return (
    <section className={PANEL} aria-label="Aaj ka schedule">
      <h2 className="text-sm font-medium">
        Aaj aise chalega{origin ? ` (${clock(origin)} se shuru)` : ""}
      </h2>
      {/* Sun and moon above the sky, so they never cover the colours. */}
      <div className="relative mt-3 h-6" aria-hidden>
        {SKY_ICONS.map(({ at, Icon, color }) => (
          <Icon
            key={at}
            className={`absolute size-5 -translate-x-1/2 ${color}`}
            style={{ left: `${(at / 24) * 100}%` }}
          />
        ))}
      </div>
      <div className="h-8 rounded-t-lg" style={{ background: SKY }} aria-hidden />
      <div className="relative h-4 overflow-hidden rounded-b-lg bg-slate-700" aria-hidden>
        {parts.map((p, i) => (
          <span
            key={i}
            className="absolute inset-y-0 bg-emerald-500"
            style={{ left: `${(p.from / 1440) * 100}%`, width: `${((p.to - p.from) / 1440) * 100}%` }}
          />
        ))}
      </div>
      {ranges.some((r) => r.enabled) && (
        <div className="relative mt-1 h-2" aria-hidden>
          {rangeParts(ranges).map((p, i) => (
            <span
              key={i}
              className="absolute inset-y-0 rounded-full bg-sky-300/70"
              style={{ left: `${(p.from / 1440) * 100}%`, width: `${((p.to - p.from) / 1440) * 100}%` }}
            />
          ))}
        </div>
      )}
      <div className="mt-1 flex justify-between text-xs text-slate-300 tabular-nums">
        <span>00</span>
        <span>06</span>
        <span>12</span>
        <span>18</span>
        <span>24</span>
      </div>
      {ranges.some((r) => r.enabled) && (
        <p className="mt-2 flex items-center gap-2 text-xs text-slate-300">
          <span className="inline-block h-2 w-6 rounded-full bg-sky-300/70" aria-hidden />
          Planned time
        </p>
      )}
      <ol className="mt-3 space-y-1 text-sm tabular-nums">
        {timeline(parts, origin).map((row) => (
          <li key={row.from} className="flex items-center gap-2 rounded-lg px-3 py-1.5 odd:bg-slate-900/50">
            <TimeOfDay minutes={row.from % 1440} />
            <span className="min-w-0 flex-1">
              {clock(row.from % 1440)} se {origin === 0 && row.to === 1440 ? "24:00" : clock(row.to % 1440)} tak
            </span>
            <span className="text-slate-300">{formatDuration((row.to - row.from) * 60)}</span>
            <strong className={`w-9 text-right ${row.on ? "text-emerald-300" : "text-slate-300"}`}>
              {row.on ? "ON" : "OFF"}
            </strong>
          </li>
        ))}
      </ol>
    </section>
  );
}

/** Sky colours through the day: night, a reddish-yellow sunrise, clear noon, sunset, night. */
const SKY_STOPS: [string, number][] = [
  ["#0b1533", 0],
  ["#13235a", 4],
  ["#b4456b", 5.5],
  ["#f97316", 6],
  ["#fcd34d", 7],
  ["#bae6fd", 9],
  ["#38bdf8", 12],
  ["#bae6fd", 15],
  ["#fcd34d", 17],
  ["#ef4444", 18.3],
  ["#6d2a6b", 19],
  ["#13235a", 20],
  ["#0b1533", 24],
];
const SKY = `linear-gradient(to right, ${SKY_STOPS.map(
  ([color, hour]) => `${color} ${(hour / 24) * 100}%`,
).join(", ")})`;

const SKY_ICONS = [
  { at: 1.5, Icon: Moon, color: "text-slate-200" },
  { at: 6, Icon: Sunrise, color: "text-orange-300" },
  { at: 12, Icon: Sun, color: "text-yellow-300" },
  { at: 18, Icon: Sunset, color: "text-red-400" },
  { at: 22.5, Icon: Moon, color: "text-slate-200" },
];

/** Moon, sunrise, sun or sunset for a time of day, given in minutes from midnight. */
function TimeOfDay({ minutes }: { minutes: number }) {
  const hour = (minutes % 1440) / 60;
  const [Icon, color, label] =
    hour >= 5 && hour < 8
      ? [Sunrise, "text-orange-300", "subah"]
      : hour >= 8 && hour < 16
        ? [Sun, "text-yellow-300", "din"]
        : hour >= 16 && hour < 19
          ? [Sunset, "text-red-400", "shaam"]
          : [Moon, "text-slate-200", "raat"];
  return <Icon className={`size-4 shrink-0 ${color}`} aria-label={label} role="img" />;
}

/**
 * One full day as ON and OFF stretches, starting where the owner's day starts (origin, minutes from
 * midnight), so a night schedule reads 21:00 ... 07:00 and ends with the long OFF until 21:00 again.
 * Row minutes run from origin to origin + 1440.
 */
function timeline(parts: { from: number; to: number }[], origin = 0) {
  const on = Array<boolean>(1440).fill(false);
  for (const p of parts) on.fill(true, p.from, p.to);
  const rows: { from: number; to: number; on: boolean }[] = [];
  for (let m = origin; m < origin + 1440; m++) {
    const state = on[m % 1440];
    const last = rows[rows.length - 1];
    if (last && last.on === state) last.to = m + 1;
    else rows.push({ from: m, to: m + 1, on: state });
  }
  return rows;
}

/** The OFF time between a slot and the next one; after the last slot, until the first one again. */
function Gap({ slots, index, origin }: { slots: Slot[]; index: number; origin: number }) {
  const current = slots[index];
  const last = index === slots.length - 1;
  const next = slots[last ? 0 : index + 1];
  if (!length(current) || !validTime(next.start)) return null;
  // Slots on different days: the clock gap between them is not a real OFF time, so say nothing.
  if (current.days.join() !== next.days.join()) return null;
  const rel = (t: string) => (toMinutes(t) - origin + 1440) % 1440;
  const end = rel(current.start) + length(current);
  const start = rel(next.start) + (last ? 1440 : 0);
  const gap = start - end;
  if (gap < 0) return null; // an overlap: the slot is already marked red
  const from = clock(toMinutes(current.end));
  const to = clock(toMinutes(next.start));
  return (
    <p
      className="mx-auto flex w-fit max-w-full flex-wrap items-center justify-center gap-x-2 rounded-full border-2 border-yellow-400/80 bg-yellow-400/10 px-4 py-1.5 text-center text-sm text-yellow-100 tabular-nums"
      aria-label={gap ? `OFF ${formatDuration(gap * 60)}` : "Beech mein OFF nahi"}
    >
      {gap === 0 ? (
        "Beech mein OFF nahi, seedha agla slot"
      ) : (
        <>
          <strong>OFF {formatDuration(gap * 60)}</strong>
          <span>
            {from} se {to} tak{last && slots.length > 1 ? ", phir Slot 1" : ""}
          </span>
        </>
      )}
    </p>
  );
}

function clock(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, "0")}:${String(minutes % 60).padStart(2, "0")}`;
}

function when(window: { start: string } | null): string {
  if (!window) return "koi slot nahi";
  const start = new Date(window.start);
  const today = new Date();
  const tomorrow = new Date(today.getTime() + 86_400_000);
  const day =
    start.toDateString() === today.toDateString()
      ? "Aaj"
      : start.toDateString() === tomorrow.toDateString()
        ? "Kal"
        : DAYS[(start.getDay() + 6) % 7];
  return `${day} ${formatTime(window.start)}`;
}

function toMinutes(hhmm: string): number {
  const [h, m] = hhmm.split(":").map(Number);
  return h * 60 + m;
}

function length(slot: { start: string; end: string }): number {
  if (!slot.start || !slot.end || slot.start === slot.end) return 0;
  return (toMinutes(slot.end) - toMinutes(slot.start) + 1440) % 1440;
}

/** Up to two stretches of the day the slots are meant to fit in. A guide only: nothing is switched by it. */
function PlannedTimes(props: { ranges: PlannedRange[]; clash: boolean; onChange: (ranges: PlannedRange[]) => void }) {
  const { ranges, clash, onChange } = props;
  const set = (index: number, part: Partial<PlannedRange>) =>
    onChange(ranges.map((r, i) => (i === index ? { ...r, ...part } : r)));

  function add() {
    if (!ranges.length) return onChange([{ start: "21:00", end: "07:00", enabled: true }]);
    // Right after the first one, so the two never start out overlapping.
    const start = ranges[0].end;
    onChange([...ranges, { start, end: clock((toMinutes(start) + 120) % 1440), enabled: true }]);
  }

  return (
    <section
      aria-label="Planned time"
      className={`${PANEL} space-y-3 ${clash ? "border-2 border-red-500!" : ""}`}
    >
      <div>
        <h2 className="font-medium">Planned time (zaroori nahi)</h2>
        <p className="text-sm text-slate-300">
          Slot kis time ke beech banane hain, jaise raat 21:00 se subah 07:00. Isse bahar wala slot
          narangi dikhega. Ye sirf madad ke liye hai, switch par iska koi asar nahi.
        </p>
      </div>
      {ranges.map((range, i) => {
        const minutes = length(range);
        return (
          <div key={i} className={`space-y-2 rounded-xl bg-slate-900/60 p-3 ${range.enabled ? "" : "opacity-60"}`}>
            <div className="flex items-end gap-2">
              <label className="block min-w-0 flex-1 space-y-1">
                <span className="text-xs font-medium">Kab se</span>
                <input
                  type="time"
                  required
                  value={range.start}
                  onChange={(e) => set(i, { start: e.target.value })}
                  className={INPUT}
                />
              </label>
              <label className="block min-w-0 flex-1 space-y-1">
                <span className="text-xs font-medium">Kab tak</span>
                <input
                  type="time"
                  required
                  value={range.end}
                  onChange={(e) => set(i, { end: e.target.value })}
                  className={INPUT}
                />
              </label>
            </div>
            <div className="flex items-center justify-between gap-2">
              <span className="text-sm text-slate-300 tabular-nums">
                {minutes > 0 ? `${formatDuration(minutes * 60)} ka time` : "Shuru aur khatam alag rakho"}
              </span>
              <span className="flex items-center gap-2">
                <button
                  type="button"
                  role="switch"
                  aria-checked={range.enabled}
                  aria-label={`Planned time ${i + 1} chalu`}
                  onClick={() => set(i, { enabled: !range.enabled })}
                  className={`flex h-7 w-12 items-center rounded-full p-1 transition-colors ${range.enabled ? "bg-sky-500" : "bg-slate-600"}`}
                >
                  <span
                    className={`size-5 rounded-full bg-white transition-transform ${range.enabled ? "translate-x-5" : ""}`}
                  />
                </button>
                <button
                  type="button"
                  aria-label={`Planned time ${i + 1} hatao`}
                  onClick={() => onChange(ranges.filter((_, k) => k !== i))}
                  className="grid size-10 place-items-center rounded-lg hover:bg-slate-700"
                >
                  <Trash2 className="size-4" aria-hidden />
                </button>
              </span>
            </div>
          </div>
        );
      })}
      {clash && (
        <p className="rounded-lg bg-red-500/20 px-3 py-2 text-sm font-medium text-red-100">
          Dono planned time ek-doosre par chadh rahe hain.
        </p>
      )}
      {ranges.length < MAX_RANGES && (
        <button
          type="button"
          onClick={add}
          className="flex min-h-11 w-full items-center justify-center gap-2 rounded-xl border border-dashed border-slate-500 text-sm font-medium hover:bg-slate-800"
        >
          <Plus className="size-4" aria-hidden />
          {ranges.length ? "Doosra planned time jodo" : "Planned time jodo"}
        </button>
      )}
    </section>
  );
}

const validTime = (hhmm: string) => /^\d\d:\d\d$/.test(hhmm);

/**
 * Slots in the order the owner's day runs, not the clock's: with a planned time of 21:00-07:00,
 * 00:30 comes after 23:00. Without one, the day starts after the longest OFF stretch.
 */
function inDayOrder<T extends Slot>(slots: T[], ranges: PlannedRange[]): T[] {
  const origin = dayStart(slots, ranges);
  const key = (t: string) => (validTime(t) ? (toMinutes(t) - origin + 1440) % 1440 : 9999);
  return [...slots].sort((a, b) => key(a.start) - key(b.start) || key(a.end) - key(b.end));
}

/** Minute of the day the owner's day starts at: the first planned time, else the end of the longest OFF gap. */
function dayStart(slots: Slot[], ranges: PlannedRange[]): number {
  const planned = ranges.find((r) => r.enabled && validTime(r.start) && length(r) > 0);
  if (planned) return toMinutes(planned.start);
  const on = Array<boolean>(1440).fill(false);
  for (const s of slots) for (let m = 0; m < length(s); m++) on[(toMinutes(s.start) + m) % 1440] = true;
  const firstOn = on.indexOf(true);
  if (firstOn < 0 || !on.includes(false)) return 0;
  // Walk once round the clock from an ON minute, so a gap across midnight counts as one.
  let best = 0;
  let bestEnd = 0;
  let gap = 0;
  for (let i = 1; i <= 1440; i++) {
    const m = (firstOn + i) % 1440;
    if (!on[m]) gap++;
    else {
      if (gap > best) [best, bestEnd] = [gap, m];
      gap = 0;
    }
  }
  return bestEnd;
}

/** Minutes of the day (0-1439) covered by the planned ranges that are switched on; null if none are. */
function allowedMinutes(ranges: PlannedRange[]): Set<number> | null {
  const on = ranges.filter((r) => r.enabled && length(r) > 0);
  if (!on.length) return null;
  const minutes = new Set<number>();
  for (const r of on) for (let m = 0; m < length(r); m++) minutes.add((toMinutes(r.start) + m) % 1440);
  return minutes;
}

function rangesOverlap(ranges: PlannedRange[]): boolean {
  if (ranges.length < 2) return false;
  const [a, b] = ranges.map((r) => {
    const set = new Set<number>();
    for (let m = 0; m < length(r); m++) set.add((toMinutes(r.start) + m) % 1440);
    return set;
  });
  return [...a].some((m) => b.has(m));
}

/** Enabled planned ranges as pieces of one day, split at midnight. */
function rangeParts(ranges: PlannedRange[]) {
  const parts: { from: number; to: number }[] = [];
  for (const r of ranges) {
    if (!r.enabled || !length(r)) continue;
    const from = toMinutes(r.start);
    const to = from + length(r);
    parts.push({ from, to: Math.min(to, 1440) });
    if (to > 1440) parts.push({ from: 0, to: to - 1440 });
  }
  return parts;
}

/** Clashes and planned-time misses for each slot. Older slots claim their minutes first. */
function findProblems(slots: Row[], ranges: PlannedRange[]): Map<number, Problem> {
  const owner = new Map<number, number>(); // minute of the week -> id of the slot there
  const allowed = allowedMinutes(ranges);
  const result = new Map<number, Problem>();
  for (const slot of [...slots].sort((a, b) => a.id - b.id)) {
    const minutes = length(slot);
    if (!minutes) continue;
    const start = toMinutes(slot.start);
    let clashWith: number | null = null;
    let clashAt: string | null = null;
    for (const day of slot.days) {
      for (let m = 0; m < minutes; m++) {
        const at = (day * 1440 + start + m) % (7 * 1440);
        const taken = owner.get(at);
        if (taken === undefined) owner.set(at, slot.id);
        else if (clashWith === null) {
          clashWith = taken;
          clashAt = `${clock((start + m) % 1440)} se`;
        }
      }
    }
    let outside = false;
    if (allowed) for (let m = 0; m < minutes && !outside; m++) outside = !allowed.has((start + m) % 1440);
    result.set(slot.id, { clashWith, clashAt, outside });
  }
  return result;
}

/** A free hour for a new slot: inside the planned time if there is one, else after the last slot. */
function freeHour(slots: Slot[], ranges: PlannedRange[]): { start: string; end: string } {
  const taken = new Set<number>();
  for (const s of slots) for (let m = 0; m < length(s); m++) taken.add((toMinutes(s.start) + m) % 1440);
  const allowed = allowedMinutes(ranges);
  const firstRange = ranges.find((r) => r.enabled && length(r) > 0);
  const last = inDayOrder(slots, ranges).at(-1);
  const origin = firstRange
    ? toMinutes(firstRange.start)
    : last && validTime(last.end)
      ? toMinutes(last.end)
      : 21 * 60;
  const fits = (from: number) => {
    for (let m = 0; m < 60; m++) {
      const at = (from + m) % 1440;
      if (taken.has(at) || (allowed && !allowed.has(at))) return false;
    }
    return true;
  };
  for (let step = 0; step < 1440; step += 15) {
    const from = (origin + step) % 1440;
    if (fits(from)) return { start: clock(from), end: clock((from + 60) % 1440) };
  }
  return { start: clock(origin), end: clock((origin + 60) % 1440) };
}
