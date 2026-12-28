"use client";

import { Cloud, Wifi } from "lucide-react";
import { useState } from "react";
import { call } from "@/lib/api";
import type { CloudStatus, DeviceState } from "@/lib/types";
import { INPUT, PANEL, PRIMARY } from "./ui";

/**
 * Saves a Tuya IoT Platform login on the engine, so a switch that is away from the home Wi-Fi
 * (another house, its own internet) is controlled through the Tuya cloud. The secret is sent once
 * and never shown again: the engine only says whether a login is saved.
 */
export function CloudLoginForm({
  status,
  connection,
  online,
}: {
  status: CloudStatus;
  connection: DeviceState["connection"];
  online: boolean;
}) {
  const [current, setCurrent] = useState(status);
  const [editing, setEditing] = useState(!status.configured);
  const [accessId, setAccessId] = useState("");
  const [secret, setSecret] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save(event: React.FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const result = await call<CloudStatus>("/api/engine/cloud", "POST", {
      access_id: accessId.trim(),
      access_secret: secret.trim(),
    });
    setBusy(false);
    if (result.error !== null) {
      setError(result.error);
      return;
    }
    setCurrent(result.data);
    setSecret("");
    setAccessId("");
    setEditing(false);
  }

  const used = Math.round((current.calls_this_month / current.monthly_free_calls) * 100);

  return (
    <section className={`${PANEL} space-y-3`}>
      <h2 className="flex items-center gap-2 text-lg font-semibold">
        <Cloud className="size-5" aria-hidden />
        Doosre ghar se control (Tuya cloud)
      </h2>
      <p className="flex items-center gap-2 text-sm text-slate-300">
        {!online ? (
          <>
            <span className="size-2 rounded-full bg-red-400" aria-hidden /> Abhi switch se contact nahi hai
          </>
        ) : connection === "cloud" ? (
          <>
            <Cloud className="size-4 text-sky-300" aria-hidden /> Abhi internet (Tuya cloud) se juda hai
          </>
        ) : (
          <>
            <Wifi className="size-4 text-emerald-300" aria-hidden /> Abhi ghar ke Wi-Fi se juda hai
          </>
        )}
      </p>
      <p className="text-sm text-slate-300">
        Switch ghar ke Wi-Fi par na mile, to server Tuya cloud se baat karta hai. Iske liye switch ko
        jahan hai wahan ke Wi-Fi par hona chahiye (Smart Life mein, sirf Bluetooth nahi).
      </p>

      {current.configured && !editing ? (
        <div className="space-y-2 text-sm">
          <p className="text-emerald-200">✓ Tuya login save hai.</p>
          <p className="text-slate-300">
            Is mahine {current.calls_this_month.toLocaleString("en-IN")} /{" "}
            {current.monthly_free_calls.toLocaleString("en-IN")} free calls ({used}%)
          </p>
          <button type="button" onClick={() => setEditing(true)} className="text-sky-300 underline">
            Login badlo
          </button>
        </div>
      ) : (
        <form onSubmit={save} className="space-y-3">
          <label className="block space-y-1 text-sm">
            <span>Access ID</span>
            <input
              className={INPUT}
              value={accessId}
              onChange={(e) => setAccessId(e.target.value)}
              autoComplete="off"
              spellCheck={false}
              required
            />
          </label>
          <label className="block space-y-1 text-sm">
            <span>Access Secret</span>
            <input
              className={INPUT}
              type="password"
              value={secret}
              onChange={(e) => setSecret(e.target.value)}
              autoComplete="off"
              required
            />
          </label>
          <p className="text-xs text-slate-400">
            iot.tuya.com → Cloud → aapka project → Overview. Data centre: India.
          </p>
          {error && (
            <p role="alert" className="rounded-xl bg-red-500/15 px-4 py-3 text-sm text-red-200">
              {error}
            </p>
          )}
          <div className="flex gap-3">
            <button type="submit" disabled={busy} className={PRIMARY}>
              {busy ? "Check ho raha hai…" : "Check karke save karo"}
            </button>
            {current.configured && (
              <button type="button" onClick={() => setEditing(false)} className="px-3 text-slate-300">
                Cancel
              </button>
            )}
          </div>
        </form>
      )}
    </section>
  );
}
