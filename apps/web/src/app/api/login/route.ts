import { checkLogin, loginConfigured, startSession } from "@/lib/session";

// One home, one user: a single counter for everyone is enough. Open sessions are not affected.
const MAX_FAILURES = 5;
const LOCK_MS = 60_000;
let failures = 0;
let lockedUntil = 0;

export async function POST(request: Request) {
  if (!loginConfigured()) {
    return Response.json({ detail: "ADMIN_PASSWORD .env mein set karo." }, { status: 503 });
  }
  if (Date.now() < lockedUntil) {
    return Response.json({ detail: "Bahut galat tries. 1 minute baad try karo." }, { status: 429 });
  }
  const body = (await request.json().catch(() => null)) as Record<string, unknown> | null;
  if (!checkLogin(String(body?.username ?? ""), String(body?.password ?? ""))) {
    failures += 1;
    if (failures >= MAX_FAILURES) {
      failures = 0;
      lockedUntil = Date.now() + LOCK_MS;
    }
    return Response.json({ detail: "Username ya password galat hai." }, { status: 401 });
  }
  failures = 0;
  await startSession();
  return new Response(null, { status: 204 });
}
