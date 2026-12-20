"use client";

import { Check, ClipboardCopy, ClipboardPaste, X } from "lucide-react";
import { useState } from "react";
import type { PlannedRange, Slot } from "@/lib/types";
import { PANEL } from "./ui";

const TIME = /^([01]\d|2[0-3]):[0-5]\d$/;
const MAX_SLOTS = 12;
const EVERY_DAY = [0, 1, 2, 3, 4, 5, 6];

type Parsed = { slots: Slot[]; ranges: PlannedRange[] };

/**
 * Copy the slots as JSON, or paste JSON and check it before it reaches the editor.
 * The JSON holds only times: limits that depend on the switch (heater max ON and so on) are checked on save.
 */
export function JsonTools(props: {
  slots: Slot[];
  ranges: PlannedRange[];
  conflicts: (slots: Slot[], ranges: PlannedRange[]) => string[];
  onApply: (slots: Slot[], ranges: PlannedRange[]) => void;
}) {
  const [copied, setCopied] = useState<"ok" | "manual" | null>(null);
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [result, setResult] = useState<{ errors: string[] } | { parsed: Parsed } | null>(null);
  const [applied, setApplied] = useState(false);

  const json = JSON.stringify(
    {
      slots: props.slots.map(({ start, end, days }) => ({ start, end, days })),
      ranges: props.ranges,
    },
    null,
    2,
  );

  async function copy() {
    setApplied(false);
    setCopied((await copyText(json)) ? "ok" : "manual");
    setTimeout(() => setCopied((c) => (c === "ok" ? null : c)), 2500);
  }

  function validate() {
    setApplied(false);
    const outcome = parseSchedule(text);
    if ("errors" in outcome) return setResult(outcome);
    const clashes = props.conflicts(outcome.slots, outcome.ranges);
    setResult(clashes.length ? { errors: clashes } : { parsed: outcome });
  }

  const button =
    "flex min-h-11 flex-1 items-center justify-center gap-2 rounded-xl bg-slate-900 px-3 text-sm font-medium hover:bg-slate-700";

  return (
    <section className={`${PANEL} space-y-3`} aria-label="JSON">
      <div>
        <h2 className="font-medium">JSON</h2>
        <p className="text-sm text-slate-300">
          Slot aur planned time ko JSON mein copy karo, ya JSON daal kar lagao. Isme sirf time hota hai;
          heater jaise switch ke niyam save karte waqt check honge.
        </p>
      </div>
      <div className="flex gap-2">
        <button type="button" onClick={copy} className={button}>
          {copied === "ok" ? <Check className="size-4 text-emerald-300" aria-hidden /> : <ClipboardCopy className="size-4" aria-hidden />}
          {copied === "ok" ? "Copy ho gaya" : "JSON copy karo"}
        </button>
        <button
          type="button"
          aria-expanded={open}
          onClick={() => {
            setOpen(!open);
            setResult(null);
            setApplied(false);
          }}
          className={button}
        >
          {open ? <X className="size-4" aria-hidden /> : <ClipboardPaste className="size-4" aria-hidden />}
          {open ? "Band karo" : "JSON daalo"}
        </button>
      </div>

      {copied === "manual" && (
        <div className="space-y-1">
          <p className="text-sm text-amber-200">Yahan copy apne aap nahi hua. Neeche se select karke copy karo:</p>
          <textarea
            readOnly
            value={json}
            onFocus={(e) => e.currentTarget.select()}
            rows={6}
            className="w-full rounded-xl border border-slate-600 bg-slate-950 p-3 font-mono text-xs"
          />
        </div>
      )}

      {open && (
        <div className="space-y-2">
          <textarea
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setResult(null);
              setApplied(false);
            }}
            rows={8}
            spellCheck={false}
            aria-label="JSON yahan daalo"
            placeholder={'{\n  "slots": [{ "start": "21:00", "end": "22:30", "days": [0,1,2,3,4,5,6] }],\n  "ranges": [{ "start": "21:00", "end": "07:00", "enabled": true }]\n}'}
            className="w-full rounded-xl border border-slate-600 bg-slate-950 p-3 font-mono text-xs placeholder:text-slate-500"
          />
          <button
            type="button"
            disabled={!text.trim()}
            onClick={validate}
            className="flex min-h-11 w-full items-center justify-center rounded-xl bg-sky-700 text-sm font-semibold text-white hover:bg-sky-600 disabled:opacity-50"
          >
            Validate karo
          </button>
          {result && "errors" in result && (
            <div role="alert" className="rounded-xl border-2 border-red-500 bg-red-500/10 px-4 py-3 text-sm text-red-100">
              <p className="font-semibold">JSON nahi chalega:</p>
              <ul className="mt-1 list-disc space-y-0.5 pl-5">
                {result.errors.map((e) => (
                  <li key={e}>{e}</li>
                ))}
              </ul>
            </div>
          )}
          {result && "parsed" in result && !applied && (
            <div role="status" className="space-y-2 rounded-xl border-2 border-emerald-500 bg-emerald-500/10 px-4 py-3 text-sm">
              <p>
                ✓ JSON sahi hai: {result.parsed.slots.length} slot
                {result.parsed.ranges.length ? `, ${result.parsed.ranges.length} planned time` : ""}.
              </p>
              <button
                type="button"
                onClick={() => {
                  props.onApply(result.parsed.slots, result.parsed.ranges);
                  setApplied(true);
                }}
                className="flex min-h-11 w-full items-center justify-center rounded-xl bg-emerald-700 font-semibold text-white hover:bg-emerald-600"
              >
                Editor mein lagao (purane slot hat jayenge)
              </button>
            </div>
          )}
          {applied && (
            <p role="status" className="rounded-xl bg-emerald-800/60 px-4 py-3 text-sm">
              Editor mein lag gaya. Upar dekh lo, phir &quot;Save&quot; dabao.
            </p>
          )}
        </div>
      )}
    </section>
  );
}

