"use client";

import { useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

const STEPS = [
  { ar: "1. الهوية", en: "1. Identity" },
  { ar: "2. الدور والمسؤوليات", en: "2. Role" },
  { ar: "3. الأهداف", en: "3. Goals" },
  { ar: "4. الشخصية والأسلوب", en: "4. Personality & Style" },
  { ar: "5. التعليمات", en: "5. System Instructions" },
  { ar: "6. النموذج المحلي", en: "6. Model" },
  { ar: "7. المهارات", en: "7. Skills" },
  { ar: "8. الأدوات", en: "8. Tools" },
  { ar: "9. الذاكرة", en: "9. Memory" },
  { ar: "10. الصلاحيات", en: "10. Permissions" },
  { ar: "11. التعيين التنظيمي", en: "11. Organization" },
  { ar: "12. الاختبار والتفعيل", en: "12. Test & Activate" },
];

function StudioContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [step, setStep] = useState(0);
  const [models, setModels] = useState<string[]>(["qwen2.5:3b", "qwen3.5:9b"]);
  const [orgs, setOrgs] = useState<{ id: string; name: string }[]>([]);

  const [name, setName] = useState("");
  const [role, setRole] = useState("");
  const [mission, setMission] = useState("");
  const [goalsText, setGoalsText] = useState("");
  const [personality, setPersonality] = useState("");
  const [style, setStyle] = useState("professional");
  const [instructions, setInstructions] = useState("");
  const [modelName, setModelName] = useState("qwen2.5:3b");
  const [tools, setTools] = useState<string[]>(["workspace_read", "system_analyze"]);
  const [permissions, setPermissions] = useState<string[]>(["Read", "Analyze"]);
  const [orgId, setOrgId] = useState("");

  const [createdAgentId, setCreatedAgentId] = useState<string | null>(null);
  const [testPrompt, setTestPrompt] = useState("عرّف عن نفسك ودورك بجملة واحدة.");
  const [testOutput, setTestOutput] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_URL}/models`)
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => {
        if (d?.models?.length) {
          const names = d.models.map((m: { name: string }) => m.name);
          setModels(names);
          setModelName(names[0]);
        }
      })
      .catch(() => {});

    fetch(`${API_URL}/api/v1/organizations`)
      .then((r) => (r.ok ? r.json() : []))
      .then((list) => {
        if (Array.isArray(list)) setOrgs(list);
      })
      .catch(() => {});
  }, []);

  const toggleItem = (arr: string[], setArr: (v: string[]) => void, val: string) => {
    setArr(arr.includes(val) ? arr.filter((x) => x !== val) : [...arr, val]);
  };

  const handleSaveDraft = async () => {
    setErrorMsg(null);
    setStatusMsg(null);
    if (name.trim().length < 2 || role.trim().length < 2) {
      setErrorMsg(isAr ? "اسم الوكيل والدور مطلوبان (حرفان على الأقل)." : "Name and role are required.");
      return;
    }
    const res = await fetch(`${API_URL}/api/v1/agents`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: name.trim(),
        role: role.trim(),
        mission: mission.trim(),
        personality: personality.trim(),
        communication_style: style,
        goals: goalsText.split("\n").map((g) => g.trim()).filter(Boolean),
        system_instructions: instructions.trim(),
        model_name: modelName,
        provider_name: "ollama",
        allowed_tools: tools,
        permission_classes: permissions,
        lifecycle_status: "Configured",
      }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErrorMsg(data.detail || "Failed to save agent");
      return;
    }
    setCreatedAgentId(data.id);
    if (orgId) {
      await fetch(`${API_URL}/api/v1/organizations/${orgId}/assignments`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ agent_id: data.id }),
      });
    }
    setStatusMsg(isAr ? "تم حفظ مسودة الوكيل بنجاح (جاهز للاختبار الآمن)" : "Agent saved in Configured state.");
  };

  const handleSafeTest = async () => {
    if (!createdAgentId) return;
    setErrorMsg(null);
    const res = await fetch(`${API_URL}/api/v1/agents/${createdAgentId}/test`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ prompt: testPrompt }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErrorMsg(data.detail || "Safe test failed");
      return;
    }
    setTestOutput(data.output);
    setStatusMsg(isAr ? `نجح الاختبار الآمن (${data.duration_ms} ms)` : `Safe test passed (${data.duration_ms} ms)`);
  };

  const handleActivate = async () => {
    if (!createdAgentId) return;
    setErrorMsg(null);
    const res = await fetch(`${API_URL}/api/v1/agents/${createdAgentId}/activate`, { method: "POST" });
    const data = await res.json();
    if (!res.ok) {
      setErrorMsg(data.detail || "Activation failed");
      return;
    }
    setStatusMsg(isAr ? "تم تفعيل الوكيل وأصبح Active!" : "Agent is now Active!");
  };

  return (
    <div className="grid grid-cols-1 gap-6 lg:grid-cols-4">
      {/* 12 Steps Nav */}
      <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm space-y-1">
        {STEPS.map((s, idx) => (
          <button
            key={s.en}
            type="button"
            onClick={() => setStep(idx)}
            className={`w-full text-start rounded-lg px-3 py-2 text-xs font-medium transition-colors ${
              step === idx ? "bg-blue-50 text-blue-700 border border-blue-200" : "text-slate-600 hover:bg-slate-50"
            }`}
          >
            {isAr ? s.ar : s.en}
          </button>
        ))}
      </div>

      {/* Step Content */}
      <div className="lg:col-span-3 space-y-4">
        {errorMsg && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{errorMsg}</div>}
        {statusMsg && <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-700">{statusMsg}</div>}

        <div className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm space-y-4">
          <h2 className="text-base font-bold text-slate-900">{isAr ? STEPS[step].ar : STEPS[step].en}</h2>

          {step === 0 && (
            <input
              value={name}
              onChange={(e) => setName(e.target.value)}
              placeholder={isAr ? "الاسم الفريد للوكيل (مثال: hr-lead-01)" : "Unique agent name"}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
          )}
          {step === 1 && (
            <div className="space-y-3">
              <input
                value={role}
                onChange={(e) => setRole(e.target.value)}
                placeholder={isAr ? "الدور الوظيفي" : "Role"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <textarea
                value={mission}
                onChange={(e) => setMission(e.target.value)}
                placeholder={isAr ? "المهمة والمسؤوليات..." : "Mission & responsibilities..."}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm h-24"
              />
            </div>
          )}
          {step === 2 && (
            <textarea
              value={goalsText}
              onChange={(e) => setGoalsText(e.target.value)}
              placeholder={isAr ? "هدف واحد في كل سطر..." : "One goal per line..."}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm h-28"
            />
          )}
          {step === 3 && (
            <div className="space-y-3">
              <input
                value={personality}
                onChange={(e) => setPersonality(e.target.value)}
                placeholder={isAr ? "سمات الشخصية (مثال: دقيق، تحليلي)" : "Personality traits"}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <select value={style} onChange={(e) => setStyle(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
                <option value="professional">Professional</option>
                <option value="concise">Concise</option>
                <option value="executive">Executive</option>
              </select>
            </div>
          )}
          {step === 4 && (
            <textarea
              value={instructions}
              onChange={(e) => setInstructions(e.target.value)}
              placeholder={isAr ? "تعليمات النظام (System Instructions)..." : "System instructions..."}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm h-32"
            />
          )}
          {step === 5 && (
            <select value={modelName} onChange={(e) => setModelName(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
              {models.map((m) => <option key={m} value={m}>{m}</option>)}
            </select>
          )}
          {step === 6 && (
            <p className="text-sm text-slate-600">
              {isAr ? "سيتم تفعيل ربط حزم المهارات الكامل في البوابة 3 (Skills Engine)." : "Full skill package assignment arrives in Gate 3."}
            </p>
          )}
          {step === 7 && (
            <div className="flex flex-wrap gap-3">
              {["workspace_read", "workspace_write", "system_analyze"].map((t) => (
                <label key={t} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={tools.includes(t)} onChange={() => toggleItem(tools, setTools, t)} />
                  <span>{t}</span>
                </label>
              ))}
            </div>
          )}
          {step === 8 && (
            <p className="text-sm text-slate-600">
              {isAr ? "سيتم تفعيل إعدادات الذاكرة متعددة النطاقات في البوابة 3 (Memory Engine)." : "Scoped memory configuration arrives in Gate 3."}
            </p>
          )}
          {step === 9 && (
            <div className="flex flex-wrap gap-3">
              {["Read", "Analyze", "WriteWorkspace", "ExternalWrite"].map((p) => (
                <label key={p} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={permissions.includes(p)} onChange={() => toggleItem(permissions, setPermissions, p)} />
                  <span>{p}</span>
                </label>
              ))}
            </div>
          )}
          {step === 10 && (
            <select value={orgId} onChange={(e) => setOrgId(e.target.value)} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">
              <option value="">{isAr ? "بدون تعيين منظمة حالياً" : "Unassigned"}</option>
              {orgs.map((o) => <option key={o.id} value={o.id}>{o.name}</option>)}
            </select>
          )}
          {step === 11 && (
            <div className="space-y-4">
              <div className="rounded-lg bg-slate-50 border border-slate-200 p-3 text-xs space-y-1">
                <div><strong>{isAr ? "الاسم:" : "Name:"}</strong> {name || "—"}</div>
                <div><strong>{isAr ? "الدور:" : "Role:"}</strong> {role || "—"}</div>
                <div><strong>{isAr ? "النموذج:" : "Model:"}</strong> {modelName}</div>
                <div><strong>{isAr ? "الصلاحيات:" : "Permissions:"}</strong> {permissions.join(", ")}</div>
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" onClick={handleSaveDraft} className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">
                  {isAr ? "1. حفظ المواصفات" : "1. Save Config"}
                </button>
                <button
                  type="button"
                  disabled={!createdAgentId}
                  onClick={handleSafeTest}
                  className="rounded-lg bg-amber-600 px-4 py-2 text-sm font-semibold text-white hover:bg-amber-700 disabled:opacity-40"
                >
                  {isAr ? "2. اختبار آمن (Ollama)" : "2. Safe Test"}
                </button>
                <button
                  type="button"
                  disabled={!createdAgentId}
                  onClick={handleActivate}
                  className="rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-700 disabled:opacity-40"
                >
                  {isAr ? "3. تفعيل الوكيل" : "3. Activate"}
                </button>
              </div>
              {createdAgentId && (
                <input
                  value={testPrompt}
                  onChange={(e) => setTestPrompt(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
              )}
              {testOutput && (
                <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-900">
                  {testOutput}
                </div>
              )}
            </div>
          )}

          <div className="flex justify-between pt-4 border-t border-slate-100">
            <button
              type="button"
              disabled={step === 0}
              onClick={() => setStep(step - 1)}
              className="rounded-lg border border-slate-300 px-4 py-1.5 text-sm text-slate-700 disabled:opacity-40"
            >
              {isAr ? "السابق" : "Previous"}
            </button>
            <button
              type="button"
              disabled={step === STEPS.length - 1}
              onClick={() => setStep(step + 1)}
              className="rounded-lg bg-slate-900 px-4 py-1.5 text-sm text-white disabled:opacity-40"
            >
              {isAr ? "التالي" : "Next"}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function StudioPage() {
  return (
    <AppShell
      titleAr="استوديو الوكيل"
      titleEn="Agent Studio"
      subtitleAr="معالج إعدادي من 12 خطوة مع التحقق والاختبار الآمن قبل التفعيل"
      subtitleEn="12-step guided configuration, validation, safe test mode, and activation"
    >
      <StudioContent />
    </AppShell>
  );
}
