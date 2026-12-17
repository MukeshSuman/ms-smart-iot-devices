import { loadHome } from "@/lib/engine";
import { hasSession } from "@/lib/session";

export async function GET() {
  if (!(await hasSession())) return Response.json({ detail: "Login karo" }, { status: 401 });
  const data = await loadHome();
  return data
    ? Response.json(data)
    : Response.json({ detail: "Engine offline" }, { status: 503 });
}
