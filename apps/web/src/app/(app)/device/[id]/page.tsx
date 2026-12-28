import { notFound } from "next/navigation";
import { EditDevice } from "@/components/EditDevice";
import { CloudLoginForm } from "@/components/CloudLoginForm";
import { loadCloud, loadDevice } from "@/lib/engine";

export default async function DevicePage({ params }: { params: Promise<{ id: string }> }) {
  const [device, cloud] = await Promise.all([loadDevice(Number((await params).id) || 0), loadCloud()]);
  if (!device) notFound();
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Naam aur saamaan</h1>
      {/* First when the switch is offline: that is when it is needed. */}
      {cloud?.available && !device.online && (
        <CloudLoginForm status={cloud} connection={device.connection} online={device.online} />
      )}
      <EditDevice device={device} />
      {cloud?.available && device.online && (
        <CloudLoginForm status={cloud} connection={device.connection} online={device.online} />
      )}
    </div>
  );
}
