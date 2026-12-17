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

export type Channel = {
  id: number;
  index: number;
  name: string;
  appliance_type: string;
  safety_profile: Profile;
  max_on_minutes: number | null;
  max_off_minutes: number | null;
  auto_off_minutes: number | null;
  enabled: boolean;
  on: boolean | null;
  seconds_left: number;
  rest_seconds: number;
  state_seconds: number | null;
  rule: Cycle | null;
};

export type DeviceState = {
  id: number;
  name: string;
  mount: Mount | null;
  online: boolean;
  error: string | null;
  last_seen: string | null;
  channels: Channel[];
};

export type HomeData = { simulator: boolean; devices: DeviceState[] };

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
