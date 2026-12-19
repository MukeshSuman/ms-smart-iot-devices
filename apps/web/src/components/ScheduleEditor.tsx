"use client";

import { CalendarClock, Moon, Plus, Square, Sun, Sunrise, Sunset, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { call } from "@/lib/api";
import { formatDuration, formatTime } from "@/lib/format";
import type { Channel, HomeData, Schedule, Slot } from "@/lib/types";
import { Alert, INPUT, PANEL, PRIMARY } from "./ui";

const DAYS = ["Som", "Mangal", "Budh", "Guru", "Shukra", "Shani", "Ravi"]; // Monday = 0
const EVERY_DAY = [0, 1, 2, 3, 4, 5, 6];
const MAX_SLOTS = 12;

export function ScheduleEditor({ initial }: { initial: Channel }) {
  const [channel, setChannel] = useState(initial);
  const [slots, setSlots] = useState<Slot[]>(
    initial.schedule?.slots ?? [{ start: "21:00", end: "23:00", days: EVERY_DAY }],
  );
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
    const result = await call<{ id: number }>("/api/engine/schedules", "POST", {
      channel_id: channel.id,
      slots,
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

  const change = (index: number, part: Partial<Slot>) =>
    setSlots((all) => all.map((s, i) => (i === index ? { ...s, ...part } : s)));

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
            {slots.map((slot, i) => (
              <SlotRow
                key={i}
                slot={slot}
                number={i + 1}
                onChange={(part) => change(i, part)}
                onRemove={
                  slots.length > 1 ? () => setSlots((all) => all.filter((_, k) => k !== i)) : undefined
                }
              />
            ))}
            {slots.length < MAX_SLOTS && (
              <button
                type="button"
                onClick={() =>
                  setSlots((all) => [...all, { start: "05:00", end: "06:00", days: EVERY_DAY }])
                }
                className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl border border-dashed border-slate-500 font-medium hover:bg-slate-800"
              >
                <Plus className="size-5" aria-hidden />
                Aur ek ON slot jodo
              </button>
            )}
            <DayBar slots={slots} />
            <button type="submit" disabled={busy} className={`${PRIMARY} w-full`}>
              <CalendarClock className="size-5" aria-hidden />
              {busy ? "Save ho raha hai…" : schedule?.enabled ? "Badlav save karo" : "Save karke chalu karo"}
            </button>
          </form>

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
        Haath se badalne par schedule sirf abhi wala slot chhod deta hai. Agla slot apne time par chalega.
      </p>
    </section>
  );
}

function SlotRow(props: {
  slot: Slot;
  number: number;
  onChange: (part: Partial<Slot>) => void;
  onRemove?: () => void;
}) {
  const { slot } = props;
  const minutes = length(slot);
  const crosses = toMinutes(slot.end) <= toMinutes(slot.start);
  const everyDay = slot.days.length === 7;

  function toggleDay(day: number) {
    const days = slot.days.includes(day) ? slot.days.filter((d) => d !== day) : [...slot.days, day];
    props.onChange({ days: days.sort() });
  }

  return (
    <fieldset className={`${PANEL} min-w-0 space-y-3`}>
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
function DayBar({ slots }: { slots: Slot[] }) {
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
      <h2 className="text-sm font-medium">Aaj aise chalega</h2>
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
      <div className="mt-1 flex justify-between text-xs text-slate-300 tabular-nums">
        <span>00</span>
        <span>06</span>
        <span>12</span>
        <span>18</span>
        <span>24</span>
      </div>
      <ol className="mt-3 space-y-1 text-sm tabular-nums">
        {timeline(parts).map((row) => (
          <li key={row.from} className="flex justify-between rounded-lg px-3 py-1.5 odd:bg-slate-900/50">
            <span className="flex items-center gap-2">
              <TimeOfDay minutes={row.from} />
              {clock(row.from)} se {clock(row.to)} tak
            </span>
            <strong className={row.on ? "text-emerald-300" : "text-slate-300"}>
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

/** The whole day as ON and OFF stretches, from 00:00 to 24:00. */
function timeline(parts: { from: number; to: number }[]) {
  const on = Array<boolean>(1440).fill(false);
  for (const p of parts) on.fill(true, p.from, p.to);
  const rows: { from: number; to: number; on: boolean }[] = [];
  for (let m = 0; m < 1440; m++) {
    const last = rows[rows.length - 1];
    if (last && last.on === on[m]) last.to = m + 1;
    else rows.push({ from: m, to: m + 1, on: on[m] });
  }
  return rows;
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

function length(slot: Slot): number {
  if (!slot.start || !slot.end || slot.start === slot.end) return 0;
  return (toMinutes(slot.end) - toMinutes(slot.start) + 1440) % 1440;
}
