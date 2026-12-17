import {
  BatteryCharging, Fan, Flame, Lightbulb, PlugZap, Router, Shapes, ShowerHead, Tv, type LucideIcon,
} from "lucide-react";
import type { Mount } from "./types";

export type Appliance = {
  value: string;
  label: string;
  icon: LucideIcon;
  /** Icon colour. ON and OFF have their own colours, the same for every appliance. */
  tint: string;
  note?: string;
};

const HEAVY_NOTE = "Safety: timer ke saath hi ON hoga, max 90 min";

// The safety rule behind each type is decided by the engine (TYPE_PROFILES).
export const APPLIANCES: Appliance[] = [
  { value: "other", label: "Kuch bhi", icon: Shapes, tint: "text-violet-300" },
  { value: "charger", label: "Charger", icon: BatteryCharging, tint: "text-lime-300" },
  { value: "light", label: "Light", icon: Lightbulb, tint: "text-yellow-300" },
  { value: "fan", label: "Fan", icon: Fan, tint: "text-cyan-300" },
  { value: "tv", label: "TV", icon: Tv, tint: "text-blue-300" },
  { value: "router", label: "Router/UPS", icon: Router, tint: "text-sky-300", note: "Hamesha ON: band karoge to max 30 min mein khud wapas ON" },
  { value: "heater", label: "Heater", icon: Flame, tint: "text-orange-300", note: HEAVY_NOTE },
  { value: "geyser", label: "Geyser", icon: ShowerHead, tint: "text-rose-300", note: HEAVY_NOTE },
  { value: "heavy", label: "Heavy load", icon: PlugZap, tint: "text-amber-300", note: HEAVY_NOTE },
];

export const applianceFor = (type: string): Appliance =>
  APPLIANCES.find((a) => a.value === type) ?? APPLIANCES[0];

export const MOUNTS: { value: Mount; label: string; hint: string }[] = [
  { value: "extension", label: "Extension board", hint: "Socket mein saamaan badalta rehta hai" },
  { value: "modular", label: "Modular board", hint: "Deewar par fix, naya board" },
  { value: "old_board", label: "Old board", hint: "Deewar par fix, purane board ke andar" },
];

export const mountLabel = (mount: Mount | null) =>
  MOUNTS.find((m) => m.value === mount)?.label ?? null;

/** Same wording as outlet_word() in the engine. */
export const outletWord = (mount: Mount | null) => (mount === "extension" ? "Socket" : "Switch");
