"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface OrgItem {
  id: string;
  name: string;
  description: string;
}

interface OrgChart {
  organization: OrgItem;
  departments: { id: string; name: string }[];
  teams: { id: string; name: string; department_id: string | null }[];
  positions: { id: string; title: string; level: string; is_manager: boolean }[];
  assignments: { id: string; agent_name: string; agent_role: string; department_id: string | null; team_id: string | null }[];
  reporting_relationships: { id: string; manager_name: string; subordinate_name: string; relationship_type: string }[];
}

interface AgentOpt {
  id: string;
  name: string;
}

function OrganizationContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [orgs, setOrgs] = useState<OrgItem[]>([]);
  const [selectedOrgId, setSelectedOrgId] = useState("");
  const [chart, setChart] = useState<OrgChart | null>(null);
  const [agents, setAgents] = useState<AgentOpt[]>([]);

  const [orgName, setOrgName] = useState("");
  const [deptName, setDeptName] = useState("");
  const [teamName, setTeamName] = useState("");
  const [posTitle, setPosTitle] = useState("");
  const [assignAgentId, setAssignAgentId] = useState("");
  const [managerId, setManagerId] = useState("");
  const [subId, setSubId] = useState("");
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadBase = useCallback(async () => {
    const [oRes, aRes] = await Promise.all([
      fetch(`${API_URL}/api/v1/organizations`),
      fetch(`${API_URL}/api/v1/agents`),
    ]);
    if (oRes.ok) {
      const list: OrgItem[] = await oRes.json();
      setOrgs(list);
      if (list.length > 0 && !selectedOrgId) setSelectedOrgId(list[0].id);
    }
    if (aRes.ok) {
      const aList: AgentOpt[] = await aRes.json();
      setAgents(aList);
      if (aList.length > 0) {
        if (!assignAgentId) setAssignAgentId(aList[0].id);
        if (!managerId) setManagerId(aList[0].id);
        if (!subId) setSubId(aList[aList.length > 1 ? 1 : 0].id);
      }
    }
  }, [selectedOrgId, assignAgentId, managerId, subId]);

  const loadChart = useCallback(async (id: string) => {
    if (!id) return;
    const res = await fetch(`${API_URL}/api/v1/organizations/${id}/chart`);
    if (res.ok) setChart(await res.json());
  }, []);

  useEffect(() => {
    loadBase();
  }, [loadBase]);

  useEffect(() => {
    if (selectedOrgId) loadChart(selectedOrgId);
  }, [selectedOrgId, loadChart]);

  const postAndReload = async (url: string, body: unknown) => {
    setErrorMsg(null);
    const res = await fetch(url, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await res.json();
    if (!res.ok) {
      setErrorMsg(data.detail || "Operation failed");
      return false;
    }
    await loadBase();
    if (selectedOrgId) await loadChart(selectedOrgId);
    return true;
  };

  return (
    <div className="space-y-6">
      {errorMsg && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>}

      {/* Create Org & Select */}
      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex gap-2">
          <input
            value={orgName}
            onChange={(e) => setOrgName(e.target.value)}
            placeholder={isAr ? "اسم منظمة جديدة..." : "New organization name..."}
            className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
          />
          <button
            type="button"
            onClick={async () => {
              if (!orgName.trim()) return;
              const ok = await postAndReload(`${API_URL}/api/v1/organizations`, { name: orgName.trim() });
              if (ok) setOrgName("");
            }}
            className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
          >
            {isAr ? "إنشاء منظمة" : "Create Org"}
          </button>
        </div>
        <select
          value={selectedOrgId}
          onChange={(e) => setSelectedOrgId(e.target.value)}
          className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
        >
          <option value="">{isAr ? "اختر منظمة..." : "Select organization..."}</option>
          {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
        </select>
      </div>

      {selectedOrgId && (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
          {/* Builders */}
          <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
            <h2 className="text-base font-semibold text-slate-900">{isAr ? "بناء الهيكل" : "Structure Builder"}</h2>
            <div className="flex gap-2">
              <input value={deptName} onChange={(e) => setDeptName(e.target.value)} placeholder={isAr ? "اسم القسم" : "Department"} className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              <button type="button" onClick={async () => { if (deptName.trim() && await postAndReload(`${API_URL}/api/v1/organizations/${selectedOrgId}/departments`, { name: deptName.trim() })) setDeptName(""); }} className="rounded-lg bg-slate-800 px-3 py-2 text-xs text-white">{isAr ? "إضافة قسم" : "Add Dept"}</button>
            </div>
            <div className="flex gap-2">
              <input value={teamName} onChange={(e) => setTeamName(e.target.value)} placeholder={isAr ? "اسم الفريق" : "Team"} className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              <button type="button" onClick={async () => { if (teamName.trim() && await postAndReload(`${API_URL}/api/v1/organizations/${selectedOrgId}/teams`, { name: teamName.trim() })) setTeamName(""); }} className="rounded-lg bg-slate-800 px-3 py-2 text-xs text-white">{isAr ? "إضافة فريق" : "Add Team"}</button>
            </div>
            <div className="flex gap-2">
              <input value={posTitle} onChange={(e) => setPosTitle(e.target.value)} placeholder={isAr ? "المسمى الوظيفي" : "Position title"} className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" />
              <button type="button" onClick={async () => { if (posTitle.trim() && await postAndReload(`${API_URL}/api/v1/organizations/${selectedOrgId}/positions`, { title: posTitle.trim() })) setPosTitle(""); }} className="rounded-lg bg-slate-800 px-3 py-2 text-xs text-white">{isAr ? "إضافة منصب" : "Add Position"}</button>
            </div>
            <div className="flex gap-2 pt-2 border-t border-slate-100">
              <select value={assignAgentId} onChange={(e) => setAssignAgentId(e.target.value)} className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm">
                {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
              </select>
              <button type="button" onClick={() => postAndReload(`${API_URL}/api/v1/organizations/${selectedOrgId}/assignments`, { agent_id: assignAgentId })} className="rounded-lg bg-emerald-600 px-3 py-2 text-xs font-semibold text-white">{isAr ? "تعيين الوكيل" : "Assign Agent"}</button>
            </div>
            <div className="flex flex-wrap gap-2 pt-2 border-t border-slate-100">
              <select value={managerId} onChange={(e) => setManagerId(e.target.value)} className="flex-1 rounded-lg border border-slate-300 px-2 py-2 text-xs">
                {agents.map((a) => <option key={a.id} value={a.id}>{isAr ? "مدير: " : "Mgr: "}{a.name}</option>)}
              </select>
              <select value={subId} onChange={(e) => setSubId(e.target.value)} className="flex-1 rounded-lg border border-slate-300 px-2 py-2 text-xs">
                {agents.map((a) => <option key={a.id} value={a.id}>{isAr ? "مرؤوس: " : "Sub: "}{a.name}</option>)}
              </select>
              <button type="button" onClick={() => postAndReload(`${API_URL}/api/v1/organizations/${selectedOrgId}/reporting`, { manager_agent_id: managerId, subordinate_agent_id: subId })} className="rounded-lg bg-blue-600 px-3 py-2 text-xs font-semibold text-white">{isAr ? "ربط إشراف" : "Link"}</button>
            </div>
          </div>

          {/* Visual Org Chart */}
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <h2 className="text-base font-semibold text-slate-900">
              {isAr ? "المخطط التنظيمي المباشر" : "Live Organization Chart"}
            </h2>
            {chart && (
              <div className="space-y-3 text-xs">
                <div className="flex flex-wrap gap-2">
                  {chart.departments.map((d) => (
                    <span key={d.id} className="rounded-lg bg-blue-50 border border-blue-200 px-3 py-1 font-medium text-blue-800">{d.name}</span>
                  ))}
                  {chart.teams.map((t) => (
                    <span key={t.id} className="rounded-lg bg-emerald-50 border border-emerald-200 px-3 py-1 font-medium text-emerald-800">{t.name}</span>
                  ))}
                </div>
                <div>
                  <div className="font-semibold text-slate-700 mb-1">{isAr ? "الوكلاء المعينون:" : "Assigned Agents:"}</div>
                  {chart.assignments.map((a) => (
                    <div key={a.id} className="rounded border border-slate-200 bg-slate-50 px-3 py-1.5 mb-1">
                      <strong>{a.agent_name}</strong> — {a.agent_role}
                    </div>
                  ))}
                </div>
                <div>
                  <div className="font-semibold text-slate-700 mb-1">{isAr ? "علاقات الإشراف (خالية من الدوائر):" : "Reporting Edges:"}</div>
                  {chart.reporting_relationships.map((r) => (
                    <div key={r.id} className="rounded border border-slate-200 bg-slate-50 px-3 py-1.5 mb-1">
                      {r.manager_name} ➔ {r.subordinate_name}
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function OrganizationPage() {
  return (
    <AppShell
      titleAr="الهيكل التنظيمي"
      titleEn="Organization"
      subtitleAr="إدارة المنظمات، الأقسام، الفرق، المناصب، وعلاقات الإشراف الخالية من الدوائر"
      subtitleEn="Manage organizations, departments, teams, positions, and cycle-free reporting"
    >
      <OrganizationContent />
    </AppShell>
  );
}
