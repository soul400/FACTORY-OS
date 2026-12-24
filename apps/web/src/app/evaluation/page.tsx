"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface EvalItem {
  id: string;
  name: string;
  target_type: string;
  target_id: string;
}

interface RunResult {
  run_id: string;
  evaluation_name: string;
  target_type: string;
  evaluator_type: string;
  summary_score: number;
  metrics: { metric_name: string; score: number; evidence: string; notes: string }[];
}

interface AgentOpt {
  id: string;
  name: string;
}

function EvaluationContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [evals, setEvals] = useState<EvalItem[]>([]);
  const [results, setResults] = useState<RunResult[]>([]);
  const [agents, setAgents] = useState<AgentOpt[]>([]);
  const [name, setName] = useState("");
  const [targetId, setTargetId] = useState("");

  const loadAll = useCallback(async () => {
    const [eRes, rRes, aRes] = await Promise.all([
      fetch(`${API_URL}/api/v1/evaluations`),
      fetch(`${API_URL}/api/v1/evaluations/results`),
      fetch(`${API_URL}/api/v1/agents`),
    ]);
    if (eRes.ok) setEvals(await eRes.json());
    if (rRes.ok) setResults(await rRes.json());
    if (aRes.ok) {
      const aList: AgentOpt[] = await aRes.json();
      setAgents(aList);
      if (aList.length > 0 && !targetId) setTargetId(aList[0].id);
    }
  }, [targetId]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim() || !targetId) return;
    await fetch(`${API_URL}/api/v1/evaluations`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: name.trim(), target_type: "agent", target_id: targetId }),
    });
    setName("");
    await loadAll();
  };

  const runAuto = async (id: string) => {
    await fetch(`${API_URL}/api/v1/evaluations/${id}/run`, { method: "POST" });
    await loadAll();
  };

  const recordHuman = async (id: string) => {
    const scoreStr = window.prompt(isAr ? "أدخل درجة المراجعة البشرية (0-100):" : "Enter human review score (0-100):", "90");
    if (!scoreStr) return;
    await fetch(`${API_URL}/api/v1/evaluations/${id}/record`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        evaluator_type: "human_review",
        metric_name: "human_quality_score",
        score: Number(scoreStr),
        notes: "Operator review",
      }),
    });
    await loadAll();
  };

  return (
    <div className="space-y-6">
      <form onSubmit={handleCreate} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm flex flex-wrap gap-3">
        <input value={name} onChange={(e) => setName(e.target.value)} placeholder={isAr ? "اسم التقييم..." : "Evaluation name..."} className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
        <select value={targetId} onChange={(e) => setTargetId(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
          {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">{isAr ? "إنشاء تقييم" : "Create Evaluation"}</button>
      </form>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-slate-900">{isAr ? `قوالب التقييم (${evals.length})` : `Evaluations (${evals.length})`}</h2>
          {evals.map((ev) => (
            <div key={ev.id} className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm">
              <span className="font-semibold">{ev.name}</span>
              <div className="flex gap-2 text-xs">
                <button onClick={() => runAuto(ev.id)} className="rounded bg-blue-600 px-2.5 py-1 text-white">{isAr ? "تشغيل قياس آلي" : "Run Automated"}</button>
                <button onClick={() => recordHuman(ev.id)} className="rounded bg-emerald-600 px-2.5 py-1 text-white">{isAr ? "مراجعة بشرية" : "Human Review"}</button>
              </div>
            </div>
          ))}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
          <h2 className="text-base font-semibold text-slate-900">{isAr ? `النتائج المسجلة (${results.length})` : `Recorded Results (${results.length})`}</h2>
          {results.map((r) => (
            <div key={r.run_id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
              <div className="flex justify-between font-semibold">
                <span>{r.evaluation_name}</span>
                <span className="rounded bg-white border border-slate-200 px-2 py-0.5 text-blue-700">{r.evaluator_type} · {r.summary_score}</span>
              </div>
              {r.metrics.map((m) => (
                <div key={m.metric_name} className="text-slate-600">
                  {m.metric_name}: <strong>{m.score}</strong> ({m.evidence || m.notes})
                </div>
              ))}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function EvaluationPage() {
  return (
    <AppShell
      titleAr="التقييم"
      titleEn="Evaluation"
      subtitleAr="قياس الأداء الحقيقي مع الفصل بين القياس الآلي والمراجعة البشرية والتقييم الذاتي"
      subtitleEn="Measurable evaluation separating automated metrics, model checks, and human review"
    >
      <EvaluationContent />
    </AppShell>
  );
}
