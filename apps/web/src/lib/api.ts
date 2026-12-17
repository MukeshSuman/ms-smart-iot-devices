/** Browser-side calls. Returns an error message to show, never throws. */
export async function call<T>(
  path: string,
  method: "GET" | "POST" | "PATCH" = "GET",
  body?: unknown,
): Promise<{ data: T; error: null } | { data: null; error: string }> {
  try {
    const res = await fetch(path, {
      method,
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
    if (res.status === 401 && !path.startsWith("/api/login")) {
      // eslint-disable-next-line @next/next/no-location-assign-relative-destination -- full reload drops cached pages
      window.location.assign("/login");
    }
    const data = res.status === 204 ? null : await res.json();
    if (res.ok) return { data: data as T, error: null };
    return {
      data: null,
      error: typeof data?.detail === "string" ? data.detail : "Kuch galat ho gaya. Dobara try karo.",
    };
  } catch {
    return { data: null, error: "Connection nahi ho raha. Wi-Fi check karo." };
  }
}
