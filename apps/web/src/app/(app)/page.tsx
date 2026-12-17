import { Dashboard } from "@/components/Dashboard";
import { loadHome } from "@/lib/engine";

export default async function Home() {
  return <Dashboard initial={await loadHome()} />;
}
