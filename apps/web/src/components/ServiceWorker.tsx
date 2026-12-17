"use client";

import { useEffect } from "react";

export function ServiceWorker() {
  useEffect(() => {
    // Missing on plain http (except localhost): browsers allow it only on secure pages.
    if ("serviceWorker" in navigator && process.env.NODE_ENV === "production") {
      navigator.serviceWorker.register("/sw.js").catch(console.error);
    }
  }, []);
  return null;
}
