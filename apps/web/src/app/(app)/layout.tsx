import { Nav } from "@/components/Nav";
import { requireSession } from "@/lib/session";

// Login and live state: nothing here may be prerendered at build time.
export const dynamic = "force-dynamic";

export default async function AppLayout({ children }: { children: React.ReactNode }) {
  await requireSession();
  return (
    <div className="mx-auto max-w-5xl px-4 pb-[calc(6rem+env(safe-area-inset-bottom))] pt-[calc(1rem+env(safe-area-inset-top))] sm:pb-10">
      <Nav />
      <main>{children}</main>
    </div>
  );
}
