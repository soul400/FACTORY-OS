"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch, dashboardGet } from "@/lib/api";

interface HealthState {
  status: string;
  database: { connected: boolean; error?: string | null };
  worker: { connected: boolean };
  ollama: { is_healthy: boolean; latency_ms: number; models: string[]; error: string | null };
}

interface AgentItem {
  id: string;
  name: string;
  role: string;
  model_name: string;
  lifecycle_status: string;
}

interface TaskItem {
  id: string;
  title: string;
  status: string;
  output_payload: { text?: string } | null;
  error_message: string | null;
}

interface ApprovalItem {
  id: string;
  permission_class: string;
  tool_name: string;
  reason: string;
  action_digest: string | null;
  action: { objective: string; input: Record<string, unknown> } | null;
  status: string;
}

interface AuditItem {
  id: string;
  event_type: string;
  outcome: string;
  created_at: string;
}

function CommandCenterContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [health, setHealth] = useState<HealthState | null>(null);
  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [audits, setAudits] = useState<AuditItem[]>([]);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const [taskTitle, setTaskTitle] = useState("");
  const [taskObjective, setTaskObjective] = useState("");
  const [taskAgentId, setTaskAgentId] = useState("");
  const [taskPerm, setTaskPerm] = useState("Analyze");

  const loadAll = useCallback(async () => {
    const results = await Promise.allSettled([
      dashboardGet<HealthState>("/health").then(setHealth),
      dashboardGet<AgentItem[]>("/api/v1/agents").then((items) => {
        setAgents(items);
        if (!items.some(a => a.id === taskAgentId && a.lifecycle_status === "Active")) {
          setTaskAgentId(items.find(a => a.lifecycle_status === "Active")?.id || "");
        }
      }),
      dashboardGet<TaskItem[]>("/tasks").then(setTasks),
      dashboardGet<ApprovalItem[]>("/approvals").then(setApprovals),
      dashboardGet<AuditItem[]>("/audit-events").then(setAudits),
    ]);
    if (results[0].status === "rejected") setHealth(null);
    const errors = results.flatMap(result =>
      result.status === "rejected" ? [String(result.reason)] : []
    );
    setErrorMsg(errors.join(", ") || null);
  }, [taskAgentId]);

  useEffect(() => {
    loadAll();
    const t = setInterval(loadAll, 5000);
    return () => clearInterval(t);
  }, [loadAll]);

  const handleCreateTask = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!taskTitle.trim() || !taskObjective.trim() || !taskAgentId) return;
    const res = await fetch(`${API_URL}/tasks`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: taskTitle.trim(),
        objective: taskObjective.trim(),
        agent_id: taskAgentId,
        requested_tool: taskPerm === "Read" ? "workspace_read" : "system_analyze",
        requested_permission: taskPerm,
      }),
    });
    if (res.ok) {
      setTaskTitle("");
      setTaskObjective("");
      await loadAll();
    } else {
      const d = await res.json();
      setErrorMsg(d.detail || "Failed to enqueue task");
    }
  };

  const handleApproval = async (approval: ApprovalItem, decision: "Approved" | "Rejected") => {
    const response = await fetch(`${API_URL}/approvals/${approval.id}/decide`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, action_digest: approval.action_digest }),
    });
    if (!response.ok) { const result = await response.json(); setErrorMsg(result.detail || "Approval failed"); return; }
    await loadAll();
  };

  return (
    <div className="space-y-6">
      {errorMsg && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {errorMsg}
        </div>
      )}

      {/* KPI Cards */}
      <section className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">
            {isAr ? "قاعدة البيانات PostgreSQL" : "PostgreSQL Database"}
          </div>
          <div className="mt-1.5 text-lg font-bold">
            {!health ? <span className="text-slate-500">&mdash;</span> : health.database.connected ? (
              <span className="text-emerald-600">● {isAr ? "متصل" : "Connected"}</span>
            ) : (
              <span className="text-red-600">● {isAr ? "غير متصل" : "Disconnected"}</span>
            )}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">
            {isAr ? "بوابة Ollama المحلية" : "Local Ollama Gateway"}
          </div>
          <div className="mt-1.5 text-lg font-bold">
            {!health ? <span className="text-slate-500">&mdash;</span> : health.ollama.is_healthy ? (
              <span className="text-emerald-600">
                ● {isAr ? "سليم" : "Healthy"} ({health.ollama.latency_ms} ms)
              </span>
            ) : (
              <span className="text-amber-600">● {isAr ? "غير متاح" : "Offline"}</span>
            )}
          </div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">
            {isAr ? "الوكلاء المسجلون" : "Registered Agents"}
          </div>
          <div className="mt-1.5 text-2xl font-bold text-slate-900">{agents.length}</div>
        </div>
        <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
          <div className="text-xs font-medium text-slate-500">
            {isAr ? "النماذج المحلية المكتشفة" : "Discovered Models"}
          </div>
          <div className="mt-1.5 flex flex-wrap gap-1">
            {!health ? <span className="text-slate-500">&mdash;</span> : health.ollama.models.length ? (
              health.ollama.models.map((m) => (
                <span key={m} className="rounded-md bg-blue-50 border border-blue-200 px-2 py-0.5 text-xs font-medium text-blue-700">
                  {m}
                </span>
              ))
            ) : (
              <span className="text-xs text-slate-400">{isAr ? "لا توجد نماذج" : "None"}</span>
            )}
          </div>
        </div>
      </section>

      <div className={"rounded-lg border bg-white p-3 text-sm"}>
        {isAr ? "عامل التنفيذ" : "Worker"}: {" "}
        {!health ? <span>&mdash;</span> : health.worker.connected ? (
          <span className="text-emerald-600">{isAr ? "متصل" : "Connected"}</span>
        ) : (
          <span className="text-red-600">{isAr ? "غير متاح" : "Offline"}</span>
        )}
      </div>
      {/* Enqueue Task */}
      <form onSubmit={handleCreateTask} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900">
          {isAr ? "إرسال مهمة سريعة إلى طابور PostgreSQL" : "Enqueue Task to PostgreSQL Queue"}
        </h2>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <input
            value={taskTitle}
            onChange={(e) => setTaskTitle(e.target.value)}
            placeholder={isAr ? "عنوان المهمة" : "Task title"}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
            required
          />
          <select
            value={taskAgentId}
            onChange={(e) => setTaskAgentId(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
          >
            {agents.filter(a => a.lifecycle_status === "Active").map((a) => (
              <option key={a.id} value={a.id}>
                {a.name} ({a.model_name})
              </option>
            ))}
          </select>
          <select
            value={taskPerm}
            onChange={(e) => setTaskPerm(e.target.value)}
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
          >
            <option value="Analyze">Analyze</option>
            <option value="Read">Read</option>
          </select>
        </div>
        <div className="flex flex-col sm:flex-row gap-3">
          <input
            value={taskObjective}
            onChange={(e) => setTaskObjective(e.target.value)}
            placeholder={isAr ? "هدف المهمة والتعليمات..." : "Task objective..."}
            className="flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-blue-500 focus:outline-none"
            required
          />
          <button
            type="submit"
            className="rounded-lg bg-blue-600 px-5 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            {isAr ? "إرسال للطابور" : "Queue Task"}
          </button>
        </div>
      </form>

      {/* Tasks, Approvals, Audit */}
      <section className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="mb-3 text-base font-semibold text-slate-900">
            {isAr ? `المهام وحالة التنفيذ (${tasks.length})` : `Tasks (${tasks.length})`}
          </h2>
          <div className="space-y-2.5 max-h-96 overflow-y-auto">
            {tasks.length === 0 && (
              <p className="text-sm text-slate-400">{isAr ? "لا توجد مهام بعد" : "No tasks yet"}</p>
            )}
            {tasks.map((task) => (
              <div key={task.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-slate-900">{task.title}</span>
                  <span className="rounded-full bg-white border border-slate-200 px-2.5 py-0.5 text-xs font-medium text-blue-700">
                    {task.status}
                  </span>
                </div>
                {task.status === "Completed" && task.output_payload?.text && (
                  <p className="mt-1.5 text-xs text-emerald-700">{task.output_payload.text}</p>
                )}
                {task.status !== "Cancelled" && task.error_message && (
                  <p className="mt-1.5 text-xs text-amber-700">{task.error_message}</p>
                )}
              </div>
            ))}
          </div>
        </div>

        <div className="space-y-6">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold text-slate-900">
              {isAr ? `طلبات الموافقة (${approvals.length})` : `Approvals (${approvals.length})`}
            </h2>
            <div className="space-y-2 max-h-48 overflow-y-auto">
              {approvals.length === 0 && (
                <p className="text-sm text-slate-400">{isAr ? "لا توجد طلبات" : "None"}</p>
              )}
              {approvals.map((ap) => (
                <div key={ap.id} className="rounded-lg border border-amber-200 bg-amber-50/50 p-2.5 text-xs space-y-1.5">
                  <div className="flex justify-between font-semibold">
                    <span className="text-amber-800">{ap.permission_class}</span>
                    <span className="text-slate-600">{ap.status}</span>
                  </div>
                  <p className="text-slate-700">{ap.reason}</p>
                  {ap.action && <details><summary>{isAr ? "تفاصيل الإجراء" : "Action details"}</summary><p dir="auto">{ap.action.objective}</p><pre dir="ltr" className="whitespace-pre-wrap break-all">{JSON.stringify(ap.action.input, null, 2)}</pre></details>}
                  {ap.status === "Pending" && ap.action_digest && (
                    <div className="flex gap-2">
                      <button
                        onClick={() => handleApproval(ap, "Approved")}
                        className="rounded bg-emerald-600 px-2.5 py-1 text-white hover:bg-emerald-700"
                      >
                        {isAr ? "موافقة" : "Approve"}
                      </button>
                      <button
                        onClick={() => handleApproval(ap, "Rejected")}
                        className="rounded bg-red-600 px-2.5 py-1 text-white hover:bg-red-700"
                      >
                        {isAr ? "رفض" : "Reject"}
                      </button>
                    </div>
                  )}
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="mb-3 text-base font-semibold text-slate-900">
              {isAr ? "سجل التدقيق والأحداث" : "Audit Events"}
            </h2>
            <div className="space-y-1.5 max-h-48 overflow-y-auto">
              {audits.slice(0, 12).map((ev) => (
                <div key={ev.id} className="flex items-center justify-between border-b border-slate-100 pb-1 text-xs">
                  <span className="text-slate-700 font-medium">{ev.event_type}</span>
                  <span className="text-slate-500">{ev.outcome}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </section>
    </div>
  );
}

export default function CommandCenterPage() {
  return (
    <AppShell
      titleAr="مركز القيادة"
      titleEn="Command Center"
      subtitleAr="الحالة التشغيلية الحية من قاعدة البيانات وبوابة Ollama المحلية"
      subtitleEn="Live operational state from PostgreSQL and local Ollama gateway"
    >
      <CommandCenterContent />
    </AppShell>
  );
}
