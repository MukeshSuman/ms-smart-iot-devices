const IST = "Asia/Kolkata";

const time = new Intl.DateTimeFormat("en-IN", { timeZone: IST, hour: "numeric", minute: "2-digit" });
const day = new Intl.DateTimeFormat("en-IN", { timeZone: IST, day: "numeric", month: "short" });
const weekday = new Intl.DateTimeFormat("en-IN", { timeZone: "UTC", weekday: "short", day: "numeric" });

export const formatTime = (iso: string) => time.format(new Date(iso));
export const formatDay = (iso: string) => day.format(new Date(iso));
/** For plain dates such as 2026-12-17, which have no timezone. */
export const formatWeekday = (date: string) => weekday.format(new Date(`${date}T00:00:00Z`));

export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${seconds}s`;
  const days = Math.floor(seconds / 86400);
  const hours = Math.floor((seconds % 86400) / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  // Past a day, minutes are noise: "1d 15h" reads faster than "39h 30m".
  if (days) return hours ? `${days}d ${hours}h` : `${days}d`;
  if (hours) return minutes ? `${hours}h ${minutes}m` : `${hours}h`;
  return `${minutes}m`;
}

export function formatCountdown(seconds: number): string {
  const h = Math.floor(seconds / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = String(seconds % 60).padStart(2, "0");
  return h ? `${h}:${String(m).padStart(2, "0")}:${s}` : `${m}:${s}`;
}

const dayKey = new Intl.DateTimeFormat("en-CA", { timeZone: IST, year: "numeric", month: "2-digit", day: "2-digit" });

/** "Aaj", "Kal" or "17 Dec", by the IST calendar day. */
export function dayLabel(iso: string, now = new Date()): string {
  const key = dayKey.format(new Date(iso));
  if (key === dayKey.format(now)) return "Aaj";
  if (key === dayKey.format(new Date(now.getTime() - 86400000))) return "Kal";
  return formatDay(iso);
}

const SOURCES: Record<string, string> = {
  ui: "Dashboard se",
  mcp: "AI (MCP) se",
  timer: "Timer se",
  wall_switch: "Wall switch ya Smart Life app se",
  failsafe: "Safety ne kiya",
  recovered: "Server ne wapas sambhala",
  first_seen: "Record yahan se shuru",
  offline: "Bijli, Wi-Fi ya server band tha",
  back_online: "Wapas online aane par",
};

/** Who did it, in plain words. */
export function sourceLabel(source: string): string {
  if (source.startsWith("rule:schedule")) return "Schedule se";
  if (source.startsWith("rule:")) return "Cycle se";
  return SOURCES[source] ?? source.replace(/_/g, " ");
}
