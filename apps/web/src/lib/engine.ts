import "server-only";
import { hasSession } from "./session";
import { WEB_BUILT_AT, WEB_VERSION } from "./version";
import type { DeviceState, EngineEvent, History, HomeData, Mode, CloudStatus } from "./types";

const TIMEOUT_MS = 90_000; // searching the network for a new device is the slowest call

/** Every engine call goes through here, so nothing is readable or switchable without login. */
export async function engineFetch(path: string, init: RequestInit = {}): Promise<Response> {
  if (!(await hasSession())) {
    return Response.json({ detail: "Login karo" }, { status: 401 });
  }
  const base = process.env.ENGINE_URL ?? "http://localhost:8100";
  return fetch(`${base}/api/${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${process.env.API_TOKEN ?? ""}`,
    },
    cache: "no-store",
    signal: AbortSignal.timeout(TIMEOUT_MS),
  });
}

async function load<T>(path: string): Promise<T | null> {
  try {
    const res = await engineFetch(path);
    // Not logged in: the layout sends the visitor to the login page; nothing to report.
    if (res.status === 401) return null;
    if (!res.ok) throw new Error(`Engine answered ${res.status}`);
    return (await res.json()) as T;
  } catch (error) {
    console.error(`Could not load ${path}:`, error);
    return null;
  }
}

/** null means the engine could not be reached. */
export async function loadHome(): Promise<HomeData | null> {
  const [health, devices] = await Promise.all([
    load<Mode & { version: string; built_at: string | null }>("health"),
    load<{ id: number }[]>("devices"),
  ]);
  if (!health || !devices) return null;
  const states = await Promise.all(devices.map((d) => loadDevice(d.id)));
  const mode = { environment: health.environment, simulator: health.simulator, can_switch: health.can_switch };
  const versions = {
    web: { version: WEB_VERSION, built_at: WEB_BUILT_AT },
    engine: { version: health.version, built_at: health.built_at },
  };
  return { mode, simulator: health.simulator, devices: states.filter((s) => s !== null), versions };
}

export const loadDevice = (id: number) => load<DeviceState>(`devices/${id}/state`);
export const loadHistory = (id: number) => load<History>(`channels/${id}/history?days=7`);
export const loadCloud = () => load<CloudStatus>("cloud");
export const loadEvents = () => load<EngineEvent[]>("events?limit=100");
