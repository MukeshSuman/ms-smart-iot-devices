import { readFileSync } from "node:fs";
import type { NextConfig } from "next";

const { version } = JSON.parse(readFileSync(new URL("./package.json", import.meta.url), "utf8")) as { version: string };

const nextConfig: NextConfig = {
  output: "standalone",
  // Baked in at build time, so a running page knows which build it came from (see lib/version.ts).
  env: { APP_VERSION: version, APP_BUILT_AT: new Date().toISOString() },
};

export default nextConfig;
