"use client";

import { useState } from "react";
import { call } from "@/lib/api";
import { Alert, INPUT, PRIMARY } from "./ui";

export function LoginForm() {
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(form: FormData) {
    setBusy(true);
    const result = await call("/api/login", "POST", Object.fromEntries(form));
    if (result.error === null) {
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload drops cached pages
      window.location.assign("/");
      return;
    }
    setError(result.error);
    setBusy(false);
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(new FormData(event.currentTarget));
      }}
      className="space-y-4"
    >
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Username</span>
        <input name="username" autoComplete="username" autoCapitalize="none" required className={INPUT} />
      </label>
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Password</span>
        <input name="password" type="password" autoComplete="current-password" required className={INPUT} />
      </label>
      {error && <Alert>{error}</Alert>}
      <button type="submit" disabled={busy} className={`${PRIMARY} w-full`}>
        {busy ? "Login ho raha hai…" : "Login"}
      </button>
    </form>
  );
}
