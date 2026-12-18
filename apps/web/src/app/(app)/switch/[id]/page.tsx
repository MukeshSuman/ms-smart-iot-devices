import { notFound } from "next/navigation";
import { AutoOff } from "@/components/AutoOff";
import { PANEL } from "@/components/ui";
import { loadHistory } from "@/lib/engine";
import { formatDay, formatDuration, formatTime, formatWeekday } from "@/lib/format";

const SOURCES: Record<string, string> = {
  ui: "Dashboard se",
  timer: "Timer se",
  wall_switch: "Wall switch ya Smart Life app se",
  failsafe: "Safety ne kiya",
  first_seen: "Record yahan se shuru",
  offline: "Bijli, Wi-Fi ya server band tha",
  back_online: "Wapas online aane par",
};
const DAY_SECONDS = 24 * 60 * 60;

export default async function SwitchPage({ params }: { params: Promise<{ id: string }> }) {
  const history = await loadHistory(Number((await params).id) || 0);
  if (!history) notFound();
  const { channel, days, sessions } = history;
  const today = days[0];

  return (
    <div className="space-y-5">
      <h1 className="text-xl font-semibold">{channel.name}</h1>

      <div className="grid grid-cols-2 gap-3">
        <Stat label="Aaj ON" value={formatDuration(today.on_seconds)} />
        <Stat label="Aaj OFF" value={formatDuration(today.off_seconds)} />
      </div>

      {today.unknown_seconds > 0 && (
        <p className="text-sm text-amber-200">
          Aaj {formatDuration(today.unknown_seconds)} ka pata nahi: switch se contact nahi tha.
        </p>
      )}

      <AutoOff channel={channel} />

      <section className={`${PANEL} space-y-3`}>
        <h2 className="font-semibold">Pichhle 7 din: roz kitna ON raha</h2>
        <ul className="space-y-3">
          {days.map(({ day, on_seconds, off_seconds, unknown_seconds }) => {
            const recorded = on_seconds + off_seconds > 0;
            return (
              <li
                key={day}
                title={
                  recorded
                    ? `ON ${formatDuration(on_seconds)}, OFF ${formatDuration(off_seconds)}, pata nahi ${formatDuration(unknown_seconds)}`
                    : undefined
                }
                className="grid grid-cols-[4rem_1fr_5rem] items-center gap-3 text-sm"
              >
                <span className="text-slate-300">{formatWeekday(day)}</span>
                {/* Full width is 24 hours. */}
                <span className="h-3 rounded bg-[#338ced]/25">
                  <span
                    className="block h-full rounded bg-[#338ced]"
                    style={{ width: `${(on_seconds / DAY_SECONDS) * 100}%` }}
                  />
                </span>
                <span className="text-right tabular-nums">
                  {recorded ? formatDuration(on_seconds) : "No data"}
                </span>
              </li>
            );
          })}
        </ul>
      </section>

      <section className={`${PANEL} space-y-1`}>
        <h2 className="font-semibold">Kab ON, kab OFF</h2>
        <ul className="divide-y divide-slate-700">
          {sessions.map((s) => (
            <li key={`${s.start}-${s.on}`} className="flex items-center gap-3 py-3">
              <span
                className={`w-12 shrink-0 rounded-lg py-1 text-center text-sm font-semibold ${
                  s.on === null
                    ? "bg-amber-300 text-slate-900"
                    : s.on ? "bg-emerald-700 text-white" : "bg-slate-600 text-slate-100"
                }`}
              >
                {s.on === null ? "?" : s.on ? "ON" : "OFF"}
              </span>
              <span className="min-w-0 flex-1">
                <span className="block tabular-nums">
                  {formatDay(s.start)}, {formatTime(s.start)} – {s.end ? formatTime(s.end) : "abhi tak"}
                </span>
                <span className="block text-sm text-slate-300">
                  {s.source.startsWith("rule:schedule") ? "Schedule se" : s.source.startsWith("rule:") ? "Cycle se" : (SOURCES[s.source] ?? s.source)}
                </span>
              </span>
              <span className="shrink-0 font-semibold tabular-nums">{formatDuration(s.seconds)}</span>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div className={PANEL}>
      <p className="text-sm text-slate-300">{label}</p>
      <p className="text-3xl font-bold">{value}</p>
    </div>
  );
}
