"use client";

import { useState } from "react";
import { call } from "@/lib/api";
import type { History } from "@/lib/types";
import { Alert, PANEL } from "./ui";

const OPTIONS = [15, 30, 60, 90, 120];

export function AutoOff({ channel }: { channel: History["channel"] }) {
  const [minutes, setMinutes] = useState(channel.auto_off_minutes);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (channel.safety_profile === "keep_on") {
    return (
      <section className={PANEL}>
        <h2 className="font-semibold">Auto OFF</h2>
        <p className="mt-1 text-sm text-slate-300">Yeh hamesha ON rehne wala hai, isliye auto OFF nahi lagta.</p>
      </section>
    );
  }
  if (!channel.has_timer) {
    return (
      <section className={PANEL}>
        <h2 className="font-semibold">Auto OFF</h2>
        <p className="mt-1 text-sm text-slate-300">Is device ke andar timer nahi hai.</p>
      </section>
    );
  }

  async function choose(value: number | null) {
    setBusy(true);
    setError(null);
    const path = `/api/engine/channels/${channel.id}`;
    const result = await call(path, "PATCH", { auto_off_minutes: value });
    if (result.error === null) setMinutes(value);
    else setError(result.error);
    setBusy(false);
  }

  const limit = channel.safety_profile === "heater" ? (channel.max_on_minutes ?? 90) : Infinity;

  return (
    <section className={`${PANEL} space-y-3`}>
      <div>
        <h2 className="font-semibold">Auto OFF</h2>
        <p className="mt-1 text-sm text-slate-300">
          Jab bhi ON hoga, itni der baad khud OFF. Timer switch ke andar chalta hai, isliye Wi-Fi ya server band ho
          tab bhi OFF hoga.
        </p>
      </div>
      <div className="grid grid-cols-3 gap-2 sm:grid-cols-6">
        {[null, ...OPTIONS.filter((m) => m <= limit)].map((value) => (
          <button
            key={value ?? "none"}
            type="button"
            aria-pressed={minutes === value}
            disabled={busy}
            onClick={() => choose(value)}
            className={`min-h-12 rounded-xl font-semibold disabled:opacity-60 ${
              minutes === value ? "bg-sky-700 text-white ring-2 ring-white" : "bg-slate-900 hover:bg-slate-700"
            }`}
          >
            {value ? `${value} min` : "Nahi"}
          </button>
        ))}
      </div>
      {error && <Alert>{error}</Alert>}
    </section>
  );
}
