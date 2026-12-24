"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface AgentItem {
  id: string;
  name: string;
  role: string;
}

interface OrgItem {
  id: string;
  name: string;
}

interface HandoffItem {
  id: string;
  task_id: string;
  from_agent_id: string;
  to_agent_id: string;
  status: string;
  contract_payload: { objective?: string };
  result_payload: { text?: string } | null;
}

function CollaborationContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [agents, setAgents] = useState<AgentItem[]>([]);
  const [orgs, setOrgs] = useState<OrgItem[]>([]);
  const [handoffs, setHandoffs] = useState<HandoffItem[]>([]);

  const [fromAgent, setFromAgent] = useState("");
  const [toAgent, setToAgent] = useState("");
  const [title, setTitle] = useState("");
  const [objective, setObjective] = useState("");

  const [execAgent, setExecAgent] = useState("");
  const [execOrg, setExecOrg] = useState("");
  const [goal, setGoal] = useState("");

  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    const [aRes, oRes, hRes] = await Promise.all([
      fetch(`${API_URL}/api/v1/agents`),
      fetch(`${API_URL}/api/v1/organizations`),
      fetch(`${API_URL}/api/v1/orchestration/handoffs`),
    ]);
    if (aRes.ok) {
      const aList: AgentItem[] = await aRes.json();
      setAgents(aList);
      if (aList.length > 0) {
        if (!fromAgent) setFromAgent(aList[0].id);
        if (!execAgent) setExecAgent(aList[0].id);
        if (!toAgent) setToAgent(aList[aList.length > 1 ? 1 : 0].id);
      }
    }
    if (oRes.ok) {
      const oList: OrgItem[] = await oRes.json();
      setOrgs(oList);
      if (oList.length > 0 && !execOrg) setExecOrg(oList[0].id);
    }
    if (hRes.ok) setHandoffs(await hRes.json());
  }, [fromAgent, toAgent, execAgent, execOrg]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleDelegate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    const res = await fetch(`${API_URL}/api/v1/orchestration/delegate`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        from_agent_id: fromAgent,
        to_agent_id: toAgent,
        title: title.trim(),
        objective: objective.trim(),
        require_reporting_link: true,
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErr(data.detail || "Delegation failed");
      return;
    }
    setTitle("");
    setObjective("");
    setMsg(isAr ? `تم تفويض المهمة بنجاح (عمق التفويض: ${data.delegation_depth})` : `Delegated (depth: ${data.delegation_depth})`);
    await loadAll();
  };

  const handleExecPlan = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    const res = await fetch(`${API_URL}/api/v1/orchestration/executive/plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        executive_agent_id: execAgent,
        organization_id: execOrg,
        strategic_goal: goal.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErr(data.detail || "Executive plan failed");
      return;
    }
    setGoal("");
    setMsg(isAr ? `أنشأ المدير التنفيذي خطة تشغيلية ووزع ${data.delegated_tasks.length} مهام` : `Executive plan created (${data.delegated_tasks.length} subtasks)`);
    await loadAll();
  };

  return (
    <div className="space-y-6">
      {err && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{err}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{msg}</div>}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <form onSubmit={handleDelegate} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-slate-900">{isAr ? "تفويض مهمة (من مدير إلى موظف)" : "Manager-to-Employee Delegation"}</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <select value={fromAgent} onChange={(e) => setFromAgent(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
              {agents.map((a) => <option key={a.id} value={a.id}>{isAr ? "من: " : "From: "}{a.name}</option>)}
            </select>
            <select value={toAgent} onChange={(e) => setToAgent(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
              {agents.map((a) => <option key={a.id} value={a.id}>{isAr ? "إلى: " : "To: "}{a.name}</option>)}
            </select>
          </div>
          <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={isAr ? "عنوان المهمة المفوضة" : "Delegated task title"} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <textarea value={objective} onChange={(e) => setObjective(e.target.value)} placeholder={isAr ? "الهدف وعقد التسليم..." : "Objective & handoff contract..."} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm h-20" required />
          <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">{isAr ? "إرسال التفويض" : "Delegate"}</button>
        </form>

        <form onSubmit={handleExecPlan} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-slate-900">{isAr ? "الإدارة التنفيذية الهجينة (تخطيط وتوزيع)" : "Hybrid Executive Plan"}</h2>
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <select value={execAgent} onChange={(e) => setExecAgent(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
              {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </select>
            <select value={execOrg} onChange={(e) => setExecOrg(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
              {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          </div>
          <textarea value={goal} onChange={(e) => setGoal(e.target.value)} placeholder={isAr ? "الهدف الاستراتيجي المعتمد..." : "Approved strategic goal..."} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm h-28" required />
          <button type="submit" className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white hover:bg-slate-800">{isAr ? "توليد خطة وتوزيعها" : "Generate & Delegate Plan"}</button>
        </form>
      </div>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900">{isAr ? `سجل التسليمات (${handoffs.length})` : `Handoffs (${handoffs.length})`}</h2>
        <div className="space-y-2">
          {handoffs.map((h) => (
            <div key={h.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
              <div className="flex justify-between font-semibold">
                <span>task: {h.task_id.slice(0, 8)}…</span>
                <span className="text-blue-700">{h.status}</span>
              </div>
              {h.contract_payload?.objective && <p className="text-slate-600">{h.contract_payload.objective}</p>}
              {h.result_payload?.text && <p className="text-emerald-700">{h.result_payload.text}</p>}
            </div>
          ))}
          {handoffs.length === 0 && <p className="text-sm text-slate-400">{isAr ? "لا توجد تسليمات بعد" : "No handoffs yet"}</p>}
        </div>
      </div>
    </div>
  );
}

export default function CollaborationPage() {
  return (
    <AppShell
      titleAr="التعاون والتفويض"
      titleEn="Collaboration"
      subtitleAr="التفويض المنضبط، عقود التسليم، والمدير التنفيذي الهجين"
      subtitleEn="Authorized delegation, handoff contracts, and hybrid executive planning"
    >
      <CollaborationContent />
    </AppShell>
  );
}
