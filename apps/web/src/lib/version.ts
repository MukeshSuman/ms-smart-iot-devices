/** This web build. Both values are fixed when `next build` runs. */
export const WEB_VERSION = process.env.APP_VERSION ?? "dev";
export const WEB_BUILT_AT = process.env.APP_BUILT_AT ?? null;

export type Versions = {
  /** What the server now runs. A page opened before a redeploy still carries the old WEB_BUILT_AT. */
  web: { version: string; built_at: string | null };
  engine: { version: string; built_at: string | null };
};
