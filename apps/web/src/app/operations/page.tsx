"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface TaskRow {
  id: string;
  title: string;
  status: string;
  can_retry: boolean;
  priority: number;
  error_message: string | null;
  output_payload: { text?: string } | null;
}

function OperationsContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";
  const [tasks, setTasks] = useState<TaskRow[]>([]);
  const [msg, setMsg] = useState<string | null>(null);

  const loadTasks = useCallback(async () => {
    const res = await fetch(`${API_URL}/tasks`);
    if (res.ok) setTasks(await res.json());
  }, []);

  useEffect(() => {
    loadTasks();
    const t = setInterval(loadTasks, 4000);
    return () => clearInterval(t);
  }, [loadTasks]);

  const act = async (id: string, action: "cancel" | "retry") => {
    setMsg(null);
    const res = await fetch(`${API_URL}/api/v1/orchestration/tasks/${id}/${action}`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) setMsg(data.detail || "Action failed");
    await loadTasks();
  };

  return (
    <div className="space-y-4">
      {msg && <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">{msg}</div>}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900">{isAr ? `طابور العمليات المباشر (${tasks.length})` : `Operations Queue (${tasks.length})`}</h2>
        <div className="space-y-2.5">
          {tasks.map((t) => (
            <div key={t.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <div className="min-w-0 flex-1">
                <div className="font-semibold text-slate-900">{t.title}</div>
                <div className="text-xs text-slate-500">ID: {t.id} · Priority: {t.priority} · Status: <strong>{t.status}</strong></div>
                {t.error_message && <div className="text-xs text-red-600 mt-1">{t.error_message}</div>}
              </div>
              <div className="flex gap-2 text-xs">
                {!["Completed", "Cancelled", "Failed", "CancellationRequested"].includes(t.status) && (
                  <button onClick={() => act(t.id, "cancel")} className="rounded bg-red-600 px-2.5 py-1 text-white">{isAr ? "إلغاء" : "Cancel"}</button>
                )}
                {t.can_retry && (
                  <button onClick={() => act(t.id, "retry")} className="rounded bg-blue-600 px-2.5 py-1 text-white">{isAr ? "إعادة المحاولة" : "Retry"}</button>
                )}
              </div>
            </div>
          ))}
          {tasks.length === 0 && <p className="text-sm text-slate-400">{isAr ? "لا توجد مهام" : "No tasks"}</p>}
        </div>
      </div>
    </div>
  );
}

export default function OperationsPage() {
  return (
    <AppShell
      titleAr="العمليات"
      titleEn="Operations"
      subtitleAr="مراقبة طابور PostgreSQL الحي وإدارة الإلغاء وإعادة المحاولة"
      subtitleEn="Live PostgreSQL queue monitoring, cancellation, and bounded retries"
    >
      <OperationsContent />
    </AppShell>
  );
}