/** Copy with the Clipboard API; on plain http (a LAN address) fall back to the old copy command. */
async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fall through to the fallback
  }
  const area = document.createElement("textarea");
  area.value = text;
  area.setAttribute("readonly", "");
  area.style.position = "fixed";
  area.style.opacity = "0";
  document.body.appendChild(area);
  area.select();
  let ok = false;
  try {
    ok = document.execCommand("copy");
  } catch {
    ok = false;
  }
  area.remove();
  return ok;
}

/** Check that the text is our format: {"slots": [...], "ranges": [...]}. Every problem is listed. */
export function parseSchedule(text: string): Parsed | { errors: string[] } {
  let data: unknown;
  try {
    data = JSON.parse(text);
  } catch (error) {
    return { errors: [`Ye sahi JSON nahi hai (${(error as Error).message}).`] };
  }
  const errors: string[] = [];
  if (!isObject(data)) return { errors: ['JSON ek object hona chahiye: { "slots": [...] }.'] };
  for (const key of Object.keys(data)) {
    if (key !== "slots" && key !== "ranges") errors.push(`"${key}" support nahi hai. Sirf "slots" aur "ranges" chalte hain.`);
  }

  const slots: Slot[] = [];
  if (!Array.isArray(data.slots)) errors.push('"slots" ek list honi chahiye, jaise [{ "start": "21:00", "end": "22:00" }].');
  else if (data.slots.length < 1 || data.slots.length > MAX_SLOTS) errors.push(`"slots" mein 1 se ${MAX_SLOTS} slot ho sakte hain.`);
  else {
    data.slots.forEach((raw: unknown, i: number) => {
      const name = `Slot ${i + 1}`;
      if (!isObject(raw)) return errors.push(`${name}: object hona chahiye.`);
      for (const key of Object.keys(raw)) {
        if (!["start", "end", "days"].includes(key)) errors.push(`${name}: "${key}" support nahi hai.`);
      }
      const start = time(raw.start, `${name} "start"`, errors);
      const end = time(raw.end, `${name} "end"`, errors);
      if (start && end && start === end) errors.push(`${name}: start aur end alag hone chahiye.`);
      const days = raw.days === undefined ? EVERY_DAY : dayList(raw.days, name, errors);
      if (start && end && days) slots.push({ start, end, days });
    });
  }

  const ranges: PlannedRange[] = [];
  if (data.ranges !== undefined) {
    if (!Array.isArray(data.ranges)) errors.push('"ranges" ek list honi chahiye.');
    else if (data.ranges.length > 2) errors.push('"ranges" mein zyada se zyada 2 planned time ho sakte hain.');
    else {
      data.ranges.forEach((raw: unknown, i: number) => {
        const name = `Planned time ${i + 1}`;
        if (!isObject(raw)) return errors.push(`${name}: object hona chahiye.`);
        for (const key of Object.keys(raw)) {
          if (!["start", "end", "enabled"].includes(key)) errors.push(`${name}: "${key}" support nahi hai.`);
        }
        const start = time(raw.start, `${name} "start"`, errors);
        const end = time(raw.end, `${name} "end"`, errors);
        if (raw.enabled !== undefined && typeof raw.enabled !== "boolean") errors.push(`${name}: "enabled" true ya false hona chahiye.`);
        if (start && end && start === end) errors.push(`${name}: start aur end alag hone chahiye.`);
        if (start && end) ranges.push({ start, end, enabled: raw.enabled !== false });
      });
    }
  }
  return errors.length ? { errors } : { slots, ranges };
}

function isObject(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function time(value: unknown, name: string, errors: string[]): string | null {
  if (typeof value === "string" && TIME.test(value)) return value;
  errors.push(`${name}: time "HH:MM" mein likho, jaise "21:00" (mila: ${JSON.stringify(value) ?? "kuch nahi"}).`);
  return null;
}

function dayList(value: unknown, name: string, errors: string[]): number[] | null {
  if (
    !Array.isArray(value) ||
    value.length === 0 ||
    value.some((d) => !Number.isInteger(d) || d < 0 || d > 6)
  ) {
    errors.push(`${name}: "days" 0 se 6 tak ki list ho (0 = Somvar, 6 = Ravivar), jaise [0,1,2,3,4,5,6].`);
    return null;
  }
  return [...new Set(value as number[])].sort();
}
