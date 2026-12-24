"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface SkillItem {
  id: string;
  slug: string;
  name: string;
  description: string;
  category: string;
  status: string;
  security_status: string;
  is_imported: boolean;
}

interface AgentOpt {
  id: string;
  name: string;
}

function SkillsContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [skills, setSkills] = useState<SkillItem[]>([]);
  const [agents, setAgents] = useState<AgentOpt[]>([]);
  const [selectedAgentId, setSelectedAgentId] = useState("");

  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [instructions, setInstructions] = useState("");
  const [isImportMode, setIsImportMode] = useState(false);

  const [testOutput, setTestOutput] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    const [sRes, aRes] = await Promise.all([
      fetch(`${API_URL}/api/v1/skills`),
      fetch(`${API_URL}/api/v1/agents`),
    ]);
    if (sRes.ok) setSkills(await sRes.json());
    if (aRes.ok) {
      const aList: AgentOpt[] = await aRes.json();
      setAgents(aList);
      if (aList.length > 0 && !selectedAgentId) setSelectedAgentId(aList[0].id);
    }
  }, [selectedAgentId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    setMsg(null);
    const endpoint = isImportMode ? `${API_URL}/api/v1/skills/import/inspect` : `${API_URL}/api/v1/skills`;
    const res = await fetch(endpoint, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        slug: slug.trim(),
        name: name.trim(),
        instructions: instructions.trim(),
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErr(data.detail || "Failed");
      return;
    }
    setSlug("");
    setName("");
    setInstructions("");
    setMsg(
      isImportMode
        ? `${isAr ? "تم استيراد المهارة وتعليقها للمراجعة الأمنية" : "Imported and held for review"} (${data.security_findings?.length || 0} findings)`
        : isAr
          ? "تم تسجيل المهارة بنجاح"
          : "Skill registered"
    );
    await loadAll();
  };

  const handleReview = async (id: string, decision: "approved" | "rejected") => {
    setErr(null);
    const res = await fetch(`${API_URL}/api/v1/skills/${id}/review`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ decision }),
    });
    if (res.ok) await loadAll();
  };

  const handleAssign = async (skillId: string) => {
    if (!selectedAgentId) return;
    setErr(null);
    setMsg(null);
    const res = await fetch(`${API_URL}/api/v1/skills/${skillId}/assign`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ agent_id: selectedAgentId, is_enabled: true }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErr(data.detail || "Assign failed");
      return;
    }
    setMsg(isAr ? "تم ربط المهارة بالوكيل المحدد" : "Skill assigned to agent");
  };

  const handleTest = async (skillId: string) => {
    setErr(null);
    setTestOutput(null);
    const res = await fetch(`${API_URL}/api/v1/skills/${skillId}/test`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ test_input: "أثبت جاهزية هذه المهارة بجملة واحدة." }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErr(data.detail || "Test blocked");
      return;
    }
    setTestOutput(`${data.slug} (v${data.version}): ${data.output}`);
  };

  return (
    <div className="space-y-6">
      {err && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{err}</div>}
      {msg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{msg}</div>}
      {testOutput && <div className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-sm text-blue-900">{testOutput}</div>}

      <form onSubmit={handleSubmit} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <div className="flex items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">
            {isImportMode
              ? isAr ? "استيراد وفحص مهارة خارجية" : "Inspect & Import External Skill"
              : isAr ? "تسجيل مهارة جديدة" : "Register Skill"}
          </h2>
          <label className="flex items-center gap-2 text-xs text-slate-600">
            <input type="checkbox" checked={isImportMode} onChange={(e) => setIsImportMode(e.target.checked)} />
            <span>{isAr ? "وضع الاستيراد الخارجي (فحص أمني)" : "External Import Mode"}</span>
          </label>
        </div>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <input value={slug} onChange={(e) => setSlug(e.target.value)} placeholder="slug (e.g. executive-brief)" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder={isAr ? "اسم المهارة" : "Skill name"} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
        </div>
        <textarea value={instructions} onChange={(e) => setInstructions(e.target.value)} placeholder={isAr ? "تعليمات المهارة..." : "Skill instructions..."} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm h-20" />
        <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">
          {isImportMode ? (isAr ? "فحص واستيراد" : "Inspect & Import") : isAr ? "حفظ المهارة" : "Register Skill"}
        </button>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-slate-900">{isAr ? `مكتبة المهارات (${skills.length})` : `Skills (${skills.length})`}</h2>
          <select value={selectedAgentId} onChange={(e) => setSelectedAgentId(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
            {agents.map((a) => <option key={a.id} value={a.id}>{isAr ? "تعيين للوكيل: " : "Assign to: "}{a.name}</option>)}
          </select>
        </div>

        <div className="space-y-2.5">
          {skills.map((s) => (
            <div key={s.id} className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <div>
                <div className="font-semibold text-slate-900">{s.name} <span className="text-xs text-slate-500">({s.slug})</span></div>
                <div className="text-xs text-slate-600 mt-0.5">
                  {s.status} · security: <strong>{s.security_status}</strong> {s.is_imported ? "· imported" : ""}
                </div>
              </div>
              <div className="flex flex-wrap gap-2 text-xs">
                {s.security_status === "pending_review" && (
                  <>
                    <button onClick={() => handleReview(s.id, "approved")} className="rounded bg-emerald-600 px-2.5 py-1 text-white">{isAr ? "اعتماد أمني" : "Approve"}</button>
                    <button onClick={() => handleReview(s.id, "rejected")} className="rounded bg-red-600 px-2.5 py-1 text-white">{isAr ? "رفض" : "Reject"}</button>
                  </>
                )}
                <button onClick={() => handleAssign(s.id)} className="rounded border border-slate-300 bg-white px-2.5 py-1 text-slate-700 hover:bg-slate-100">{isAr ? "ربط بالوكيل" : "Assign"}</button>
                <button onClick={() => handleTest(s.id)} className="rounded bg-slate-900 px-2.5 py-1 text-white hover:bg-slate-800">{isAr ? "اختبار" : "Test"}</button>
              </div>
            </div>
          ))}
          {skills.length === 0 && <p className="text-sm text-slate-400">{isAr ? "لا توجد مهارات مسجلة بعد" : "No skills registered yet"}</p>}
        </div>
      </div>
    </div>
  );
}

export default function SkillsPage() {
  return (
    <AppShell
      titleAr="المهارات"
      titleEn="Skills"
      subtitleAr="تسجيل المهارات، الفحص الأمني للاستيراد الخارجي، والربط بالوكلاء"
      subtitleEn="Skill registry, security inspection for imports, versioning, and agent assignment"
    >
      <SkillsContent />
    </AppShell>
  );
}
