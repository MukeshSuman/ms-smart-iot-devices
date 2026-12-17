export const INPUT =
  "min-h-12 w-full rounded-xl border border-slate-600 bg-slate-900 px-4 text-base text-slate-100 placeholder:text-slate-400 focus:border-sky-400 focus:outline-none";
export const PRIMARY =
  "flex min-h-12 items-center justify-center gap-2 rounded-xl bg-sky-600 px-5 font-semibold text-white hover:bg-sky-500 disabled:opacity-50";
export const PANEL = "rounded-2xl border border-slate-700/70 bg-slate-800/60 p-4";

export function Alert({ children }: { children: React.ReactNode }) {
  return (
    <p role="alert" className="rounded-xl bg-red-500/15 px-4 py-3 text-sm text-red-200">
      {children}
    </p>
  );
}
