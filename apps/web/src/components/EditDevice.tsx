"use client";

import { useRouter } from "next/navigation";
import { call } from "@/lib/api";
import type { DeviceState, Mount } from "@/lib/types";
import { NamingForm, type SwitchNaming } from "./NamingForm";

export function EditDevice({ device }: { device: DeviceState }) {
  const router = useRouter();
  async function save(name: string, mount: Mount | null, switches: SwitchNaming[]) {
    if (name !== device.name || mount !== device.mount) {
      const result = await call(`/api/engine/devices/${device.id}`, "PATCH", { name, mount });
      if (result.error !== null) return result.error;
    }
    for (const [i, item] of switches.entries()) {
      const channel = device.channels[i];
      const changes: Partial<SwitchNaming> = {};
      if (item.name !== channel.name) changes.name = item.name;
      if (item.appliance_type !== channel.appliance_type) changes.appliance_type = item.appliance_type;
      if (Object.keys(changes).length === 0) continue;
      const result = await call(`/api/engine/channels/${channel.id}`, "PATCH", changes);
      if (result.error !== null) return `${item.name}: ${result.error}`;
    }
    router.push("/");
    return null;
  }

  return (
    <NamingForm
      deviceName={device.name}
      mount={device.mount}
      switches={device.channels.map(({ name, appliance_type }) => ({ name, appliance_type }))}
      submitLabel="Save"
      onSave={save}
    />
  );
}
