"use client";

import { Play, Plus, Square, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { call } from "@/lib/api";
import { formatCountdown, formatDuration, formatTime } from "@/lib/format";
import type { Channel, Cycle, CycleStep, HomeData } from "@/lib/types";
import { Alert, INPUT, PANEL, PRIMARY } from "./ui";

type Pair = { on: string; off: string };

const MAX_PAIRS = 10;
const PREVIEW_STEPS = 6;

export function CycleEditor({ initial }: { initial: Channel }) {
  const [channel, setChannel] = useState(initial);
  const [pairs, setPairs] = useState(() => toPairs(initial.rule?.steps));
  const [repeat, setRepeat] = useState(initial.rule?.repeat ? String(initial.rule.repeat) : "");
  const [now, setNow] = useState<number | null>(null);
  const [loadedAt, setLoadedAt] = useState<number | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function refresh() {
    const { data } = await call<HomeData>("/api/home");
    const next = data?.devices.flatMap((d) => d.channels).find((c) => c.id === initial.id);
    if (!next) return;
    setChannel(next);
    setLoadedAt(Date.now());
  }

  useEffect(() => {
    const tick = setInterval(() => setNow(Date.now()), 1000);
    // Only while the page is visible: a forgotten tab must not keep reading the switch.
    const poll = setInterval(() => {
      if (!document.hidden) void refresh();
    }, 5000);
    return () => {
      clearInterval(tick);
      clearInterval(poll);
    };
    // refresh only uses the channel id, which never changes here
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const rule = channel.rule;
  const running = rule?.status === "running";
  const steps = toSteps(pairs);

  async function start() {
    if (!steps) return setError("Har jagah 1 se 720 ke beech minute likho.");
    setBusy(true);
    setError(null);
    const body = { channel_id: channel.id, steps, repeat: repeat ? Number(repeat) : null };
    const saved = await call<{ id: number }>("/api/engine/rules", "POST", body);
    const result =
      saved.error === null
        ? await call(`/api/engine/rules/${saved.data.id}/enable`, "POST", {})
        : saved;
    setError(result.error);
    await refresh();
    setBusy(false);
  }

  async function stop() {
    if (!rule) return;
    setBusy(true);
    const result = await call(`/api/engine/rules/${rule.id}/disable`, "POST", {});
    setError(result.error);
    await refresh();
    setBusy(false);
  }

  const change = (index: number, part: Partial<Pair>) =>
    setPairs((all) => all.map((p, i) => (i === index ? { ...p, ...part } : p)));

  return (
    <div className="max-w-xl space-y-4">
      <div>
        <h1 className="text-xl font-semibold">{channel.name}: ON/OFF cycle</h1>
        <p className="mt-1 text-slate-300">
          OFF switch ke andar ka timer karta hai. Wapas ON karne ke liye server chalna zaroori hai.
        </p>
      </div>

      {channel.schedule?.enabled && (
        <p className="rounded-xl bg-amber-400/15 px-4 py-3 text-sm text-amber-100">
          Is switch ka schedule chalu hai. Cycle shuru karne par schedule band ho jayega.
        </p>
      )}
      {rule && <Status rule={rule} age={now && loadedAt ? (now - loadedAt) / 1000 : 0} />}
      {error && <Alert>{error}</Alert>}

      {running ? (
        <>
          <ol className={`${PANEL} space-y-2`}>
            {rule.steps.map((step, i) => (
              <li
                key={i}
                aria-current={rule.step === i ? "step" : undefined}
                className="flex justify-between rounded-lg px-3 py-2 aria-[current=step]:bg-sky-700 aria-[current=step]:font-semibold"
              >
                <span>{"on" in step ? "ON" : "OFF"}</span>
                <span>{formatDuration(("on" in step ? step.on : step.off) * 60)}</span>
              </li>
            ))}
          </ol>
          <button
            type="button"
            disabled={busy}
            onClick={stop}
            className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl bg-red-700 font-semibold text-white hover:bg-red-600 disabled:opacity-50"
          >
            <Square className="size-5" aria-hidden />
            Cycle band karo
          </button>
          <p className="text-sm text-slate-300">
            Band karne par switch abhi jis state mein hai wahi rahega. ON hai to apne timer par OFF hoga.
          </p>
        </>
      ) : (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            void start();
          }}
          className="space-y-4"
        >
          {pairs.map((pair, i) => (
            <fieldset key={i} className={`${PANEL} min-w-0`}>
              <legend className="sr-only">Step {i + 1}</legend>
              <div className="flex items-end gap-3">
                <Minutes label="ON (minute)" value={pair.on} onChange={(on) => change(i, { on })} />
                <Minutes label="phir OFF (minute)" value={pair.off} onChange={(off) => change(i, { off })} />
                {pairs.length > 1 && (
                  <button
                    type="button"
                    aria-label={`Step ${i + 1} hatao`}
                    onClick={() => setPairs((all) => all.filter((_, k) => k !== i))}
                    className="mb-6 grid size-12 shrink-0 place-items-center rounded-xl bg-slate-900 hover:bg-slate-700"
                  >
                    <Trash2 className="size-5" aria-hidden />
                  </button>
                )}
              </div>
            </fieldset>
          ))}
          {pairs.length < MAX_PAIRS && (
            <button
              type="button"
              onClick={() => setPairs((all) => [...all, all[all.length - 1]])}
              className="flex min-h-12 w-full items-center justify-center gap-2 rounded-xl border border-dashed border-slate-500 font-medium hover:bg-slate-800"
            >
              <Plus className="size-5" aria-hidden />
              Alag time wala ON/OFF jodo
            </button>
          )}
          <label className="block space-y-1.5">
            <span className="text-sm font-medium">Kitni baar dohrana hai?</span>
            <input
              type="number"
              inputMode="numeric"
              min={1}
              max={1000}
              value={repeat}
              onChange={(e) => setRepeat(e.target.value)}
              placeholder="Khaali: jab tak band na karo"
              className={INPUT}
            />
          </label>
          {steps && now && <Preview steps={steps} repeat={Number(repeat) || null} from={now} />}
          <button type="submit" disabled={busy} className={`${PRIMARY} w-full`}>
            <Play className="size-5" aria-hidden />
            {busy ? "Shuru ho raha hai…" : "Save karke shuru karo"}
          </button>
        </form>
      )}
    </div>
  );
}

function Minutes(props: { label: string; value: string; onChange: (value: string) => void }) {
  const minutes = Number(props.value);
  return (
    <label className="block min-w-0 flex-1 space-y-1.5">
      <span className="text-sm font-medium">{props.label}</span>
      <input
        type="number"
        inputMode="numeric"
        min={1}
        max={720}
        required
        value={props.value}
        onChange={(e) => props.onChange(e.target.value)}
        className={INPUT}
      />
      <span className="block min-h-5 text-sm text-slate-300">
        {minutes >= 60 ? formatDuration(minutes * 60) : ""}
      </span>
    </label>
  );
}

function Status({ rule, age }: { rule: Cycle; age: number }) {
  if (rule.status === "running") {
    const step = rule.steps[rule.step ?? 0];
    const word = "on" in step ? "ON" : "OFF";
    const left = Math.max(0, Math.round(rule.step_seconds_left - age));
    return (
      <div role="status" className="rounded-2xl bg-emerald-800 p-4">
        <p className="font-semibold">Cycle chal raha hai, round {(rule.round ?? 0) + 1}{rule.repeat ? ` of ${rule.repeat}` : ""}</p>
        <p className="text-2xl font-bold tabular-nums">
          {rule.applied ? `${word}, ${formatCountdown(left)} baaki` : `${word} hone ka intezaar`}
        </p>
      </div>
    );
  }
  if (rule.status === "paused") {
    return (
      <p role="status" className="rounded-xl bg-amber-400/15 px-4 py-3 text-sm text-amber-100">
        {rule.error
          ? `Cycle ruk gaya: ${rule.error}`
          : "Cycle ruka hua hai, kyunki switch haath se badla gaya. Neeche se phir shuru karo."}
      </p>
    );
  }
  if (rule.status === "done") {
    return <p role="status" className={PANEL}>Pichhla cycle poora ho gaya.</p>;
  }
  return null;
}

function Preview({ steps, repeat, from }: { steps: CycleStep[]; repeat: number | null; from: number }) {
  const total = repeat ? steps.length * repeat : Infinity;
  const rows: { word: string; at: number }[] = [];
  let at = from;
  for (let i = 0; i < Math.min(total, PREVIEW_STEPS); i++) {
    const step = steps[i % steps.length];
    rows.push({ word: "on" in step ? "ON" : "OFF", at });
    at += ("on" in step ? step.on : step.off) * 60_000;
  }
  return (
    <section className={PANEL}>
      <h2 className="text-sm font-medium">Abhi shuru kiya to aise chalega</h2>
      <ol className="mt-2 grid grid-cols-3 gap-2 text-center">
        {rows.map((row, i) => (
          <li
            key={i}
            className={`rounded-lg py-2 text-sm ${row.word === "ON" ? "bg-emerald-700 text-white" : "bg-slate-700"}`}
          >
            <span className="block font-semibold">{row.word}</span>
            <span className="tabular-nums">{formatTime(new Date(row.at).toISOString())}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

function toPairs(steps: CycleStep[] | undefined): Pair[] {
  if (!steps) return [{ on: "60", off: "10" }];
  const minutes = steps.map((s) => String("on" in s ? s.on : s.off));
  return Array.from({ length: minutes.length / 2 }, (_, i) => ({
    on: minutes[i * 2],
    off: minutes[i * 2 + 1],
  }));
}

function toSteps(pairs: Pair[]): CycleStep[] | null {
  const valid = (text: string) => /^\d+$/.test(text) && Number(text) >= 1 && Number(text) <= 720;
  if (!pairs.every((p) => valid(p.on) && valid(p.off))) return null;
  return pairs.flatMap((p) => [{ on: Number(p.on) }, { off: Number(p.off) }]);
}
