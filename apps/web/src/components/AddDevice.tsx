"use client";

import { CircleCheck, LoaderCircle, Search } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { call } from "@/lib/api";
import type { FoundDevice, Mount } from "@/lib/types";
import { NamingForm, type SwitchNaming } from "./NamingForm";
import { Alert, INPUT, PANEL, PRIMARY } from "./ui";

export function AddDevice() {
  const router = useRouter();
  const [found, setFound] = useState<FoundDevice[] | null>(null);
  const [chosen, setChosen] = useState<FoundDevice | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function search(form: FormData) {
    setBusy(true);
    setError(null);
    const result = await call<FoundDevice[]>(
      "/api/engine/discover", "POST", Object.fromEntries(form),
    );
    setBusy(false);
    if (result.error !== null) setError(result.error);
    else setFound(result.data);
  }

  async function add(device: FoundDevice, name: string, mount: Mount | null, channels: SwitchNaming[]) {
    const body = { tuya_id: device.tuya_id, name, mount, channels };
    const result = await call("/api/engine/devices", "POST", body);
    if (result.error === null) router.push("/");
    return result.error;
  }

  if (chosen) {
    return (
      <div className="space-y-4">
        <h1 className="text-xl font-semibold">Aakhri step: naam do aur save karo</h1>
        <p className="text-slate-300">Naam khaali chhodoge to Switch 1, Switch 2 (ya Socket 1, Socket 2) hi rahega. Baad mein bhi badal sakte ho.</p>
        <NamingForm
          deviceName={chosen.name}
          mount={null}
          switches={Array.from({ length: chosen.switches }, (_, i) => ({
            name: "",
            appliance_type: chosen.heavy.includes(i + 1) ? "heater" : "other",
          }))}
          submitLabel="Device jodo"
          onSave={(name, mount, switches) => add(chosen, name, mount, switches)}
        />
      </div>
    );
  }

  if (found) {
    return (
      <div className="space-y-4">
        <h1 className="flex items-center gap-2 text-xl font-semibold">
          <CircleCheck className="size-6 text-emerald-400" aria-hidden />
          {found.length} device mila
        </h1>
        {error && <Alert>{error}</Alert>}
        {found.map((device) => (
          <div key={device.tuya_id} className={`${PANEL} flex flex-wrap items-center justify-between gap-3`}>
            <div>
              <p className="font-semibold">{device.name}</p>
              <p className="text-sm text-slate-300">
                {device.switches} switch, {device.ip}
              </p>
            </div>
            <button
              type="button"
              className={PRIMARY}
              onClick={async () => {
                if (device.added) {
                  // Names are kept; only the address and key are refreshed.
                  const empty = Array.from({ length: device.switches }, () => ({ name: "", appliance_type: "other" }));
                  setError(await add(device, device.name, null, empty));
                } else setChosen(device);
              }}
            >
              {device.added ? "Connection update karo" : "Aage badho"}
            </button>
          </div>
        ))}
      </div>
    );
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void search(new FormData(event.currentTarget));
      }}
      className="max-w-lg space-y-4"
    >
      <h1 className="text-xl font-semibold">Device jodo</h1>
      <ol className="list-decimal space-y-1 pl-5 text-slate-300">
        <li>Switch ko pehle Smart Life app mein jodo, isi Wi-Fi par.</li>
        <li>
          <a href="https://platform.tuya.com/cloud/" target="_blank" rel="noreferrer" className="text-sky-300 underline">
            Tuya project
          </a>{" "}
          ke Overview page se yeh do cheezein copy karo.
        </li>
      </ol>
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Access ID</span>
        <input name="access_id" autoComplete="off" autoCapitalize="none" required className={INPUT} />
      </label>
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Access Secret</span>
        <input name="access_secret" type="password" autoComplete="off" required className={INPUT} />
        <span className="block text-sm text-slate-300">Sirf abhi use hoga, save nahi hoga.</span>
      </label>
      {error && <Alert>{error}</Alert>}
      <button type="submit" disabled={busy} className={`${PRIMARY} w-full`}>
        {busy ? (
          <LoaderCircle className="icon-spin size-5" aria-hidden />
        ) : (
          <Search className="size-5" aria-hidden />
        )}
        {busy ? "Dhundh rahe hain, 30 second tak lag sakte hain" : "Switch dhundho"}
      </button>
    </form>
  );
}
