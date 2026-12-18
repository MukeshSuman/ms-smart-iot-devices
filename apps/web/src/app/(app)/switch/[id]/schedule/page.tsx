import { notFound } from "next/navigation";
import { ScheduleEditor } from "@/components/ScheduleEditor";
import { loadHome } from "@/lib/engine";

export default async function SchedulePage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const home = await loadHome();
  const channel = home?.devices.flatMap((d) => d.channels).find((c) => c.id === id);
  if (!channel) notFound();
  return <ScheduleEditor initial={channel} />;
}
