import { loadEvents } from "@/lib/engine";
import { formatDay, formatTime } from "@/lib/format";
import type { EngineEvent } from "@/lib/types";

const ACTIONS: Record<string, string> = {
  on: "ON",
  off: "OFF",
  countdown: "Safety timer set",
  forced_safe: "Forced to safe state",
  settings: "Settings changed",
  online: "Device online",
  offline: "Device offline",
  device_added: "Device added",
  device_updated: "Connection updated",
};

export default async function Logs() {
  const events = await loadEvents();
  if (!events) return <p role="alert">Engine offline hai, logs nahi mil rahe.</p>;
  if (!events.length) return <p>Abhi koi event nahi hai. Home se koi switch chala ke dekho.</p>;

  return (
    <ul className="divide-y divide-slate-700">
      {events.map((event) => (
        <li key={event.id} className="py-3">
          <div className="flex justify-between gap-3">
            <span className="font-medium">
              {event.channel_name ?? event.details.device ?? "Device"}: {describe(event)}
            </span>
            <span className="shrink-0 text-sm tabular-nums text-slate-300">
              {formatDay(event.ts)}, {formatTime(event.ts)}
            </span>
          </div>
          <p className="text-sm text-slate-300">
            Source: {event.source.startsWith("rule:") ? "cycle" : event.source.replace("_", " ")}
          </p>
          {!event.ok && (
            <p className="text-sm text-red-300">
              Failed{event.details.error ? `: ${event.details.error}` : ""}
            </p>
          )}
        </li>
      ))}
    </ul>
  );
}

function describe({ action, details }: EngineEvent): string {
  const label = ACTIONS[action] ?? action;
  if (action === "countdown") {
    return details.seconds ? `${label} (${Math.ceil(details.seconds / 60)} min)` : "Old timer cancelled";
  }
  return details.minutes ? `${label} for ${details.minutes} min` : label;
}
