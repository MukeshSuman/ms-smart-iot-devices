import { engineFetch } from "@/lib/engine";

type Context = { params: Promise<{ path: string[] }> };

// Only what the browser needs. Reading is done by server components through lib/engine.
const ALLOWED = [
  /^POST channels\/\d+\/(on|off)$/,
  /^PATCH channels\/\d+$/,
  /^PATCH devices\/\d+$/,
  /^POST devices$/,
  /^POST discover$/,
  /^POST cloud$/,
  /^POST rules$/,
  /^POST rules\/\d+\/(enable|disable)$/,
  /^POST mode$/,
  /^POST schedules$/,
  /^POST schedules\/\d+\/(enable|disable)$/,
];

async function forward(request: Request, { params }: Context) {
  const path = (await params).path.join("/");
  if (!ALLOWED.some((rule) => rule.test(`${request.method} ${path}`))) {
    return Response.json({ detail: "Not found" }, { status: 404 });
  }
  // Other websites cannot send JSON here without a preflight, which is never approved.
  if (!request.headers.get("content-type")?.startsWith("application/json")) {
    return Response.json({ detail: "JSON only" }, { status: 415 });
  }
  try {
    const res = await engineFetch(path, { method: request.method, body: await request.text() });
    return new Response(res.status === 204 ? null : await res.text(), {
      status: res.status,
      headers: { "Content-Type": "application/json" },
    });
  } catch {
    return Response.json({ detail: "Engine offline hai." }, { status: 503 });
  }
}

export { forward as PATCH, forward as POST };
