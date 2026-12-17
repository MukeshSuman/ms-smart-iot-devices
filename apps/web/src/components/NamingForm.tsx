"use client";

import { useState } from "react";
import { APPLIANCES, applianceFor, MOUNTS, outletWord } from "@/lib/appliances";
import type { Mount } from "@/lib/types";
import { Alert, INPUT, PANEL, PRIMARY } from "./ui";

export type SwitchNaming = { name: string; appliance_type: string };

type Props = {
  deviceName: string;
  mount: Mount | null;
  switches: SwitchNaming[];
  submitLabel: string;
  /** Returns an error message, or null when saved. */
  onSave: (deviceName: string, mount: Mount | null, switches: SwitchNaming[]) => Promise<string | null>;
};

export function NamingForm({ deviceName, mount: initialMount, switches: initial, submitLabel, onSave }: Props) {
  const [name, setName] = useState(deviceName);
  const [switches, setSwitches] = useState(initial);
  const [mount, setMount] = useState(initialMount);
  const word = outletWord(mount);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const change = (index: number, part: Partial<SwitchNaming>) =>
    setSwitches((all) => all.map((s, i) => (i === index ? { ...s, ...part } : s)));

  async function save() {
    setBusy(true);
    const filled = switches.map((s, i) => {
      // A default name follows the board type; a chosen name is kept.
      const isDefault = /^((Switch|Socket) \d+)?$/.test(s.name.trim());
      return { ...s, name: isDefault ? `${word} ${i + 1}` : s.name.trim() };
    });
    setError(await onSave(name.trim(), mount, filled));
    setBusy(false);
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
      className="space-y-4"
    >
      <label className="block space-y-1.5">
        <span className="text-sm font-medium">Device ka naam</span>
        <input value={name} onChange={(e) => setName(e.target.value)} maxLength={40} required className={INPUT} />
      </label>

      <fieldset className="space-y-2">
        <legend className="text-sm font-medium">Kaise use kar rahe ho?</legend>
        <div className="grid gap-2 sm:grid-cols-3">
          {MOUNTS.map(({ value, label, hint }) => (
            <button
              key={value}
              type="button"
              aria-pressed={mount === value}
              onClick={() => setMount(value)}
              className={`min-h-16 rounded-xl px-4 py-3 text-left ${
                mount === value ? "bg-sky-700 ring-2 ring-white" : "bg-slate-800 hover:bg-slate-700"
              }`}
            >
              <span className="block font-semibold">{label}</span>
              <span className="block text-sm text-slate-200">{hint}</span>
            </button>
          ))}
        </div>
        {mount === "extension" && (
          <p className="text-sm text-slate-300">
            Har socket ka kaam tay kar lo, jaise Socket 1 sirf heavy load. Jis socket mein kuch bhi lag sakta hai,
            use &quot;Kuch bhi&quot; rakho aur usme heater mat lagao.
          </p>
        )}
      </fieldset>

      <div className="grid gap-4 md:grid-cols-2">
        {switches.map((item, index) => (
          <fieldset key={index} className={`${PANEL} min-w-0 space-y-3`}>
            <legend className="sr-only">{word} {index + 1}</legend>
            <label className="block space-y-1.5">
              <span className="text-sm font-medium">{word} {index + 1} ka naam</span>
              <input
                value={item.name}
                onChange={(e) => change(index, { name: e.target.value })}
                placeholder={`${word} ${index + 1}`}
                maxLength={40}
                className={INPUT}
              />
            </label>
            <div className="space-y-1.5">
              <p className="text-sm font-medium">{mount === "extension" ? "Yeh socket kis kaam ke liye hai?" : "Ispar kya laga hai?"}</p>
              <div className="grid grid-cols-3 gap-2">
                {APPLIANCES.map(({ value, label, icon: Icon, tint }) => {
                  const selected = item.appliance_type === value;
                  return (
                    <button
                      key={value}
                      type="button"
                      aria-pressed={selected}
                      onClick={() => change(index, { appliance_type: value })}
                      className={`flex min-h-16 flex-col items-center justify-center gap-1 rounded-xl px-1 text-xs ${
                        selected
                          ? "bg-sky-700 font-semibold text-white ring-2 ring-white"
                          : "bg-slate-900 text-slate-300"
                      }`}
                    >
                      <Icon className={`size-5 ${selected ? "" : tint}`} aria-hidden />
                      {label}
                    </button>
                  );
                })}
              </div>
              <p className="min-h-5 text-sm text-slate-300">{applianceFor(item.appliance_type).note}</p>
            </div>
          </fieldset>
        ))}
      </div>

      {error && <Alert>{error}</Alert>}
      <button type="submit" disabled={busy} className={`${PRIMARY} w-full sm:w-auto`}>
        {busy ? "Save ho raha hai…" : submitLabel}
      </button>
    </form>
  );
}
