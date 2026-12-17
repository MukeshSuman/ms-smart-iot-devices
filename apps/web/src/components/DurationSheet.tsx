"use client";

import { useEffect, useRef } from "react";
import type { Channel } from "@/lib/types";

type Props = {
  channel: Channel;
  isExtension: boolean;
  onPick: (on: boolean, minutes: number) => void;
  onClose: () => void;
};

const OPTIONS = [5, 10, 15, 20, 30, 45, 60, 90, 120];

/** Asks how long to leave the safe state. The engine still checks every limit. */
export function DurationSheet({ channel, isExtension, onPick, onClose }: Props) {
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => dialog.current?.showModal(), []);

  const off = channel.safety_profile === "keep_on";
  const limit = (off ? channel.max_off_minutes : channel.max_on_minutes) ?? Infinity;
  const word = off ? "OFF" : "ON";

  return (
    <dialog
      ref={dialog}
      onClose={onClose}
      onClick={(event) => {
        if (event.target === dialog.current) onClose();
      }}
      aria-labelledby="duration-title"
      className="w-full max-w-md rounded-t-3xl bg-slate-800 text-slate-100 backdrop:bg-black/60 sm:rounded-3xl"
    >
      <div className="space-y-4 p-5 pb-[calc(1.25rem+env(safe-area-inset-bottom))]">
        <div>
          <h2 id="duration-title" className="text-xl font-semibold">
            {channel.name}: kitni der {word}?
          </h2>
          <p className="mt-1 text-sm text-slate-300">
            Time khatam hote hi switch khud {off ? "wapas ON" : "OFF"} ho jayega.
          </p>
          {isExtension && channel.safety_profile === "heater" && (
            <p className="mt-2 rounded-lg bg-amber-400/15 px-3 py-2 text-sm text-amber-100">
              Ek baar dekh lo ki is socket mein sahi cheez lagi hai.
            </p>
          )}
        </div>
        <div className="grid grid-cols-3 gap-2">
          {OPTIONS.filter((m) => m <= limit).map((minutes) => (
            <button
              key={minutes}
              type="button"
              onClick={() => onPick(!off, minutes)}
              className="min-h-14 rounded-xl bg-sky-700 font-semibold text-white hover:bg-sky-600"
            >
              {minutes} min
            </button>
          ))}
        </div>
        <button
          type="button"
          onClick={onClose}
          className="min-h-12 w-full rounded-xl bg-slate-700 font-medium hover:bg-slate-600"
        >
          Cancel
        </button>
      </div>
    </dialog>
  );
}
