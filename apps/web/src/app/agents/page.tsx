"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface AgentV1 {
  id: string;
  name: string;
  role: string;
  mission: string;
  model_name: string;
  lifecycle_status: string;
  permission_classes: string[];
}

interface VersionRow {
  id: string;
  version: number;
  spec_snapshot: Record<string, unknown>;
  created_at: string;
}

interface DiffItem {
  field: string;
  from: unknown;
  to: unknown;
}

function AgentsContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [agents, setAgents] = useState<AgentV1[]>([]);
  const [selected, setSelected] = useState<AgentV1 | null>(null);
  const [versions, setVersions] = useState<VersionRow[]>([]);
  const [editRole, setEditRole] = useState("");
  const [editMission, setEditMission] = useState("");
  const [v1, setV1] = useState<number>(1);
  const [v2, setV2] = useState<number>(1);
  const [diffs, setDiffs] = useState<DiffItem[] | null>(null);
  const [msg, setMsg] = useState<string | null>(null);

  const loadAgents = useCallback(async () => {
    const res = await fetch(`${API_URL}/api/v1/agents`);
    if (res.ok) setAgents(await res.json());
  }, []);

  useEffect(() => {
    loadAgents();
  }, [loadAgents]);

  const selectAgent = async (a: AgentV1) => {
    setSelected(a);
    setEditRole(a.role);
    setEditMission(a.mission);
    setDiffs(null);
    setMsg(null);
    const vRes = await fetch(`${API_URL}/api/v1/agents/${a.id}/versions`);
    if (vRes.ok) {
      const vData: VersionRow[] = await vRes.json();
      setVersions(vData);
      if (vData.length >= 2) {
        setV1(vData[vData.length - 1].version);
        setV2(vData[0].version);
      } else if (vData.length === 1) {
        setV1(vData[0].version);
        setV2(vData[0].version);
      }
    }
  };

  const handleUpdate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selected) return;
    const res = await fetch(`${API_URL}/api/v1/agents/${selected.id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ role: editRole, mission: editMission }),
    });
    if (res.ok) {
      const data = await res.json();
      setMsg(isAr ? `تم حفظ الإصدار v${data.version} بنجاح` : `Saved version v${data.version}`);
      await loadAgents();
      await selectAgent(data.agent);
    }
  };

  const handleCompare = async () => {
    if (!selected) return;
    const res = await fetch(`${API_URL}/api/v1/agents/${selected.id}/versions/compare?v1=${v1}&v2=${v2}`);
    if (res.ok) {
      const data = await res.json();
      setDiffs(data.differences);
    }
  };

  const handleRollback = async (ver: number) => {
    if (!selected) return;
    if (!window.confirm(isAr ? `هل تؤكد استعادة الوكيل إلى الإصدار v${ver}؟` : `Confirm rollback to v${ver}?`)) return;
    const res = await fetch(`${API_URL}/api/v1/agents/${selected.id}/rollback/${ver}`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      setMsg(isAr ? `تمت الاستعادة من v${ver} إلى الإصدار الجديد v${data.new_version}` : `Rolled back from v${ver} -> v${data.new_version}`);
      await loadAgents();
      await selectAgent(data.agent);
    }
  };

  const handleActivate = async () => {
    if (!selected) return;
    const res = await fetch(`${API_URL}/api/v1/agents/${selected.id}/activate`, { method: "POST" });
    if (res.ok) {
      const data = await res.json();
      setMsg(isAr ? "تم تفعيل الوكيل بنجاح" : "Agent activated");
      await loadAgents();
      await selectAgent(data);
    }
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
      {/* Agents List */}
      <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
        <h2 className="mb-3 text-base font-semibold text-slate-900">
          {isAr ? `قائمة الوكلاء (${agents.length})` : `Agents (${agents.length})`}
        </h2>
        <div className="space-y-2">
          {agents.map((a) => (
            <button
              key={a.id}
              onClick={() => selectAgent(a)}
              className={`w-full text-start rounded-lg border p-3 transition-colors ${
                selected?.id === a.id
                  ? "border-blue-500 bg-blue-50"
                  : "border-slate-200 bg-slate-50 hover:bg-slate-100"
              }`}
            >
              <div className="flex items-center justify-between">
                <span className="font-semibold text-sm text-slate-900">{a.name}</span>
                <span className="rounded-full bg-white border border-slate-200 px-2 py-0.5 text-xs text-slate-700">
                  {a.lifecycle_status}
                </span>
              </div>
              <div className="text-xs text-slate-500 mt-1">{a.role} · {a.model_name}</div>
            </button>
          ))}
          {agents.length === 0 && <p className="text-sm text-slate-400">{isAr ? "لا يوجد وكلاء" : "No agents"}</p>}
        </div>
      </div>

      {/* Selected Agent Details + Versions */}
      <div className="lg:col-span-2 space-y-6">
        {!selected ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
            {isAr ? "اختر وكيلاً من القائمة لعرض ملفه وإدارة إصداراته" : "Select an agent to inspect and manage versions"}
          </div>
        ) : (
          <>
            {msg && (
              <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">
                {msg}
              </div>
            )}

            <form onSubmit={handleUpdate} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-base font-semibold text-slate-900">
                  {isAr ? `تعديل ملف الوكيل: ${selected.name}` : `Edit Agent: ${selected.name}`}
                </h2>
                {selected.lifecycle_status !== "Active" && (
                  <button
                    type="button"
                    onClick={handleActivate}
                    className="rounded-lg bg-emerald-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-700"
                  >
                    {isAr ? "تفعيل الوكيل" : "Activate"}
                  </button>
                )}
              </div>
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  value={editRole}
                  onChange={(e) => setEditRole(e.target.value)}
                  placeholder={isAr ? "الدور الوظيفي" : "Role"}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  required
                />
                <input
                  value={editMission}
                  onChange={(e) => setEditMission(e.target.value)}
                  placeholder={isAr ? "المهمة / الرسالة" : "Mission"}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              </div>
              <button
                type="submit"
                className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700"
              >
                {isAr ? "حفظ كإصدار جديد" : "Save New Version"}
              </button>
            </form>

            <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
              <h3 className="text-base font-semibold text-slate-900">
                {isAr ? `سجل الإصدارات (${versions.length})` : `Version History (${versions.length})`}
              </h3>
              <div className="flex flex-wrap items-center gap-2">
                <select value={v1} onChange={(e) => setV1(Number(e.target.value))} className="rounded border border-slate-300 px-2 py-1 text-sm">
                  {versions.map((v) => <option key={v.id} value={v.version}>v{v.version}</option>)}
                </select>
                <span className="text-xs text-slate-500">↔</span>
                <select value={v2} onChange={(e) => setV2(Number(e.target.value))} className="rounded border border-slate-300 px-2 py-1 text-sm">
                  {versions.map((v) => <option key={v.id} value={v.version}>v{v.version}</option>)}
                </select>
                <button
                  type="button"
                  onClick={handleCompare}
                  className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
                >
                  {isAr ? "مقارنة الإصدارين" : "Compare Versions"}
                </button>
              </div>

              {diffs !== null && (
                <div className="rounded-lg border border-blue-200 bg-blue-50/50 p-3 text-xs space-y-1">
                  {diffs.length === 0 ? (
                    <span className="text-slate-600">{isAr ? "لا توجد فروقات بين الإصدارين" : "No differences"}</span>
                  ) : (
                    diffs.map((d) => (
                      <div key={d.field} className="text-slate-800">
                        <strong>{d.field}:</strong> {JSON.stringify(d.from)} → {JSON.stringify(d.to)}
                      </div>
                    ))
                  )}
                </div>
              )}

              <div className="space-y-2 max-h-56 overflow-y-auto">
                {versions.map((v) => (
                  <div key={v.id} className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs">
                    <div>
                      <span className="font-bold text-slate-900">v{v.version}</span>
                      <span className="ms-2 text-slate-500">{new Date(v.created_at).toLocaleString()}</span>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleRollback(v.version)}
                      className="rounded border border-amber-300 bg-amber-50 px-2.5 py-1 font-medium text-amber-800 hover:bg-amber-100"
                    >
                      {isAr ? "استعادة هذا الإصدار" : "Rollback"}
                    </button>
                  </div>
                ))}
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  );
}

export default function AgentsPage() {
  return (
    <AppShell
      titleAr="الوكلاء الرقميون"
      titleEn="Digital Agents"
      subtitleAr="إدارة ملفات الوكلاء، تتبع الإصدارات، المقارنة، والاستعادة الآمنة"
      subtitleEn="Manage digital agents, version history, comparison, and safe rollback"
    >
      <AgentsContent />
    </AppShell>
  );
}
