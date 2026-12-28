"use client";

import { Pencil, Plus } from "lucide-react";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { call } from "@/lib/api";
import { formatDay, formatTime } from "@/lib/format";
import { mountLabel } from "@/lib/appliances";
import type { Channel, HomeData } from "@/lib/types";
import { ChannelCard } from "./ChannelCard";
import { DurationSheet } from "./DurationSheet";
import { ModeSwitch } from "./ModeSwitch";
import { VersionInfo } from "./VersionInfo";
import { Alert, PRIMARY } from "./ui";

const REFRESH_MS = 5_000;
// After a confirmed command, show the chosen state for this long. A reading taken in the
// same moment can still carry the old state and would make the card flip back and forth.
const HOLD_MS = 6_000;

export function Dashboard({ initial }: { initial: HomeData | null }) {
  const [data, setData] = useState(initial);
  const [engineOnline, setEngineOnline] = useState(initial !== null);
  const [elapsed, setElapsed] = useState(0); // seconds since the last good refresh
  const [pending, setPending] = useState<{ id: number; on: boolean } | null>(null);
  const [asking, setAsking] = useState<Channel | null>(null);
  const [error, setError] = useState<string | null>(null);
  const latest = useRef(0);
  const holds = useRef(new Map<number, Hold>());

  const refresh = useCallback(async () => {
    const request = ++latest.current;
    const { data: next } = await call<HomeData>("/api/home");
    if (request !== latest.current) return; // a newer refresh has started
    setEngineOnline(next !== null);
    if (next) {
      setData(withHolds(next, holds.current, Date.now()));
      setElapsed(0);
    }
  }, []);

  useEffect(() => {
    const whenVisible = () => {
      if (!document.hidden) void refresh();
    };
    const poll = setInterval(whenVisible, REFRESH_MS);
    const tick = setInterval(() => setElapsed((s) => s + 1), 1000);
    document.addEventListener("visibilitychange", whenVisible);
    return () => {
      clearInterval(poll);
      clearInterval(tick);
      document.removeEventListener("visibilitychange", whenVisible);
    };
  }, [refresh]);

  async function switchTo(channel: Channel, on: boolean, minutes?: number) {
    setAsking(null);
    setError(null);
    setPending({ id: channel.id, on });
    latest.current++; // ignore a refresh that started before this command
    const path = `/api/engine/channels/${channel.id}/${on ? "on" : "off"}`;
    const result = await call(path, "POST", minutes ? { minutes } : {});
    if (result.error !== null) setError(result.error);
    else holds.current.set(channel.id, { on, until: holdUntil() });
    await refresh();
    setPending(null);
  }

  function tap(channel: Channel) {
    const needsMinutes =
      (channel.safety_profile === "heater" && !channel.on && !channel.auto_off_minutes) ||
      (channel.safety_profile === "keep_on" && channel.on);
    if (needsMinutes) setAsking(channel);
    else void switchTo(channel, !channel.on);
  }

  if (data && data.devices.length === 0) {
    return (
      <div className="space-y-6">
        <ModeSwitch mode={data.mode} />
        <Empty />
        <VersionInfo versions={data.versions} />
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {data && <ModeSwitch mode={data.mode} />}
      {!engineOnline && <Alert>Engine offline hai. Switch ke timer phir bhi chalte rahenge.</Alert>}
      {error && <Alert>{error}</Alert>}

      {data?.devices.map((device) => {
        const online = engineOnline && device.online;
        const onCount = device.channels.filter((c) => c.on).length;
        return (
          <section
            key={device.id}
            className="space-y-3 rounded-[2rem] border border-slate-700 bg-slate-900 p-2 sm:space-y-4 sm:p-5"
          >
            <div className="flex items-center justify-between gap-3 px-1">
              <div className="min-w-0">
                <h2 className="text-lg font-semibold">{device.name}</h2>
                <p className="flex items-center gap-2 text-sm text-slate-300">
                  <span className={`size-2 rounded-full ${online ? "bg-emerald-400" : "bg-red-400"}`} />
                  {online ? `Online, ${onCount} of ${device.channels.length} ON` : "Offline"}
                  {online && device.connection === "cloud" && (
                    <span className="rounded-full bg-sky-500/20 px-2 py-0.5 text-xs text-sky-100">
                      Internet se
                    </span>
                  )}
                </p>
                {device.mount && <p className="text-sm text-slate-300">{mountLabel(device.mount)}</p>}
              </div>
              <Link
                href={`/device/${device.id}`}
                prefetch={false}
                className="flex min-h-11 shrink-0 items-center gap-2 rounded-xl bg-slate-800 px-4 text-sm font-medium hover:bg-slate-700"
              >
                <Pencil className="size-4" aria-hidden />
                Edit
              </Link>
            </div>
            {engineOnline && !device.online && (
              <p role="status" className="rounded-xl bg-amber-400/15 px-4 py-3 text-sm text-amber-100">
                Switch se contact nahi hai{device.last_seen ? `. Aakhri baar ${formatDay(device.last_seen)}, ${formatTime(device.last_seen)} par dikha tha` : ""}.
                {device.error?.includes("internet")
                  ? " Switch ka Wi-Fi ya internet band hai. Smart Life mein dekho ki switch Wi-Fi par hai (sirf Bluetooth par nahi)."
                  : " Bijli ya Wi-Fi gaya hoga. Wapas aate hi khud jud jayega. Switch doosre ghar mein hai to Edit page par Tuya cloud login save karo."}
              </p>
            )}
            {!device.mount && (
              <Link
                href={`/device/${device.id}`}
                prefetch={false}
                className="block rounded-xl bg-sky-500/15 px-4 py-3 text-sm text-sky-100 underline"
              >
                Batao yeh extension board hai ya deewar wala board
              </Link>
            )}
            <div className="grid grid-cols-2 gap-2 sm:gap-3 lg:grid-cols-4">
              {device.channels.map((channel) => (
                <ChannelCard
                  key={channel.id}
                  channel={channel}
                  elapsed={elapsed}
                  online={online}
                  pendingOn={pending?.id === channel.id ? pending.on : null}
                  disabled={!online || pending !== null}
                  onTap={() => tap(channel)}
                  onTimer={() => setAsking(channel)}
                />
              ))}
            </div>
          </section>
        );
      })}

      {asking && (
        <DurationSheet
          channel={asking}
          isExtension={data?.devices.some((d) => d.mount === "extension" && d.channels.some((c) => c.id === asking.id)) ?? false}
          onClose={() => setAsking(null)}
          onPick={(on, minutes) => switchTo(asking, on, minutes)}
        />
      )}
      {data && <VersionInfo versions={data.versions} />}
    </div>
  );
}

type Hold = { on: boolean; until: number };

const holdUntil = () => Date.now() + HOLD_MS; // called from the tap handler, not render

/** Readings with a fresh command's state kept on the channels it was sent to. */
function withHolds(data: HomeData, holds: Map<number, Hold>, now: number): HomeData {
  for (const [id, hold] of holds) if (now >= hold.until) holds.delete(id);
  if (holds.size === 0) return data;
  const held = (channel: Channel): Channel => {
    const hold = holds.get(channel.id);
    if (!hold || channel.on === hold.on) return channel;
    return { ...channel, on: hold.on, state_seconds: 0, rest_seconds: 0, cool_seconds: 0 };
  };
  return {
    ...data,
    devices: data.devices.map((d) => ({ ...d, channels: d.channels.map(held) })),
  };
}

function Empty() {
  return (
    <div className="mx-auto flex max-w-sm flex-col items-center gap-4 py-16 text-center">
      <h2 className="text-2xl font-bold">Apna pehla switch jodo</h2>
      <p className="text-slate-300">
        Hum aapke Wi-Fi par switch dhundhenge, phir aap use apna naam de sakte ho.
      </p>
      <Link href="/add" className={PRIMARY}>
        <Plus className="size-5" aria-hidden />
        Add device
      </Link>
    </div>
  );
}
