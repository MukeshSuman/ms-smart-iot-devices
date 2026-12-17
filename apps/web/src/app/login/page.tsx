import { redirect } from "next/navigation";
import { LoginForm } from "@/components/LoginForm";
import { hasSession } from "@/lib/session";

export default async function Login() {
  if (await hasSession()) redirect("/");
  return (
    <main className="mx-auto flex min-h-dvh max-w-sm flex-col justify-center gap-6 px-5 py-10">
      {/* eslint-disable-next-line @next/next/no-img-element -- a small static icon */}
      <img src="/icon-192.png" alt="" width={72} height={72} className="rounded-2xl" />
      <div>
        <h1 className="text-3xl font-bold">Smart Home</h1>
        <p className="mt-1 text-slate-300">Apne switches control karne ke liye login karo.</p>
      </div>
      <LoginForm />
    </main>
  );
}
