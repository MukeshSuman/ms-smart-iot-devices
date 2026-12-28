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
      <EditDevice device={device} />
      {cloud?.available && <CloudLoginForm status={cloud} connection={device.connection} />}
    </div>
  );
}
