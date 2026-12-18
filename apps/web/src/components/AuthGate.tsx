"use client";

import { createContext, useContext, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { API_URL, apiFetch } from "@/lib/api";
import Link from "next/link";
import { usePathname } from "next/navigation";

const OperatorRole = createContext<string>("owner");
export const useOperatorRole = () => useContext(OperatorRole);

export function AuthGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [role, setRole] = useState("");
  const [state, setState] = useState<"loading" | "login" | "bootstrap" | "ready" | "offline">("loading");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [secret, setSecret] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function check() {
    try {
      const me = await fetch(API_URL + "/api/v1/auth/me", { credentials: "include" });
      if (me.ok) { setRole((await me.json()).role); setState("ready"); return; }
      const response = await fetch(API_URL + "/api/v1/auth/status", { credentials: "include" });
      if (!response.ok) throw new Error("offline");
      const result = await response.json();
      setState(result.configured ? "login" : "bootstrap");
    } catch { setState("offline"); }
  }

  useEffect(() => {
    void check();
    const expire = () => { setState("login"); setPassword(""); };
    window.addEventListener("factory-session-expired", expire);
    return () => window.removeEventListener("factory-session-expired", expire);
  }, []);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      if (state === "bootstrap") {
        const response = await apiFetch(API_URL + "/api/v1/auth/bootstrap", {
          method: "POST", headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ username, password, bootstrap_secret: secret }),
        });
        if (!response.ok) throw new Error("تعذر إعداد حساب المالك. تحقق من رمز التهيئة.");
        setSecret("");
      }
      const response = await apiFetch(API_URL + "/api/v1/auth/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!response.ok) throw new Error("تعذر تسجيل الدخول. تحقق من البيانات أو القفل المؤقت.");
      setRole((await response.json()).role);
      setPassword(""); setState("ready");
    } catch (e) {
      setError(e instanceof Error ? e.message : "تعذر الاتصال بالخادم");
    } finally { setBusy(false); }
  }

  if (state === "ready") return <OperatorRole.Provider value={role}>{role === "operator" && pathname !== "/company-workspace" ? <main className="mx-auto max-w-lg p-10 text-center"><h1 className="text-xl font-semibold">مساحة الشركات</h1><p className="my-4">حسابك مخصص للشركات التي تم تعيينك عليها.</p><Link href="/company-workspace" className="rounded bg-blue-700 px-4 py-2 text-white">فتح مساحة الشركات</Link></main> : children}<button
    onClick={async () => { try {
      const r = await apiFetch(API_URL + "/api/v1/auth/logout", { method: "POST" });
      if (r.ok) setState("login");
    } catch { setError("تعذر تسجيل الخروج"); } }}
    className="fixed bottom-4 end-4 z-50 rounded-lg border bg-white px-4 py-2 text-sm shadow"
  >تسجيل الخروج</button>{error && <div role="alert" className="fixed bottom-16 end-4 z-50 bg-red-50 p-2">{error}</div>}</OperatorRole.Provider>;
  return <main dir="rtl" className="min-h-screen grid place-items-center p-6 bg-slate-100">
    <section className="w-full max-w-md rounded-xl border bg-white p-8 shadow-sm">
      <p className="text-sm font-bold tracking-widest text-blue-700">FACTORY OS</p>
      <h1 className="mt-3 text-2xl font-semibold">{state === "bootstrap" ? "إعداد حساب المالك" : "تسجيل الدخول"}</h1>
      {state === "loading" ? <p className="mt-4">جارٍ التحقق من الجلسة…</p> : state === "offline" ?
        <div className="mt-4"><p>خدمة النظام غير متاحة. تحقق من تشغيل API وترحيلات قاعدة البيانات.</p>
          <button type="button" onClick={() => { setState("loading"); void check(); }} className="mt-4 rounded bg-blue-700 px-3 py-2 text-white">إعادة المحاولة</button></div> :
        <form className="mt-6 space-y-4" onSubmit={submit}>
          <label className="block text-sm">اسم المستخدم
            <input autoComplete="username" required maxLength={100} value={username} onChange={e => setUsername(e.target.value)} className="mt-1 w-full rounded border p-2" /></label>
          <label className="block text-sm">كلمة المرور
            <input type="password" autoComplete={state === "bootstrap" ? "new-password" : "current-password"} minLength={state === "bootstrap" ? 12 : 1} required value={password} onChange={e => setPassword(e.target.value)} className="mt-1 w-full rounded border p-2" /></label>
          {state === "bootstrap" && <label className="block text-sm">رمز التهيئة
            <input type="password" required value={secret} onChange={e => setSecret(e.target.value)} className="mt-1 w-full rounded border p-2" /></label>}
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <button disabled={busy} className="w-full rounded bg-blue-700 py-2.5 text-white disabled:opacity-60">{busy ? "جارٍ التنفيذ…" : state === "bootstrap" ? "إنشاء الحساب" : "دخول"}</button>
        </form>}
    </section>
  </main>;
}
