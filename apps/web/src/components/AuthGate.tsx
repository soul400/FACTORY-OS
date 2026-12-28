"use client";

import { createContext, useContext, useEffect, useState, type FormEvent, type ReactNode } from "react";
import { API_URL, apiFetch } from "@/lib/api";
import Link from "next/link";
import { usePathname } from "next/navigation";

const OperatorRole = createContext<string>("owner");
export const useOperatorRole = () => useContext(OperatorRole);

export function AuthGate({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [lang, setLang] = useState("ar");
  const tr = (ar: string, en: string) => lang === "ar" ? ar : en;
  useEffect(() => { const sync = () => setLang(localStorage.getItem("factory-lang") === "en" ? "en" : "ar"); sync(); window.addEventListener("factory-language-change", sync); return () => window.removeEventListener("factory-language-change", sync); }, []);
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
        if (!response.ok) throw new Error(tr("تعذر إعداد حساب المالك. تحقق من رمز التهيئة.", "Owner setup failed. Check the bootstrap secret."));
        setSecret("");
      }
      const response = await apiFetch(API_URL + "/api/v1/auth/login", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
      if (!response.ok) throw new Error(tr("تعذر تسجيل الدخول. تحقق من البيانات أو القفل المؤقت.", "Sign in failed. Check credentials or temporary account lock."));
      setRole((await response.json()).role);
      setPassword(""); setState("ready");
    } catch (e) {
      setError(e instanceof Error ? e.message : tr("تعذر الاتصال بالخادم", "Unable to connect to the server"));
    } finally { setBusy(false); }
  }

  if (state === "ready") return <OperatorRole.Provider value={role}>{role === "operator" && !["/company-workspace", "/factory-hq", "/mobility"].includes(pathname) ? <main className="mx-auto max-w-lg p-10 text-center"><h1 className="text-xl font-semibold">{tr("مساحة الشركات", "Company workspace")}</h1><p className="my-4">{tr("حسابك مخصص للنطاقات التي تم منحك صلاحياتها.", "Your account is limited to explicitly granted scopes.")}</p><Link href="/company-workspace" className="rounded bg-blue-700 px-4 py-2 text-white">{tr("فتح مساحة الشركات", "Open company workspace")}</Link><Link href="/factory-hq" className="block mt-4 text-blue-700">{tr("فتح مقر المصنع", "Open Factory HQ")}</Link></main> : children}<button
    onClick={async () => { try {
      const r = await apiFetch(API_URL + "/api/v1/auth/logout", { method: "POST" });
      if (r.ok) setState("login");
    } catch { setError(tr("تعذر تسجيل الخروج", "Unable to sign out")); } }}
    className="fixed bottom-4 end-4 z-50 rounded-lg border bg-white px-4 py-2 text-sm shadow"
  >{tr("تسجيل الخروج", "Sign out")}</button>{error && <div role="alert" className="fixed bottom-16 end-4 z-50 bg-red-50 p-2">{error}</div>}</OperatorRole.Provider>;
  return <main dir={lang === "ar" ? "rtl" : "ltr"} className="min-h-screen grid place-items-center p-6 bg-slate-100">
    <section className="w-full max-w-md rounded-xl border bg-white p-8 shadow-sm"><button onClick={() => {const next = lang === "ar" ? "en" : "ar"; setLang(next); localStorage.setItem("factory-lang", next); window.dispatchEvent(new Event("factory-language-change"));}}>{lang === "ar" ? "EN" : "عربي"}</button>
      <p className="text-sm font-bold tracking-widest text-blue-700">FACTORY OS</p>
      <h1 className="mt-3 text-2xl font-semibold">{state === "bootstrap" ? tr("إعداد حساب المالك", "Set up owner") : tr("تسجيل الدخول", "Sign in")}</h1>
      {state === "loading" ? <p className="mt-4">{tr("جارٍ التحقق من الجلسة…", "Checking session…")}</p> : state === "offline" ?
        <div className="mt-4"><p>{tr("خدمة النظام غير متاحة. تحقق من تشغيل API وترحيلات قاعدة البيانات.", "System service unavailable. Check the API and database migrations.")}</p>
          <button type="button" onClick={() => { setState("loading"); void check(); }} className="mt-4 rounded bg-blue-700 px-3 py-2 text-white">{tr("إعادة المحاولة", "Retry")}</button></div> :
        <form className="mt-6 space-y-4" onSubmit={submit}>
          <label className="block text-sm">{tr("اسم المستخدم", "Username")}
            <input autoComplete="username" required maxLength={100} value={username} onChange={e => setUsername(e.target.value)} className="mt-1 w-full rounded border p-2" /></label>
          <label className="block text-sm">{tr("كلمة المرور", "Password")}
            <input type="password" autoComplete={state === "bootstrap" ? "new-password" : "current-password"} minLength={state === "bootstrap" ? 12 : 1} required value={password} onChange={e => setPassword(e.target.value)} className="mt-1 w-full rounded border p-2" /></label>
          {state === "bootstrap" && <label className="block text-sm">{tr("رمز التهيئة", "Bootstrap secret")}
            <input type="password" required value={secret} onChange={e => setSecret(e.target.value)} className="mt-1 w-full rounded border p-2" /></label>}
          {error && <p role="alert" className="text-sm text-red-700">{error}</p>}
          <button disabled={busy} className="w-full rounded bg-blue-700 py-2.5 text-white disabled:opacity-60">{busy ? tr("جارٍ التنفيذ…", "Working…") : state === "bootstrap" ? tr("إنشاء الحساب", "Create owner") : tr("دخول", "Sign in")}</button>
        </form>}
    </section>
  </main>;
}
