import Link from "next/link";
import { loadEvents } from "@/lib/engine";
import { dayLabel, formatTime, sourceLabel } from "@/lib/format";
import type { EngineEvent } from "@/lib/types";

const ACTIONS: Record<string, string> = {
  on: "ON",
  off: "OFF",
  countdown: "Safety timer laga",
  forced_safe: "Safety ne band kiya",
  settings: "Setting badli",
  online: "Device online",
  offline: "Device offline",
  device_added: "Device joda",
  device_updated: "Connection badla",
};

// Chip text and colour per action. Failures always use the red chip instead.
const CHIPS: Record<string, [string, string]> = {
  on: ["ON", "bg-emerald-600 text-white"],
  off: ["OFF", "bg-slate-600 text-slate-100"],
  countdown: ["Timer", "bg-sky-700 text-sky-50"],
  forced_safe: ["Safety", "bg-amber-500 text-slate-950"],
  online: ["Online", "bg-emerald-900 text-emerald-100"],
  offline: ["Offline", "bg-amber-900 text-amber-100"],
};
const OTHER_CHIP: [string, string] = ["Info", "bg-slate-700 text-slate-200"];

type Filter = "all" | "errors";

export default async function Logs({ searchParams }: { searchParams: Promise<{ only?: string }> }) {
  const filter: Filter = (await searchParams).only === "errors" ? "errors" : "all";
  const events = await loadEvents();
  if (!events) return <p role="alert">Engine offline hai, logs nahi mil rahe.</p>;

  const shown = filter === "errors" ? events.filter((e) => !e.ok) : events;
  const failed = events.filter((e) => !e.ok).length;

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-xl font-semibold">Logs</h1>
        <nav aria-label="Filter" className="flex gap-1 rounded-xl bg-slate-800 p-1 text-sm">
          <FilterLink href="/logs" active={filter === "all"}>
            Sab
          </FilterLink>
          <FilterLink href="/logs?only=errors" active={filter === "errors"}>
            Galtiyan{failed ? ` (${failed})` : ""}
          </FilterLink>
        </nav>
      </div>

      {!shown.length ? (
        <p className="text-slate-300">
          {filter === "errors" ? "Koi galti nahi hui. 👍" : "Abhi koi event nahi hai. Home se koi switch chala ke dekho."}
        </p>
      ) : (
        groupByDay(shown).map(([day, list]) => (
          <section key={day} aria-label={day}>
            <h2 className="sticky top-0 z-10 bg-[#0b1220]/95 py-2 text-sm font-semibold text-slate-300 backdrop-blur">
              {day}
            </h2>
            <ul className="divide-y divide-slate-800 overflow-hidden rounded-2xl border border-slate-700/70 bg-slate-800/50">
              {list.map((event) => (
                <Row key={event.id} event={event} />
              ))}
            </ul>
          </section>
        ))
      )}
      <p className="text-center text-xs text-slate-400">Pichhle 100 events dikh rahe hain.</p>
    </div>
  );
}

function Row({ event }: { event: EngineEvent }) {
  const [chip, chipLook] = event.ok ? (CHIPS[event.action] ?? OTHER_CHIP) : ["Fail", "bg-red-600 text-white"];
  return (
    <li className="flex gap-3 px-3 py-3 sm:px-4">
      <span
        className={`mt-0.5 inline-flex h-6 min-w-14 shrink-0 items-center justify-center rounded-md px-2 text-xs font-bold ${chipLook}`}
      >
        {chip}
      </span>
      <div className="min-w-0 flex-1">
        <div className="flex items-baseline justify-between gap-2">
          <p className="min-w-0 font-medium break-words">
            {event.channel_name ?? event.details.device ?? "Device"}
            <span className="font-normal text-slate-300">: {describe(event)}</span>
          </p>
          <time dateTime={event.ts} className="shrink-0 text-xs tabular-nums text-slate-400">
            {formatTime(event.ts)}
          </time>
        </div>
        <p className="text-sm text-slate-400">{sourceLabel(event.source)}</p>
        {!event.ok && event.details.error && (
          <p className="mt-1 rounded-lg bg-red-500/15 px-2 py-1 text-sm text-red-200">{event.details.error}</p>
        )}
      </div>
    </li>
  );
}

function FilterLink({ href, active, children }: { href: string; active: boolean; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      aria-current={active ? "page" : undefined}
      className={`rounded-lg px-3 py-1.5 font-medium ${active ? "bg-sky-600 text-white" : "text-slate-300 hover:text-white"}`}
    >
      {children}
    </Link>
  );
}

function groupByDay(events: EngineEvent[]): [string, EngineEvent[]][] {
  const now = new Date();
  const groups = new Map<string, EngineEvent[]>();
  for (const event of events) {
    const key = dayLabel(event.ts, now);
    groups.set(key, [...(groups.get(key) ?? []), event]);
  }
  return [...groups];
}

function describe({ action, details }: EngineEvent): string {
  const label = ACTIONS[action] ?? action;
  if (action === "countdown") {
    return details.seconds ? `${label} (${Math.ceil(details.seconds / 60)} min)` : "Purana timer hataya";
  }
  return details.minutes ? `${label}, ${details.minutes} min` : label;
}
