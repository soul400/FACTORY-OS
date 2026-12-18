"use client";

import { useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

function SettingsContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";
  const [models, setModels] = useState<{ name: string; parameter_size?: string; family?: string }[]>([]);

  useEffect(() => {
    fetch(`${API_URL}/models`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.models) setModels(d.models);
      })
      .catch(() => {});
  }, []);

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900">{isAr ? "النماذج المحلية المكتشفة (Ollama)" : "Local Ollama Models"}</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          {models.map((m) => (
            <div key={m.name} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <div className="font-semibold text-slate-900">{m.name}</div>
              <div className="text-xs text-slate-500">{m.family || "ollama"} · {m.parameter_size || "local"}</div>
            </div>
          ))}
          {models.length === 0 && <p className="text-sm text-slate-400">{isAr ? "لا توجد نماذج مكتشفة" : "No models discovered"}</p>}
        </div>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm text-sm text-slate-600 space-y-1">
        <h2 className="text-base font-semibold text-slate-900">{isAr ? "السياسة المحلية (Local-First)" : "Local-First Policy"}</h2>
        <p>{isAr ? "المزود الخارجي OpenAI-compatible معطل افتراضياً، وجميع البيانات تبقى محلياً على جهازك." : "External OpenAI-compatible providers are disabled by default."}</p>
      </div>
    </div>
  );
}

export default function SettingsPage() {
  return (
    <AppShell
      titleAr="الإعدادات"
      titleEn="Settings"
      subtitleAr="إعدادات بوابة النماذج المحلية Ollama وسياسة الخصوصية المحلية"
      subtitleEn="Local Ollama gateway settings and local-first privacy policy"
    >
      <SettingsContent />
    </AppShell>
  );
}
