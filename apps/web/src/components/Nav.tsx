"use client";

import { House, LogOut, Plus, ScrollText } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { call } from "@/lib/api";
import { WEB_VERSION } from "@/lib/version";

const LINKS = [
  { href: "/", label: "Home", icon: House },
  { href: "/add", label: "Add device", icon: Plus },
  { href: "/logs", label: "Logs", icon: ScrollText },
];

export function Nav() {
  const path = usePathname();

  async function logout() {
    await call("/api/logout", "POST", {});
    // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload drops cached pages
    window.location.assign("/login");
  }

  return (
    <header className="mb-5 flex items-center justify-between">
      <Link href="/" className="flex items-baseline gap-2 text-2xl font-bold">
        Smart Home
        <span className="rounded-md bg-slate-800 px-1.5 py-0.5 text-xs font-medium text-slate-300">v{WEB_VERSION}</span>
      </Link>
      <div className="flex items-center gap-2">
        {/* Bottom bar on phones, top links on larger screens. */}
        <nav className="fixed inset-x-0 bottom-0 z-10 flex border-t border-slate-700 bg-slate-900 pb-[env(safe-area-inset-bottom)] sm:static sm:border-0 sm:bg-transparent sm:pb-0">
          {LINKS.map(({ href, label, icon: Icon }) => (
            <Link
              key={href}
              href={href}
              prefetch={false}
              aria-current={path === href ? "page" : undefined}
              className="flex min-h-16 flex-1 flex-col items-center justify-center gap-1 whitespace-nowrap text-xs font-medium text-slate-300 aria-[current=page]:text-sky-300 sm:min-h-12 sm:flex-row sm:gap-2 sm:px-4 sm:text-sm"
            >
              <Icon className="size-6 sm:size-5" aria-hidden />
              {label}
            </Link>
          ))}
        </nav>
        <button
          type="button"
          onClick={logout}
          aria-label="Logout"
          className="grid size-12 place-items-center rounded-xl text-slate-300 hover:bg-slate-800"
        >
          <LogOut className="size-5" aria-hidden />
        </button>
      </div>
    </header>
  );
}
