"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface CompanyItem {
  id: string;
  name: string;
  industry: string;
  mission: string;
  organization_id: string;
  status: string;
}

interface AnalyticsData {
  company: CompanyItem;
  org_summary: { departments: number; teams: number; assigned_agents: number };
  objectives_count: number;
  kpis: { id: string; name: string; target_value: number; current_value: number; unit: string }[];
  avg_kpi_progress_pct: number;
  workflows_count: number;
  tasks_total: number;
  tasks_completed: number;
}

interface AgentOpt {
  id: string;
  name: string;
}

function CompaniesContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [companies, setCompanies] = useState<CompanyItem[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [analytics, setAnalytics] = useState<AnalyticsData | null>(null);
  const [workflows, setWorkflows] = useState<{ id: string; name: string; status: string }[]>([]);
  const [agents, setAgents] = useState<AgentOpt[]>([]);

  const [name, setName] = useState("");
  const [industry, setIndustry] = useState("software");
  const [mission, setMission] = useState("");
  const [kpiName, setKpiName] = useState("");
  const [wfName, setWfName] = useState("");
  const [wfAgentId, setWfAgentId] = useState("");

  const loadBase = useCallback(async () => {
    const [cRes, aRes] = await Promise.all([
      fetch(`${API_URL}/api/v1/companies`),
      fetch(`${API_URL}/api/v1/agents`),
    ]);
    if (cRes.ok) {
      const cList: CompanyItem[] = await cRes.json();
      setCompanies(cList);
      if (cList.length > 0 && !selectedId) setSelectedId(cList[0].id);
    }
    if (aRes.ok) {
      const aList: AgentOpt[] = await aRes.json();
      setAgents(aList);
      if (aList.length > 0 && !wfAgentId) setWfAgentId(aList[0].id);
    }
  }, [selectedId, wfAgentId]);

  const loadCompanyDetails = useCallback(async (id: string) => {
    if (!id) return;
    const [anRes, wfRes] = await Promise.all([
      fetch(`${API_URL}/api/v1/companies/${id}/analytics`),
      fetch(`${API_URL}/api/v1/companies/${id}/workflows`),
    ]);
    if (anRes.ok) setAnalytics(await anRes.json());
    if (wfRes.ok) setWorkflows(await wfRes.json());
  }, []);

  useEffect(() => {
    loadBase();
  }, [loadBase]);

  useEffect(() => {
    if (selectedId) loadCompanyDetails(selectedId);
  }, [selectedId, loadCompanyDetails]);

  const handleCreateCompany = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    const res = await fetch(`${API_URL}/api/v1/companies`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: name.trim(), industry, mission }),
    });
    if (res.ok) {
      const created = await res.json();
      setName("");
      setMission("");
      setSelectedId(created.id);
      await loadBase();
    }
  };

  return (
    <div className="space-y-6">
      <form onSubmit={handleCreateCompany} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm grid grid-cols-1 gap-3 md:grid-cols-4">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder={isAr ? "اسم الشركة الافتراضية" : "Company name"} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
        <input value={industry} onChange={(e) => setIndustry(e.target.value)} placeholder={isAr ? "القطاع" : "Industry"} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
        <input value={mission} onChange={(e) => setMission(e.target.value)} placeholder={isAr ? "رسالة الشركة..." : "Mission..."} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" />
        <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">{isAr ? "إنشاء شركة افتراضية" : "Create Company"}</button>
      </form>

      {companies.length > 0 && (
        <div className="flex items-center gap-3">
          <select value={selectedId} onChange={(e) => setSelectedId(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
            {companies.map((c) => <option key={c.id} value={c.id}>{c.name} ({c.industry})</option>)}
          </select>
        </div>
      )}

      {analytics && (
        <div className="space-y-6">
          <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">{isAr ? "الأقسام" : "Departments"}</div>
              <div className="mt-1 text-2xl font-bold">{analytics.org_summary.departments}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">{isAr ? "تقدم مؤشرات الأداء" : "KPI Progress"}</div>
              <div className="mt-1 text-2xl font-bold text-blue-600">{analytics.avg_kpi_progress_pct}%</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">{isAr ? "سير العمل" : "Workflows"}</div>
              <div className="mt-1 text-2xl font-bold">{analytics.workflows_count}</div>
            </div>
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
              <div className="text-xs text-slate-500">{isAr ? "المهام المكتملة" : "Completed Tasks"}</div>
              <div className="mt-1 text-2xl font-bold text-emerald-600">{analytics.tasks_completed} / {analytics.tasks_total}</div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
              <h2 className="text-base font-semibold">{isAr ? "مؤشرات الأداء (KPIs)" : "KPIs"}</h2>
              <div className="flex gap-2">
                <input value={kpiName} onChange={(e) => setKpiName(e.target.value)} placeholder={isAr ? "اسم المؤشر" : "KPI name"} className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
                <button
                  type="button"
                  onClick={async () => {
                    if (!kpiName.trim()) return;
                    await fetch(`${API_URL}/api/v1/companies/${selectedId}/kpis`, {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({ name: kpiName.trim(), target_value: 100, current_value: 25 }),
                    });
                    setKpiName("");
                    await loadCompanyDetails(selectedId);
                  }}
                  className="rounded-lg bg-slate-900 px-3 py-1.5 text-xs text-white"
                >
                  {isAr ? "إضافة مؤشر" : "Add KPI"}
                </button>
              </div>
              {analytics.kpis.map((k) => (
                <div key={k.id} className="rounded border border-slate-200 bg-slate-50 p-2.5 text-xs flex justify-between">
                  <span className="font-semibold">{k.name}</span>
                  <span>{k.current_value} / {k.target_value} {k.unit}</span>
                </div>
              ))}
            </div>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
              <h2 className="text-base font-semibold">{isAr ? "سير العمل التشغيلي" : "Operational Workflows"}</h2>
              <div className="flex flex-wrap gap-2">
                <input value={wfName} onChange={(e) => setWfName(e.target.value)} placeholder={isAr ? "اسم سير العمل" : "Workflow name"} className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
                <select value={wfAgentId} onChange={(e) => setWfAgentId(e.target.value)} className="rounded-lg border border-slate-300 px-2 py-1.5 text-sm">
                  {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
                </select>
                <button
                  type="button"
                  onClick={async () => {
                    if (!wfName.trim() || !wfAgentId) return;
                    await fetch(`${API_URL}/api/v1/companies/${selectedId}/workflows`, {
                      method: "POST",
                      headers: { "Content-Type": "application/json" },
                      body: JSON.stringify({
                        name: wfName.trim(),
                        steps: [{ title: "Execute", objective: `Run ${wfName.trim()}`, agent_id: wfAgentId }],
                      }),
                    });
                    setWfName("");
                    await loadCompanyDetails(selectedId);
                  }}
                  className="rounded-lg bg-blue-600 px-3 py-1.5 text-xs text-white"
                >
                  {isAr ? "إنشاء" : "Create"}
                </button>
              </div>
              {workflows.map((w) => (
                <div key={w.id} className="flex items-center justify-between rounded border border-slate-200 bg-slate-50 p-2.5 text-xs">
                  <span className="font-semibold">{w.name} ({w.status})</span>
                  <button
                    type="button"
                    onClick={async () => {
                      await fetch(`${API_URL}/api/v1/companies/workflows/${w.id}/run`, { method: "POST" });
                      await loadCompanyDetails(selectedId);
                    }}
                    className="rounded bg-emerald-600 px-2.5 py-1 text-white"
                  >
                    {isAr ? "تشغيل" : "Run"}
                  </button>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function CompaniesPage() {
  return (
    <AppShell
      titleAr="الشركات الافتراضية"
      titleEn="Virtual Companies"
      subtitleAr="مصنع الشركات الافتراضية: ملفات الشركات، الأهداف، مؤشرات الأداء، وسير العمل التشغيلي"
      subtitleEn="Virtual Company Factory: profiles, objectives, KPIs, and operational workflows"
    >
      <CompaniesContent />
    </AppShell>
  );
}
