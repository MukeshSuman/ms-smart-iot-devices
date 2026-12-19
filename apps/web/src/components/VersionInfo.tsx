"use client";

import { RefreshCw } from "lucide-react";
import { formatDay, formatTime } from "@/lib/format";
import { WEB_BUILT_AT, type Versions } from "@/lib/version";

const when = (iso: string | null) => (iso ? `${formatDay(iso)}, ${formatTime(iso)}` : "dev");

/** Which build is running, and a nudge when this open page is older than the server. */
export function VersionInfo({ versions }: { versions: Versions }) {
  const { web, engine } = versions;
  // The page was loaded before a redeploy: its JavaScript is the old build until it reloads.
  const stale = web.built_at !== null && WEB_BUILT_AT !== null && web.built_at !== WEB_BUILT_AT;
  const mismatch = web.version !== engine.version;

  return (
    <footer className="space-y-2 pt-2 text-center text-xs text-slate-400">
      {stale && (
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="mx-auto flex min-h-11 items-center gap-2 rounded-xl bg-sky-600 px-4 text-sm font-semibold text-white hover:bg-sky-500"
        >
          <RefreshCw className="size-4" aria-hidden />
          Naya version {web.version} aa gaya, reload karo
        </button>
      )}
      {mismatch && (
        <p role="status" className="rounded-xl bg-amber-400/15 px-4 py-2 text-sm text-amber-100">
          Web {web.version} aur engine {engine.version} alag hain. Poora stack dobara deploy karo.
        </p>
      )}
      <p className="font-semibold text-slate-300">Version {web.version}</p>
      <p>
        Web: {when(web.built_at)} · Engine: {when(engine.built_at)}
      </p>
    </footer>
  );
}
