import { CalendarClock, History, LoaderCircle, Repeat, Timer } from "lucide-react";
import Link from "next/link";
import { applianceFor } from "@/lib/appliances";
import { formatCountdown, formatDuration, formatTime } from "@/lib/format";
import type { Channel } from "@/lib/types";

type Props = {
  channel: Channel;
  elapsed: number;
  online: boolean;
  /** Requested state while a command is running, else null. */
  pendingOn: boolean | null;
  disabled: boolean;
  onTap: () => void;
  onTimer: () => void;
};

const SMALL =
  "flex min-h-13 flex-1 flex-col items-center justify-center gap-0.5 rounded-xl bg-black/25 text-xs font-medium hover:bg-black/40 disabled:opacity-50";

// One meaning per colour: green is ON, grey is OFF, amber outline is "cannot be seen".
const LOOK = {
  on: "border-emerald-400 bg-linear-to-br from-emerald-700 to-green-700",
  off: "border-slate-700 bg-slate-800",
  lost: "border-dashed border-amber-400/70 bg-slate-800",
  // A heater that was switched OFF moments ago may still be hot.
  hot: "border-red-500 bg-red-950/70",
};

export function ChannelCard(props: Props) {
  const { channel, elapsed, online, pendingOn, disabled, onTap, onTimer } = props;
  const { icon: Icon, tint } = applianceFor(channel.appliance_type);
  const seen = online && channel.on !== null;
  const on = seen && channel.on === true;
  const busy = pendingOn !== null;
  const rest = seen ? Math.max(0, channel.rest_seconds - elapsed) : 0;
  const cool = seen && !on ? Math.max(0, channel.cool_seconds - elapsed) : 0;
  const hot = rest > 0 || cool > 0;
  const blocked = disabled || !channel.enabled || !seen || rest > 0;

  return (
    <article
      className={`flex flex-col gap-2 rounded-3xl border-2 p-2 transition-colors ${LOOK[!seen ? "lost" : on ? "on" : hot ? "hot" : "off"]}`}
    >
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={channel.name}
        aria-busy={busy}
        disabled={blocked}
        onClick={onTap}
        className="flex min-h-44 flex-col justify-between rounded-2xl p-2 text-left disabled:cursor-not-allowed"
      >
        <span className="flex w-full items-start justify-between">
          <span className={`grid size-12 place-items-center rounded-2xl bg-black/30 ${tint}`}>
            {busy ? (
              <LoaderCircle className="icon-spin size-6" aria-hidden />
            ) : (
              <Icon
                className={`size-6 ${on && channel.appliance_type === "fan" ? "icon-spin" : ""}`}
                aria-hidden
              />
            )}
          </span>
          {seen && <Toggle on={busy ? pendingOn : on} />}
        </span>
        <span className="block w-full">
          <span className="block truncate font-semibold">{channel.name}</span>
          <span className={`block text-3xl font-extrabold ${seen ? "" : "text-amber-200"}`}>
            {seen ? (on ? "ON" : "OFF") : "Offline"}
          </span>
          <span
            className={`block min-h-10 text-sm tabular-nums ${on ? "text-white" : hot ? "font-medium text-red-200" : "text-slate-300"}`}
          >
            {hot ? warning(channel, elapsed, rest) : detail(channel, elapsed, seen, rest)}
          </span>
        </span>
      </button>
      <div className="grid grid-cols-2 gap-1.5">
        <button type="button" disabled={blocked} onClick={onTimer} className={SMALL}>
          <Timer className="size-4" aria-hidden />
          Timer
        </button>
        <Link
          href={`/switch/${channel.id}/cycle`}
          prefetch={false}
          className={`${SMALL} ${channel.rule?.status === "running" ? "ring-2 ring-white" : ""}`}
        >
          <Repeat className="size-4" aria-hidden />
          Cycle
        </Link>
        <Link
          href={`/switch/${channel.id}/schedule`}
          prefetch={false}
          className={`${SMALL} ${channel.schedule?.enabled ? "ring-2 ring-white" : ""}`}
        >
          <CalendarClock className="size-4" aria-hidden />
          Schedule
        </Link>
        <Link href={`/switch/${channel.id}`} prefetch={false} className={SMALL}>
          <History className="size-4" aria-hidden />
          Log
        </Link>
      </div>
    </article>
  );
}

/** Heater switched OFF moments ago: ON is locked for the first minute, then only warned about. */
function warning(channel: Channel, elapsed: number, rest: number): string {
  const ago = formatDuration((channel.state_seconds ?? 0) + elapsed);
  if (rest > 0) return `⚠ Abhi OFF hua. ${formatCountdown(rest)} baad ON kar sakte ho`;
  return `⚠ ${ago} pehle OFF hua, abhi garam ho sakta hai`;
}

function detail(channel: Channel, elapsed: number, seen: boolean, rest: number): string {
  if (!seen) {
    return channel.on === null ? "" : `Aakhri baar ${channel.on ? "ON" : "OFF"} tha`;
  }
  const left = Math.max(0, channel.seconds_left - elapsed);
  if (channel.rule?.status === "running" && rest === 0 && left === 0) {
    const next = Math.max(0, channel.rule.step_seconds_left - elapsed);
    return `Cycle: ${formatCountdown(next)} baad ${channel.on ? "OFF" : "ON"}`;
  }
  if (rest > 0) return `Rest: ${formatCountdown(rest)} baad ON hoga`;
  const schedule = channel.schedule;
  if (schedule?.enabled) {
    if (schedule.current && channel.on) return `Schedule: ${formatTime(schedule.current.end)} par OFF`;
    if (schedule.next) return `Schedule: ${formatTime(schedule.next.start)} par ON`;
  }
  if (left > 0) return `${channel.rule?.status === "running" ? "Cycle: " : ""}${formatCountdown(left)} baad khud ${channel.on ? "OFF" : "ON"}`;
  if (!channel.on && channel.auto_off_minutes) return `Auto OFF: ${channel.auto_off_minutes} min`;
  if (channel.state_seconds === null) return "";
  return `${formatDuration(channel.state_seconds + elapsed)} se`;
}

function Toggle({ on }: { on: boolean }) {
  return (
    <span
      aria-hidden
      className={`flex h-8 w-14 items-center rounded-full p-1 transition-colors ${on ? "bg-white" : "bg-slate-600"}`}
    >
      <span
        className={`size-6 rounded-full transition-transform ${on ? "translate-x-6 bg-emerald-600" : "bg-slate-300"}`}
      />
    </span>
  );
}
