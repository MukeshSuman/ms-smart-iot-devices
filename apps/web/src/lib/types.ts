import type { Versions } from "./version";

export type Profile = "heater" | "keep_on" | "normal";

/** How the device is installed. null: not chosen yet. */
export type Mount = "extension" | "modular" | "old_board";

export type CycleStep = { on: number } | { off: number };

export type Cycle = {
  id: number;
  steps: CycleStep[];
  /** null: until stopped. */
  repeat: number | null;
  status: "running" | "paused" | "stopped" | "done";
  error: string | null;
  step: number | null;
  round: number | null;
  applied: boolean;
  step_seconds_left: number;
};

export type Slot = { start: string; end: string; days: number[] };
export type TimeWindow = { start: string; end: string };

/** A planned stretch of the day, such as 21:00-07:00. Only guides slot making; the engine ignores it. */
export type PlannedRange = { start: string; end: string; enabled: boolean };

export type Schedule = {
  id: number;
  slots: Slot[];
  ranges: PlannedRange[];
  enabled: boolean;
  error: string | null;
  /** The ON slot running now, if any. */
  current: TimeWindow | null;
  next: TimeWindow | null;
  /** The current slot was acted on, or skipped because someone switched by hand. */
  handled: boolean;
};

export type Channel = {
  id: number;
  index: number;
  name: string;
  appliance_type: string;
  safety_profile: Profile;
  max_on_minutes: number | null;
  max_off_minutes: number | null;
  min_off_minutes: number | null;
  auto_off_minutes: number | null;
  enabled: boolean;
  on: boolean | null;
  seconds_left: number;
  rest_seconds: number;
  /** Heater only: OFF so recently that it may still be hot. ON is allowed. */
  cool_seconds: number;
  state_seconds: number | null;
  rule: Cycle | null;
  schedule: Schedule | null;
};

export type DeviceState = {
  id: number;
  name: string;
  mount: Mount | null;
  online: boolean;
  /** How the engine reaches it: home Wi-Fi, the Tuya cloud over the internet, or the simulator. */
  connection: "local" | "cloud" | "sim";
  error: string | null;
  last_seen: string | null;
  channels: Channel[];
};

export type CloudStatus = {
  configured: boolean;
  available: boolean;
  calls_this_month: number;
  monthly_free_calls: number;
};

export type Mode = { environment: "local" | "live"; simulator: boolean; can_switch: boolean };
export type HomeData = { mode: Mode; simulator: boolean; devices: DeviceState[]; versions: Versions };

export type FoundDevice = {
  tuya_id: string;
  name: string;
  ip: string;
  switches: number;
  heavy: number[];
  added: boolean;
};

export type History = {
  channel: {
    id: number;
    name: string;
    device_id: number;
    safety_profile: Profile;
    auto_off_minutes: number | null;
    max_on_minutes: number | null;
    has_timer: boolean;
  };
  days: { day: string; on_seconds: number; off_seconds: number; unknown_seconds: number }[];
  /** on is null while the switch was out of contact. */
  sessions: { on: boolean | null; start: string; end: string | null; seconds: number; source: string }[];
};

export type EngineEvent = {
  id: number;
  ts: string;
  channel_name: string | null;
  action: string;
  source: string;
  ok: boolean;
  details: { minutes?: number; seconds?: number; error?: string; device?: string };
};
