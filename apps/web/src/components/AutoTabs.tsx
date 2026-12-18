import Link from "next/link";

/** Schedule and cycle are two ways to automate a switch; only one runs at a time. */
export function AutoTabs({ id, current }: { id: number; current: "schedule" | "cycle" }) {
  const tabs = [
    { key: "schedule", label: "Schedule (time se)", href: `/switch/${id}/schedule` },
    { key: "cycle", label: "Cycle (minute se)", href: `/switch/${id}/cycle` },
  ] as const;
  return (
    <nav className="flex gap-1 rounded-2xl bg-slate-800/60 p-1" aria-label="Automation">
      {tabs.map((tab) => (
        <Link
          key={tab.key}
          href={tab.href}
          prefetch={false}
          aria-current={tab.key === current ? "page" : undefined}
          className="flex min-h-12 flex-1 items-center justify-center rounded-xl text-sm font-medium text-slate-300 aria-[current=page]:bg-sky-600 aria-[current=page]:text-white"
        >
          {tab.label}
        </Link>
      ))}
    </nav>
  );
}
