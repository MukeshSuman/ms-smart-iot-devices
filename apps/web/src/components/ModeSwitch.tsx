"use client";

import { FlaskConical, Zap } from "lucide-react";
import { useState } from "react";
import { call } from "@/lib/api";
import type { Mode } from "@/lib/types";

/** Shows simulator or real mode. Only a local (development) server can change it. */
export function ModeSwitch({ mode }: { mode: Mode }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!mode.can_switch && !mode.simulator) return null; // the live server: nothing to show

  async function change() {
    const toReal = mode.simulator;
    if (
      toReal &&
      !window.confirm(
        "Asli switch control hoga. Agar NAS bhi chal raha hai to dono server ek switch par ladenge. Aage badhein?",
      )
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    const result = await call("/api/engine/mode", "POST", { simulator: !toReal });
    if (result.error !== null) {
      setError(result.error);
      setBusy(false);
      return;
    }
    window.location.reload(); // every page shows other devices now
  }

  const Icon = mode.simulator ? FlaskConical : Zap;
  return (
    <div
      className={`flex flex-wrap items-center gap-3 rounded-2xl px-4 py-3 text-sm ${
        mode.simulator ? "bg-amber-400/15 text-amber-100" : "bg-red-500/15 text-red-100"
      }`}
    >
      <Icon className="size-5 shrink-0" aria-hidden />
      <p className="min-w-0 flex-1">
        {mode.simulator ? (
          <>
            <strong>SIMULATOR</strong>: nakli device, asli switch par asar nahi hoga.
          </>
        ) : (
          <>
            <strong>ASLI SWITCH</strong> (local server): restart par phir simulator ho jayega.
          </>
        )}
        {error && <span className="block text-red-300">{error}</span>}
      </p>
      {mode.can_switch && (
        <button
          type="button"
          onClick={change}
          disabled={busy}
          role="switch"
          aria-checked={mode.simulator}
          aria-label="Simulator"
          className="flex min-h-12 items-center gap-2 rounded-xl bg-slate-900/60 px-3 font-medium disabled:opacity-50"
        >
          Simulator
          <span
            className={`relative h-7 w-12 rounded-full transition ${mode.simulator ? "bg-amber-400" : "bg-slate-600"}`}
          >
            <span
              className={`absolute top-1 size-5 rounded-full bg-white transition-all ${mode.simulator ? "left-6" : "left-1"}`}
            />
          </span>
        </button>
      )}
    </div>
  );
}
