"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface PolicyItem {
  id: string;
  name: string;
  allowed_classes: string[];
  requires_approval_classes: string[];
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

interface AgentOpt {
  id: string;
  name: string;
}

function GovernanceContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [policies, setPolicies] = useState<PolicyItem[]>([]);
  const [approvals, setApprovals] = useState<ApprovalItem[]>([]);
  const [agents, setAgents] = useState<AgentOpt[]>([]);
  const [stopAgentId, setStopAgentId] = useState("");
  const [msg, setMsg] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    const [pRes, apRes, aRes] = await Promise.all([
      fetch(`${API_URL}/api/v1/governance/policies`),
      fetch(`${API_URL}/approvals`),
      fetch(`${API_URL}/api/v1/agents`),
    ]);
    if (pRes.ok) setPolicies(await pRes.json());
    if (apRes.ok) setApprovals(await apRes.json());
    if (aRes.ok) {
      const aList: AgentOpt[] = await aRes.json();
      setAgents(aList);
      if (aList.length > 0 && !stopAgentId) setStopAgentId(aList[0].id);
    }
  }, [stopAgentId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const toggleEmergencyStop = async (stop: boolean) => {
    if (!stopAgentId) return;
    if (stop && !window.confirm(isAr ? "تأكيد تفعيل الإيقاف الطارئ لهذا الوكيل؟" : "Confirm emergency stop?")) return;
    const res = await fetch(`${API_URL}/api/v1/governance/emergency-stop`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ agent_id: stopAgentId, stop, reason: "Operator action" }),
    });
    if (res.ok) setMsg(stop ? (isAr ? "تم تفعيل الإيقاف الطارئ" : "Emergency stop activated") : (isAr ? "تم رفع الإيقاف الطارئ" : "Emergency stop cleared"));
  };

  const decide = async (approval: ApprovalItem, decision: "Approved" | "Rejected") => {
    const res = await fetch(`${API_URL}/approvals/${approval.id}/decide`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision, action_digest: approval.action_digest }),
    });
    if (!res.ok) { const result = await res.json(); setMsg(result.detail || "Approval failed"); return; }
    await loadAll();
  };

  return (
    <div className="space-y-6">
      {msg && <div className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">{msg}</div>}

      <div className="rounded-xl border border-red-200 bg-white p-5 shadow-sm flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-slate-900">{isAr ? "الإيقاف الطارئ للوكيل (Emergency Stop)" : "Agent Emergency Stop"}</h2>
          <p className="text-xs text-slate-500">{isAr ? "يمنع بدء أدوات وتوليد جديد ويعيد فحص العمل الجاري عند نقاط التحقق." : "Blocks new tools and generation, and checks running work at cooperative checkpoints."}</p>
        </div>
        <div className="flex gap-2">
          <select value={stopAgentId} onChange={(e) => setStopAgentId(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
            {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
          </select>
          <button onClick={() => toggleEmergencyStop(true)} className="rounded-lg bg-red-600 px-3 py-1.5 text-xs font-semibold text-white">{isAr ? "إيقاف طارئ" : "Stop"}</button>
          <button onClick={() => toggleEmergencyStop(false)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-xs font-semibold text-slate-700">{isAr ? "استئناف" : "Clear"}</button>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-slate-900">{isAr ? `طلبات الموافقة (${approvals.length})` : `Approval Requests (${approvals.length})`}</h2>
          {approvals.map((ap) => (
            <div key={ap.id} className="rounded-lg border border-amber-200 bg-amber-50/40 p-3 text-xs space-y-1.5">
              <div className="flex justify-between font-semibold">
                <span className="text-amber-800">{ap.permission_class} · {ap.tool_name}</span>
                <span>{ap.status}</span>
              </div>
              <p className="text-slate-700">{ap.reason}</p>
              {ap.action && <details><summary>{isAr ? "تفاصيل الإجراء" : "Action details"}</summary><p dir="auto">{ap.action.objective}</p><pre dir="ltr" className="whitespace-pre-wrap break-all">{JSON.stringify(ap.action.input, null, 2)}</pre></details>}
              {ap.status === "Pending" && ap.action_digest && (
                <div className="flex gap-2">
                  <button onClick={() => decide(ap, "Approved")} className="rounded bg-emerald-600 px-2.5 py-1 text-white">{isAr ? "موافقة" : "Approve"}</button>
                  <button onClick={() => decide(ap, "Rejected")} className="rounded bg-red-600 px-2.5 py-1 text-white">{isAr ? "رفض" : "Reject"}</button>
                </div>
              )}
            </div>
          ))}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-slate-900">{isAr ? `سياسات الصلاحيات (${policies.length})` : `Permission Policies (${policies.length})`}</h2>
          {policies.map((p) => (
            <div key={p.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
              <div className="font-semibold text-slate-900">{p.name}</div>
              <div className="text-slate-600 mt-1">Allowed: {p.allowed_classes.join(", ")}</div>
              <div className="text-amber-700">Approval Required: {p.requires_approval_classes.join(", ")}</div>
            </div>
          ))}
          {policies.length === 0 && <p className="text-sm text-slate-400">{isAr ? "تُطبق السياسة الافتراضية الآمنة" : "Default safe policy active"}</p>}
        </div>
      </div>
    </div>
  );
}

export default function GovernancePage() {
  return (
    <AppShell
      titleAr="الحوكمة"
      titleEn="Governance"
      subtitleAr="سياسات الصلاحيات، بوابة الموافقات البشرية، والإيقاف الطارئ"
      subtitleEn="Permission policies, human approval gates, and emergency stop"
    >
      <GovernanceContent />
    </AppShell>
  );
}
