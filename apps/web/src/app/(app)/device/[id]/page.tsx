import { notFound } from "next/navigation";
import { EditDevice } from "@/components/EditDevice";
import { loadDevice } from "@/lib/engine";

export default async function DevicePage({ params }: { params: Promise<{ id: string }> }) {
  const device = await loadDevice(Number((await params).id) || 0);
  if (!device) notFound();
  return (
    <div className="space-y-4">
      <h1 className="text-xl font-semibold">Naam aur saamaan</h1>
      <EditDevice device={device} />
    </div>
  );
}
