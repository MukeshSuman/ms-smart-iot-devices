import "server-only";
import { createHash, createHmac, timingSafeEqual } from "node:crypto";
import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";

// Single-user login. For several users later, replace checkLogin and put a user id in the token.
const COOKIE = "session";
const MAX_AGE_S = 30 * 24 * 60 * 60;

function sign(payload: string): string {
  // The password is part of the key, so changing it logs every device out.
  const key = `${process.env.API_TOKEN ?? ""}:${process.env.ADMIN_PASSWORD ?? ""}`;
  return createHmac("sha256", key).update(payload).digest("hex");
}

function same(a: string, b: string): boolean {
  const hash = (text: string) => createHash("sha256").update(text).digest();
  return timingSafeEqual(hash(a), hash(b));
}

export function loginConfigured(): boolean {
  return Boolean(process.env.ADMIN_PASSWORD);
}

export function checkLogin(username: string, password: string): boolean {
  const userOk = same(username, process.env.ADMIN_USERNAME || "admin");
  const passwordOk = same(password, process.env.ADMIN_PASSWORD ?? "");
  return loginConfigured() && userOk && passwordOk;
}

export async function startSession(): Promise<void> {
  const expires = String(Date.now() + MAX_AGE_S * 1000);
  // Behind a tunnel or proxy the page is https even though this server gets plain http.
  const https = (await headers()).get("x-forwarded-proto")?.split(",")[0].trim() === "https";
  (await cookies()).set(COOKIE, `${expires}.${sign(expires)}`, {
    httpOnly: true,
    // Not "strict": Android may treat opening the installed app from the home screen as coming
    // from another site and leave a strict cookie out, so every start asked for the password.
    // "lax" still keeps the cookie off POST and PATCH requests from other sites.
    sameSite: "lax",
    // Only on https: on the home network the dashboard is also opened over plain http.
    secure: https,
    maxAge: MAX_AGE_S,
    path: "/",
  });
}

export async function endSession(): Promise<void> {
  (await cookies()).delete(COOKIE);
}

export async function hasSession(): Promise<boolean> {
  const [expires, signature] = ((await cookies()).get(COOKIE)?.value ?? "").split(".");
  if (!loginConfigured() || !expires || !signature) return false;
  return same(signature, sign(expires)) && Number(expires) > Date.now();
}

export async function requireSession(): Promise<void> {
  if (!(await hasSession())) redirect("/login");
}
