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

// Every small button is the same box: fixed height, icon over label, one line of text.
const SMALL =
  "flex h-11 min-w-0 flex-col items-center justify-center gap-1 rounded-xl bg-black/25 text-[11px] leading-none font-medium transition hover:bg-black/40 active:scale-95 disabled:opacity-50 sm:h-12 sm:text-xs";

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
      className={`flex flex-col gap-1.5 rounded-3xl border-2 p-1.5 transition-colors sm:gap-2 sm:p-2 ${LOOK[!seen ? "lost" : on ? "on" : hot ? "hot" : "off"]}`}
    >
      <button
        type="button"
        role="switch"
        aria-checked={on}
        aria-label={channel.name}
        aria-busy={busy}
        disabled={blocked}
        onClick={onTap}
        className="flex min-h-30 flex-col justify-between gap-2 rounded-2xl p-1.5 text-left transition active:scale-[0.98] disabled:cursor-not-allowed sm:min-h-40 sm:p-2"
      >
        <span className="flex w-full items-start justify-between gap-2">
          <span className={`grid size-9 shrink-0 place-items-center rounded-xl bg-black/30 sm:size-12 sm:rounded-2xl ${tint}`}>
            {busy ? (
              <LoaderCircle className="icon-spin size-5 sm:size-6" aria-hidden />
            ) : (
              <Icon
                className={`size-5 sm:size-6 ${on && channel.appliance_type === "fan" ? "icon-spin" : ""}`}
                aria-hidden
              />
            )}
          </span>
          {/* State sits on the right, under its toggle, so the eye reads "switch → ON/OFF" in one place. */}
          <span className="flex flex-col items-end gap-1">
            {seen && <Toggle on={busy ? pendingOn : on} />}
            <span
              className={`text-xl leading-none font-extrabold tracking-tight sm:text-2xl ${seen ? "" : "text-base text-amber-200 sm:text-lg"}`}
            >
              {seen ? ((busy ? pendingOn : on) ? "ON" : "OFF") : "Offline"}
            </span>
          </span>
        </span>
        <span className="block w-full">
          <span className="block truncate text-sm font-semibold sm:text-base">{channel.name}</span>
          <span
            className={`block min-h-8 text-xs leading-snug tabular-nums sm:min-h-10 sm:text-sm ${on ? "text-white/90" : hot ? "font-medium text-red-200" : "text-slate-300"}`}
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
          className={`${SMALL} ${channel.rule?.status === "running" ? "bg-white/15 ring-2 ring-inset ring-white/80" : ""}`}
        >
          <Repeat className="size-4" aria-hidden />
          Cycle
        </Link>
        <Link
          href={`/switch/${channel.id}/schedule`}
          prefetch={false}
          className={`${SMALL} ${channel.schedule?.enabled ? "bg-white/15 ring-2 ring-inset ring-white/80" : ""}`}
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
    const next = schedule.next ? formatTime(schedule.next.start) : null;
    if (schedule.current && channel.on) return `Schedule: ${formatTime(schedule.current.end)} par OFF`;
    // Switched by hand: the schedule waits for its next slot.
    if (schedule.current) return next ? `Haath se OFF. Schedule ${next} se` : "Haath se OFF";
    // Switched ON by hand before a slot: the engine joins it to that slot, so it ends with the slot.
    const endsWithNext =
      schedule.next && Math.abs(Date.now() + left * 1000 - new Date(schedule.next.end).getTime()) < 90_000;
    if (channel.on && left > 0 && endsWithNext) return `Slot ke saath ${formatTime(schedule.next!.end)} par OFF`;
    if (channel.on && left > 0) return `Haath se ON, ${formatCountdown(left)} baad OFF`;
    if (channel.on) return next ? `Haath se ON. Schedule ${next} se` : "Haath se ON";
    if (next) return `Schedule: ${next} par ON`;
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
      className={`flex h-6 w-11 items-center rounded-full p-0.5 transition-colors sm:h-8 sm:w-14 sm:p-1 ${on ? "bg-white" : "bg-slate-600"}`}
    >
      <span
        className={`size-5 rounded-full transition-transform sm:size-6 ${on ? "translate-x-5 bg-emerald-600 sm:translate-x-6" : "bg-slate-300"}`}
      />
    </span>
  );
}
