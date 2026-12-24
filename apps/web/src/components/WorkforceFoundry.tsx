"use client";

import {FormEvent, ReactNode, useEffect, useState} from "react";
import {API_URL, apiFetch} from "@/lib/api";
import {useLang} from "@/components/AppShell";

type Obj = Record<string, any>;
type Collection = {items: Obj[]; next: string | null};
const base = API_URL + "/api/v2/factory/foundry";
const box = "rounded-xl border bg-white p-5 space-y-3";
const input = "w-full border rounded p-2 bg-white text-sm";
const button = "rounded bg-blue-700 px-4 py-2 text-white text-sm disabled:opacity-40";
const names: Record<string, string> = {
  Draft: "مسودة", Configured: "مُعدّ", PendingTechnicalReview: "بانتظار الفحص الفني",
  TechnicallyValidated: "متحقق فنيًا فقط", ValidationFailed: "فشل الفحص", Suspended: "معلّق", Archived: "مؤرشف",
  PendingReview: "بانتظار المراجعة", Approved: "معتمد", Rejected: "مرفوض", Revoked: "مسحوب",
  Pending: "قيد الانتظار", Passed: "اجتاز الفحص الفني", Failed: "فشل", Cancelled: "ملغى",
  Queued: "في الطابور", Running: "قيد التنفيذ", Completed: "مكتمل", CancellationRequested: "طُلب الإلغاء",
};
const limitLabels: Record<string, [string, string]> = {
  max_prompt_tokens: ["حد رموز الإدخال", "Prompt token cap"], max_completion_tokens: ["حد رموز الإخراج", "Output token cap"],
  max_tokens_per_task: ["حد رموز المهمة", "Task token cap"], max_iterations: ["حد المحاولات الحسابية", "Iteration cap"],
  max_tool_calls: ["حد استدعاءات الأدوات", "Tool call cap"], max_duration_seconds: ["حد المدة بالثواني", "Duration cap in seconds"],
};
const defaultLimits = {max_prompt_tokens: 6144, max_completion_tokens: 1024, max_tokens_per_task: 8192, max_iterations: 3, max_tool_calls: 0, max_duration_seconds: 120};

function Field({label, name, value = "", area = false, required = true, type = "text"}: {
  label: string; name: string; value?: string | number; area?: boolean; required?: boolean; type?: string;
}) {
  return <label className="block text-sm">{label}{area ? <textarea name={name} aria-label={label} className={input} rows={3} required={required} defaultValue={value} dir="auto" /> :
    <input name={name} aria-label={label} className={input} required={required} type={type} defaultValue={value} dir={type === "number" || name.endsWith("_id") || name === "code" ? "ltr" : "auto"} />}</label>;
}
function Form({title, children, submit, busy, save}: {title: string; children: ReactNode; submit: (data: FormData) => void; busy: boolean; save: string}) {
  return <form className={box} onSubmit={(event: FormEvent<HTMLFormElement>) => {event.preventDefault(); submit(new FormData(event.currentTarget));}}>
    <h3 className="font-semibold">{title}</h3>{children}<button className={button} disabled={busy}>{save}</button>
  </form>;
}
const text = (data: FormData, key: string) => String(data.get(key) || "").trim();
const lines = (data: FormData, key: string) => text(data, key).split("\n").map(x => x.trim()).filter(Boolean);
const join = (value: string[] | undefined) => (value || []).join("\n");

export function WorkforceFoundry({unitId}: {unitId: string}) {
  const {lang} = useLang(); const ar = lang === "ar"; const tr = (a: string, b: string) => ar ? a : b;
  const [tab, setTab] = useState("catalog"), [ctx, setCtx] = useState<Obj | null>(null), [rows, setRows] = useState<Record<string, Collection>>({});
  const [choices, setChoices] = useState<Obj[]>([]), [references, setReferences] = useState<Obj[]>([]), [revision, setRevision] = useState(0);
  const [busy, setBusy] = useState(false), [loading, setLoading] = useState(false), [error, setError] = useState(""), [notice, setNotice] = useState("");
  const [jobId, setJobId] = useState(""), [bpId, setBpId] = useState(""), [builderBp, setBuilderBp] = useState("");
  const [employeeId, setEmployeeId] = useState(""), [passport, setPassport] = useState<Obj | null>(null), [comparison, setComparison] = useState<Obj | null>(null);
  const [validation, setValidation] = useState<Obj | null>(null), [preview, setPreview] = useState<Obj | null>(null), [reason, setReason] = useState("");
  const academyQualified = passport?.academy?.professional_qualifications?.some((q: Obj) => q.status === "Qualified");
  const can = (cap: string) => !!ctx?.capabilities?.includes(cap);
  const state = (value: string) => ar ? names[value] || value : value;
  async function read(path: string, options?: RequestInit) {
    const result = await apiFetch(base + path, options); if (!result.ok) throw new Error(String(result.status)); return result.json();
  }
  useEffect(() => {
    const ctrl = new AbortController(); setLoading(true);
    (async () => {
      const context = await read("/context?unit_id=" + unitId, {signal: ctrl.signal}); if (ctrl.signal.aborted) return; setCtx(context);
      const keys = ["families", "jobs", "blueprints", "employees", "validations"];
      const collections = await Promise.all(keys.map(async key => [key, await read("/" + key + "?unit_id=" + unitId, {signal: ctrl.signal})]));
      const approved = await read("/blueprint-choices?unit_id=" + unitId, {signal: ctrl.signal});
      const refs = context.capabilities.includes("foundry.design") ? await read("/reference-choices?unit_id=" + unitId, {signal: ctrl.signal}) : [];
      if (!ctrl.signal.aborted) {setRows(Object.fromEntries(collections)); setChoices(approved); setReferences(refs);}
    })().catch(e => {if (!ctrl.signal.aborted) {setError(e.message); setRows({}); setChoices([]); setReferences([]); if (["401", "403"].includes(e.message)) {setCtx(null); setPassport(null); setValidation(null); setComparison(null); setPreview(null);}}})
      .finally(() => {if (!ctrl.signal.aborted) setLoading(false);});
    return () => ctrl.abort();
  }, [unitId, revision]);
  async function mutate(path: string, body: unknown, method = "POST") {
    setBusy(true); setError(""); setNotice("");
    try {const value = await read(path, {method, headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}); setRevision(x => x + 1); setNotice(tr("حُفظ القرار مع تاريخه.", "Saved with decision history.")); return value;}
    catch (e) {setError((e as Error).message); return null;} finally {setBusy(false);}
  }
  async function inspect(path: string, setter: (value: Obj) => void) {
    setError(""); try {setter(await read(path));} catch (e) {setError((e as Error).message); setter({});}
  }
  async function more(key: string) {
    const cursor = rows[key]?.next; if (!cursor) return;
    try {const page = await read("/" + key + "?unit_id=" + unitId + "&after=" + cursor); setRows(old => ({...old, [key]: {items: [...old[key].items, ...page.items], next: page.next}}));} catch (e) {setError((e as Error).message);}
  }
  const families = rows.families?.items || [], jobs = rows.jobs?.items || [], blueprints = rows.blueprints?.items || [], employees = rows.employees?.items || [];
  const job = jobs.find(x => x.id === jobId), sourceJob = job?.revisions?.[0]?.snapshot || {};
  const bp = blueprints.find(x => x.id === bpId), sourceBp = bp?.revisions?.[0]?.snapshot || {};
  const chosen = builderBp ? choices.find(x => x.id === builderBp) : choices[0];
  const selectedEmployee = employees.find(x => x.id === employeeId);
  const versions = (selectedEmployee?.revisions || []).slice().sort((a: Obj, b: Obj) => b.agent_version - a.agent_version);
  const scalarLabels = (a: string, b: string) => tr(a, b);
  const toolFields = (selected: string[] = ["system_analyze"]) => <fieldset className="border p-3"><legend>{tr("الأدوات المسموحة", "Allowed tools")}</legend>{["system_analyze", "workspace_read", "workspace_write"].map(tool => <label className="block" key={tool}><input type="checkbox" name="tools" value={tool} defaultChecked={selected.includes(tool)} /> <code dir="ltr">{tool}</code></label>)}</fieldset>;
  const wordFields: [string, string, string][] = [["responsibilities", "المهام والمسؤوليات", "Responsibilities"], ["competencies", "الكفاءات المطلوبة", "Required competencies"], ["qualifications_required", "المؤهلات المطلوبة لاحقًا", "Future required qualifications"], ["skills_required", "المهارات المطلوبة", "Required skills"], ["knowledge_requirements", "متطلبات المعرفة", "Knowledge requirements"], ["operating_constraints", "قيود التشغيل", "Operating constraints"], ["human_review_requirements", "شروط المراجعة البشرية", "Human review requirements"], ["future_b4_criteria", "معايير التأهيل المستقبلي B4", "Future B4 criteria"]];
  const limitFields = (values: Obj = defaultLimits, optional = false) => <fieldset className="grid md:grid-cols-2 gap-3 border p-3"><legend>{tr("حدود التنفيذ", "Execution limits")}</legend>{Object.entries(limitLabels).map(([key, labels]) => <Field key={key} label={tr(...labels)} name={key} type="number" value={optional ? "" : values[key]} required={!optional} />)}</fieldset>;
  const limitsFrom = (data: FormData, fallback: Obj) => Object.fromEntries(Object.keys(defaultLimits).map(key => [key, text(data, key) === "" ? fallback[key] : Number(text(data, key))]));
  const json = (value: unknown) => <pre className="overflow-auto text-xs p-3 bg-slate-50 border rounded max-h-96" dir="ltr">{JSON.stringify(value, null, 2)}</pre>;
  const loadMore = (key: string) => rows[key]?.next && <button className={button} onClick={() => void more(key)}>{tr("تحميل المزيد", "Load more")}</button>;
  const save = tr("حفظ", "Save"), actionReady = !busy && reason.trim().length >= 3;
  if (!ctx) return <p role="status">{error ? tr("تعذر فتح المصنع. راجع الصلاحيات والخدمة.", "Unable to open foundry. Check permissions and service.") : tr("جارٍ تحميل المصنع…", "Loading foundry…")}</p>;
  return <section className="space-y-4" dir={ar ? "rtl" : "ltr"}>
    <h2 className="text-xl font-bold">{tr("مصنع الموظفين الرقميين", "Digital Workforce Foundry")}</h2>
    <div className="border border-amber-400 bg-amber-50 p-4 rounded" role="note"><strong>{academyQualified ? tr("مؤهل مهنيًا — التشغيل والتوظيف يتطلبان B6", "Professionally qualified — operations and employment require B6") : tr("غير مؤهل مهنيًا — يتطلب استكمال B4", "Not professionally qualified — B4 required")}</strong><p>{tr("الفحص الفني لا يمنح شهادة ولا يفعّل التشغيل العادي. لا توجد بيانات أو موظفون يُنشؤون تلقائيًا.", "Technical validation grants no certificate and does not enable normal operations. No catalog or employees are seeded automatically.")}</p></div>
    <nav className="flex flex-wrap gap-2">{[["catalog", "مكتبة الوظائف", "Job catalog"], ["blueprints", "مصمم القوالب", "Blueprint designer"], ["builder", "استوديو التصنيع", "Employee builder"], ["directory", "دليل الموظفين", "Employee directory"], ["compare", "المقارنة والاستعادة", "Compare and restore"], ["validation", "لوحة الفحص الفني", "Technical validation"], ["passport", "جواز الموظف", "Employee passport"]].map(([key, a, b]) => <button key={key} className={"border rounded px-3 py-2 " + (tab === key ? "bg-blue-100" : "bg-white")} onClick={() => {setError(""); setTab(key);}}>{tr(a, b)}</button>)}</nav>
    <div className="flex flex-wrap gap-3 items-end"><label>{tr("سبب القرار", "Decision reason")}<input aria-label={tr("سبب القرار", "Decision reason")} className={input} value={reason} onChange={e => setReason(e.target.value)} /></label><button className={button} onClick={() => {setError(""); setRevision(x => x + 1);}}>{tr("تحديث المصنع", "Refresh foundry")}</button>{loading && <span role="status">{tr("جارٍ التحديث…", "Refreshing…")}</span>}</div>
    {error && <p role="alert" className="border border-red-300 rounded p-3">{({"403": tr("الصلاحية غير ممنوحة أو التكوين يخالف السياسة.", "Permission denied or configuration violates policy."), "409": tr("تعارض الحالة أو الإصدار. حدّث البيانات وراجع الأهلية.", "State or version conflict. Refresh and check eligibility."), "422": tr("تحقق من الحقول وحدودها.", "Check fields and their limits.")} as Record<string,string>)[error] || tr("تعذرت العملية. تحقق من الخدمة.", "Operation failed. Check service availability.")}</p>}
    {notice && <p role="status">{notice}</p>}

    {tab === "catalog" && <>
      {can("foundry.design") && <Form title={tr("إنشاء عائلة وظيفية", "Create job family")} submit={data => void mutate("/families", {unit_id: unitId, code: text(data, "code"), name_ar: text(data, "ar"), name_en: text(data, "en")})} busy={busy} save={save}><Field label={tr("الرمز الثابت", "Stable code")} name="code" /><Field label={tr("الاسم العربي", "Arabic name")} name="ar" /><Field label={tr("الاسم الإنجليزي", "English name")} name="en" /></Form>}
      <section className={box}><h3>{tr("العائلات الفعلية", "Live job families")}</h3>{families.map(f => <article key={f.id} className="border-t py-2"><p>{ar ? f.name_ar : f.name_en} · <code dir="ltr">{f.id}</code> {f.archived && state("Archived")}</p>{can("foundry.design") && !f.archived && <button disabled={!actionReady} className={button} onClick={() => void mutate("/families/" + f.id + "/archive", {reason})}>{tr("أرشفة", "Archive")}</button>}{can("foundry.design") && <Form title={tr("تعديل أسماء العائلة", "Edit family names")} busy={busy} save={save} submit={d => void mutate("/families/" + f.id, {name_ar: text(d, "ar"), name_en: text(d, "en"), reason}, "PATCH")}><Field label={tr("الاسم العربي", "Arabic name")} name="ar" value={f.name_ar} /><Field label={tr("الاسم الإنجليزي", "English name")} name="en" value={f.name_en} /></Form>}</article>)}{!families.length && <p>{tr("لا توجد عائلات متاحة.", "No accessible job families.")}</p>}{loadMore("families")}</section>
      {can("foundry.design") && <><label>{tr("وظيفة قائمة لإصدار نسخة جديدة، أو اتركها جديدة", "Existing job for a new revision, or choose new")}<select className={input} value={jobId} onChange={e => setJobId(e.target.value)}><option value="">{tr("وظيفة جديدة", "New job")}</option>{jobs.filter(j => !j.archived).map(j => <option key={j.id} value={j.id}>{j.code}</option>)}</select></label>
        <Form key={jobId + (job?.revisions?.[0]?.id || "new")} title={tr("مواصفات الوظيفة المهنية", "Professional job specification")} busy={busy} save={save} submit={d => {
          const specification: Obj = {name_ar: text(d, "ar"), name_en: text(d, "en"), level: text(d, "level"), allowed_tools: d.getAll("tools")}; wordFields.forEach(([key]) => specification[key] = lines(d, key));
          void mutate(jobId ? "/jobs/" + jobId + "/revisions" : "/jobs", jobId ? {specification, reason} : {family_id: text(d, "family"), code: text(d, "code"), specification});
        }}>
          {!jobId && <><label>{tr("العائلة الوظيفية", "Job family")}<select className={input} name="family" required>{families.filter(f => !f.archived).map(f => <option key={f.id} value={f.id}>{ar ? f.name_ar : f.name_en}</option>)}</select></label><Field label={tr("رمز الوظيفة", "Job code")} name="code" /></>}
          <Field label={tr("المسمى العربي", "Arabic job title")} name="ar" value={sourceJob.name_ar} /><Field label={tr("المسمى الإنجليزي", "English job title")} name="en" value={sourceJob.name_en} /><Field label={tr("المستوى المهني", "Professional level")} name="level" value={sourceJob.level} />
          {wordFields.map(([key, a, b]) => <Field key={key} label={tr(a, b)} name={key} area value={join(sourceJob[key])} required={["responsibilities", "human_review_requirements", "future_b4_criteria"].includes(key)} />)}{toolFields(sourceJob.allowed_tools)}
        </Form></>}
      <section className={box}><h3>{tr("الوظائف وإصداراتها", "Jobs and revisions")}</h3>{jobs.map(j => <article key={j.id} className="border-t py-2"><h4>{j.code} {j.archived && state("Archived")}</h4>{j.revisions.map((v: Obj) => <details key={v.id}><summary>{tr("الإصدار", "Revision")} {v.version} · <code dir="ltr">{v.id}</code></summary>{json(v.snapshot)}</details>)}{can("foundry.design") && !j.archived && <button disabled={!actionReady} className={button} onClick={() => void mutate("/jobs/" + j.id + "/archive", {reason})}>{tr("أرشفة", "Archive")}</button>}</article>)}{!jobs.length && <p>{tr("لا توجد وظائف متاحة.", "No accessible jobs.")}</p>}{loadMore("jobs")}</section>
    </>}

    {tab === "blueprints" && <>
      {can("foundry.design") && <><label>{tr("قالب قائم لنسخة جديدة", "Existing blueprint for a new revision")}<select className={input} value={bpId} onChange={e => setBpId(e.target.value)}><option value="">{tr("قالب جديد", "New blueprint")}</option>{blueprints.filter(b => !b.archived).map(b => <option value={b.id} key={b.id}>{b.code}</option>)}</select></label>
        <Form key={bpId + (bp?.revisions?.[0]?.id || "new")} title={tr("قالب وظيفي مثبت الإصدار", "Versioned job blueprint")} busy={busy} save={save} submit={d => {
          const tools = d.getAll("tools"); const permissions = ["Analyze", ...(tools.includes("workspace_read") ? ["Read"] : []), ...(tools.includes("workspace_write") ? ["WriteWorkspace"] : [])];
          const specification = {name_ar: text(d, "ar"), name_en: text(d, "en"), objectives: lines(d, "objectives"), expected_inputs: lines(d, "inputs"), expected_outputs: lines(d, "outputs"), provider: "ollama", model_name: text(d, "model"), reference_ids: d.getAll("refs"), allowed_tools: tools, permission_classes: permissions, limits: limitsFrom(d, defaultLimits), autonomy: text(d, "autonomy"), human_review_requirements: lines(d, "review"), future_b4_criteria: lines(d, "b4"), output_contract: {format: text(d, "format"), min_chars: Number(text(d, "min")), max_chars: Number(text(d, "max")), required_terms: lines(d, "terms"), required_keys: lines(d, "keys")}};
          void mutate(bpId ? "/blueprints/" + bpId + "/revisions" : "/blueprints", {unit_id: undefined, ...(bpId ? {reason} : {unit_id: unitId, code: text(d, "code")}), job_revision_id: text(d, "job"), specification});
        }}>
          {!bpId && <Field label={tr("رمز القالب", "Blueprint code")} name="code" />}
          <label>{tr("إصدار الوظيفة", "Job revision")}<select className={input} name="job" required defaultValue={bp?.revisions?.[0]?.job_revision_id}>{jobs.filter(j => !j.archived).flatMap(j => j.revisions.map((v: Obj) => <option key={v.id} value={v.id}>{j.code} · {v.version}</option>))}</select></label>
          <Field label={tr("اسم القالب العربي", "Arabic blueprint name")} name="ar" value={sourceBp.name_ar} /><Field label={tr("اسم القالب الإنجليزي", "English blueprint name")} name="en" value={sourceBp.name_en} />
          <Field label={tr("الأهداف", "Objectives")} name="objectives" area value={join(sourceBp.objectives)} /><Field label={tr("المدخلات المتوقعة", "Expected inputs")} name="inputs" area value={join(sourceBp.expected_inputs)} /><Field label={tr("المخرجات المتوقعة", "Expected outputs")} name="outputs" area value={join(sourceBp.expected_outputs)} />
          <Field label={tr("النموذج المحلي المثبت", "Pinned local model")} name="model" value={sourceBp.model_name || ctx.model_policy?.model_name || ""} />{toolFields(sourceBp.allowed_tools)}
          <fieldset className="border p-3"><legend>{tr("نسخ المهارات والمعرفة المعتمدة", "Approved skill and knowledge revisions")}</legend>{references.map(ref => <label key={ref.id} className="block"><input name="refs" type="checkbox" value={ref.id} defaultChecked={sourceBp.reference_ids?.includes(ref.id)} /> <code dir="ltr">{ref.id}</code> · {ref.kind === "skill" ? tr("مهارة", "Skill") : tr("معرفة", "Knowledge")}</label>)}{!references.length && <p>{tr("لا توجد مراجع قابلة للإسناد ضمن الصلاحية.", "No approved assignable references in scope.")}</p>}</fieldset>
          {limitFields(sourceBp.limits || defaultLimits)}<label>{tr("حدود الاستقلالية", "Autonomy boundary")}<select className={input} name="autonomy" defaultValue={sourceBp.autonomy || "supervised"}><option value="supervised">{tr("خاضع للإشراف", "Supervised")}</option><option value="restricted">{tr("مقيد", "Restricted")}</option></select></label>
          <Field label={tr("المراجعة البشرية", "Human review")} name="review" area value={join(sourceBp.human_review_requirements)} /><Field label={tr("متطلبات B4", "B4 requirements")} name="b4" area value={join(sourceBp.future_b4_criteria)} />
          <label>{tr("صيغة الخرج", "Output format")}<select className={input} name="format" defaultValue={sourceBp.output_contract?.format || "text"}><option value="text">{tr("نص", "Text")}</option><option value="json">JSON</option></select></label>
          <Field label={tr("أقل عدد محارف", "Minimum characters")} name="min" type="number" value={sourceBp.output_contract?.min_chars || 1} /><Field label={tr("أقصى عدد محارف", "Maximum characters")} name="max" type="number" value={sourceBp.output_contract?.max_chars || 8000} /><Field label={tr("عبارات مطلوبة، اختيارية", "Required terms, optional")} name="terms" area required={false} value={join(sourceBp.output_contract?.required_terms)} /><Field label={tr("مفاتيح JSON المطلوبة، اختيارية", "Required JSON keys, optional")} name="keys" area required={false} value={join(sourceBp.output_contract?.required_keys)} />
        </Form></>}
      <section className={box}><h3>{tr("إصدارات القوالب والمراجعات", "Blueprint revisions and reviews")}</h3>{blueprints.map(b => <article key={b.id} className="border-t py-3"><h4>{b.code} {b.archived && state("Archived")}</h4>{b.revisions.map((v: Obj) => <div key={v.id} className="border rounded p-3 my-2"><p>{tr("الإصدار", "Revision")} {v.version} · {state(v.state)} · <code dir="ltr">{v.id}</code></p><details><summary>{tr("البصمة والتكوين", "Digest and configuration")}</summary>{json(v)}</details>
        {can("foundry.design") && v.state === "Draft" && <button className={button} disabled={!actionReady} onClick={() => void mutate("/blueprint-revisions/" + v.id + "/review", {digest: v.digest, decision: "PendingReview", reason})}>{tr("إرسال للمراجعة", "Submit for review")}</button>}
        {can("foundry.review") && (ctx.owner || v.created_by !== ctx.actor_id) && ["PendingReview", "Approved"].includes(v.state) && (v.state === "Approved" ? ["Revoked"] : ["Approved", "Rejected"]).map(decision => <button key={decision} className={button + " mx-1"} disabled={!actionReady} onClick={() => void mutate("/blueprint-revisions/" + v.id + "/review", {digest: v.digest, decision, reason})}>{state(decision)}</button>)}
      </div>)}{can("foundry.design") && !b.archived && <button className={button} disabled={!actionReady} onClick={() => void mutate("/blueprints/" + b.id + "/archive", {reason})}>{tr("أرشفة", "Archive")}</button>}</article>)}{!blueprints.length && <p>{tr("لا توجد قوالب متاحة.", "No accessible blueprints.")}</p>}{loadMore("blueprints")}</section>
    </>}

    {tab === "builder" && <>
      {ctx.kind === "factory" && <p className={box}>{tr("اختر قسمًا أو فريقًا من الوحدة النشطة لتجهيز موظف.", "Select a department or team in Active unit to build an employee.")}</p>}
      {can("foundry.design") && ctx.kind !== "factory" && <><label>{tr("إصدار القالب المعتمد", "Approved blueprint revision")}<select className={input} value={builderBp || chosen?.id || ""} onChange={e => setBuilderBp(e.target.value)}>{choices.map(b => <option key={b.id} value={b.id}>{ar ? b.snapshot.name_ar : b.snapshot.name_en} · {b.version}</option>)}</select></label>
        {chosen ? <Form key={chosen.id + employeeId} title={tr("تكوين الموظف الرقمي", "Digital employee configuration")} busy={busy} save={save} submit={d => {
          const config = {name: text(d, "name"), mission: text(d, "mission"), personality: text(d, "personality"), communication_style: text(d, "style"), professional_instructions: text(d, "instructions"), goals: lines(d, "goals"), model_name: text(d, "model"), allowed_tools: chosen.snapshot.allowed_tools, permission_classes: chosen.snapshot.permission_classes, limits: limitsFrom(d, chosen.snapshot.limits)};
          const body = {unit_id: unitId, position_id: text(d, "position") || null, blueprint_revision_id: chosen.id, configuration: config};
          if (text(d, "operation") === "preview") {void (async () => {setError(""); try {setPreview(await read("/preview", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)}));} catch (e) {setError((e as Error).message);}})();}
          else void mutate(employeeId ? "/employees/" + employeeId + "/revisions" : "/employees", employeeId ? {blueprint_revision_id: chosen.id, configuration: config, reason} : body);
        }}>
          <label>{tr("الموظف المستهدف", "Target employee")}<select aria-label={tr("الموظف المستهدف", "Target employee")} className={input} value={employeeId} onChange={e => setEmployeeId(e.target.value)}><option value="">{tr("موظف جديد", "New employee")}</option>{employees.filter(e => !e.archived && e.unit_id === unitId).map(e => <option key={e.id} value={e.id}>{e.revisions?.[0]?.configuration.agent.name || e.id}</option>)}</select></label>
          <Field label={tr("اسم الموظف", "Employee name")} name="name" value={versions[0]?.configuration.agent.name} /><Field label={tr("المهمة المهنية", "Professional mission")} name="mission" area value={versions[0]?.configuration.agent.mission} /><Field label={tr("الشخصية", "Personality")} name="personality" area required={false} value={versions[0]?.configuration.agent.personality} /><Field label={tr("أسلوب التواصل", "Communication style")} name="style" value={versions[0]?.configuration.agent.communication_style || "professional"} /><Field label={tr("التعليمات المهنية", "Professional instructions")} name="instructions" area required={false} value={versions[0]?.configuration.professional_instructions} /><Field label={tr("أهداف الموظف، اختيارية", "Employee goals, optional")} name="goals" area required={false} value={join(versions[0]?.configuration.agent.goals)} />
          <Field label={tr("نموذج الموظف المثبت", "Pinned employee model")} name="model" value={chosen.snapshot.model_name} /><Field label={tr("معرّف المنصب، اختياري", "Position ID, optional")} name="position" required={false} />{limitFields(chosen.snapshot.limits)}<details><summary>{tr("المهارات والمعرفة والسياسة المثبتة", "Pinned skills, knowledge and policy")}</summary>{json({references: chosen.snapshot.reference_ids, tools: chosen.snapshot.allowed_tools, permissions: chosen.snapshot.permission_classes, autonomy: chosen.snapshot.autonomy, model_policy: chosen.snapshot.model_policy})}</details>
          <label>{tr("إجراء الاستوديو", "Studio operation")}<select className={input} name="operation"><option value="preview">{tr("معاينة وتحقق دون استدلال", "Preview and verify without inference")}</option><option value="create">{employeeId ? tr("إصدار نسخة جديدة", "Create new revision") : tr("إنشاء مسودة موظف", "Create employee draft")}</option></select></label>
        </Form> : <p>{tr("لا يوجد إصدار قالب معتمد متاح.", "No approved blueprint revision is available.")}</p>}</>}
      {preview && <section className={box}><h3>{tr("نتيجة المعاينة", "Preview result")}</h3>{json(preview)}</section>}
    </>}

    {tab === "directory" && <section className={box}><h3>{tr("سجل الموظفين المصنّعين", "Manufactured employee registry")}</h3>{employees.map(e => {const current = e.revisions.slice().sort((a: Obj, b: Obj) => b.agent_version - a.agent_version)[0]; return <article key={e.id} className="border-t py-4 space-y-2"><h4>{current?.configuration.agent.name}</h4><p>{state(current?.state)} · {tr("غير مؤهل مهنيًا", "Not professionally qualified")}</p><code dir="ltr">{e.id}</code><div className="flex gap-2 flex-wrap">{e.revisions.map((v: Obj) => <button className={button} key={v.id} onClick={() => {setTab("passport"); void inspect("/employee-revisions/" + v.id + "/passport", setPassport);}}>{tr("جواز الإصدار", "Revision passport")} {v.agent_version}</button>)}</div>
        {can("foundry.design") && !e.archived && <div className="flex gap-2 flex-wrap">{(current.state === "Draft" ? ["configure"] : ["Configured", "ValidationFailed", "TechnicallyValidated"].includes(current.state) && !e.suspended ? ["request_review"] : []).map(action => <button key={action} className={button} disabled={!actionReady} onClick={() => void mutate("/employee-revisions/" + current.id + "/lifecycle", {action, digest: current.digest, reason})}>{action === "configure" ? tr("تحقق من التكوين", "Configure and verify") : tr("طلب فحص فني", "Request technical review")}</button>)}{[e.suspended ? "resume" : "suspend", "archive"].map(action => <button key={action} className={button} disabled={!actionReady} onClick={() => void mutate("/employee-revisions/" + current.id + "/lifecycle", {action, digest: current.digest, reason})}>{action === "resume" ? tr("إعادة إلى التكوين", "Resume to configured") : action === "suspend" ? tr("تعليق الموظف", "Suspend employee") : tr("أرشفة الموظف", "Archive employee")}</button>)}</div>}
        {can("foundry.validate") && !e.archived && !e.suspended && current.state === "PendingTechnicalReview" && (ctx.owner || current.created_by !== ctx.actor_id) && <button className={button} disabled={!actionReady} onClick={() => void mutate("/employee-revisions/" + current.id + "/validations", {digest: current.digest, reason}).then(value => {if (value) setTab("validation");})}>{tr("بدء الفحص الفني المحكوم", "Start governed technical validation")}</button>}
      </article>;})}{!employees.length && <p>{tr("لا توجد سجلات موظفين مصنّعين.", "No manufactured employee records.")}</p>}{loadMore("employees")}</section>}

    {tab === "compare" && <><Form title={tr("مقارنة إصدارات الموظف", "Compare employee revisions")} busy={busy} save={tr("مقارنة", "Compare")} submit={d => void inspect("/employees/" + text(d, "employee") + "/compare?left=" + text(d, "left") + "&right=" + text(d, "right"), setComparison)}><label>{tr("الموظف", "Employee")}<select className={input} name="employee" value={employeeId} onChange={e => setEmployeeId(e.target.value)} required><option value="">{tr("اختر موظفًا", "Select employee")}</option>{employees.map(e => <option key={e.id} value={e.id}>{e.revisions?.[0]?.configuration.agent.name}</option>)}</select></label>{["left", "right"].map((key, i) => <label key={key}>{i ? tr("الإصدار الثاني", "Second revision") : tr("الإصدار الأول", "First revision")}<select className={input} name={key} required>{versions.map((v: Obj) => <option key={v.id} value={v.id}>{v.agent_version} · {state(v.state)}</option>)}</select></label>)}</Form>{comparison && json(comparison)}{can("foundry.design") && <Form title={tr("استعادة كنسخة جديدة دون تعديل التاريخ", "Restore as a new draft without rewriting history")} busy={busy} save={save} submit={d => void mutate("/employees/" + employeeId + "/restore", {source_revision_id: text(d, "source"), reason})}><label>{tr("إصدار المصدر", "Source revision")}<select className={input} name="source" required>{versions.map((v: Obj) => <option key={v.id} value={v.id}>{v.agent_version}</option>)}</select></label></Form>}</>}

    {tab === "validation" && <><section className={box}><h3>{tr("المهام الفنية المحاسبة", "Accounted technical tasks")}</h3><p>{tr("تُعالج بواسطة العامل المعتاد وحجوزات موارد المصنع. الفحص نصي ولا ينفّذ أدوات.", "Processed by the ordinary worker and factory reservations. Validation is model-only and executes no tools.")}</p>{(rows.validations?.items || []).map(run => <article key={run.id} className="border-t py-3"><code dir="ltr">{run.id}</code><p>{state(run.state)} · {state(run.task_status)} · {tr("جيل الملكية", "Lease generation")} {run.lease_generation}</p><button className={button} onClick={() => void inspect("/validations/" + run.id, setValidation)}>{tr("نتيجة الفحص والاستهلاك", "Validation result and usage")}</button>{can("foundry.validate") && run.state === "Pending" && <button className={button + " mx-2"} disabled={!actionReady} onClick={() => void mutate("/validations/" + run.id + "/cancel", {reason})}>{tr("إلغاء الفحص", "Cancel validation")}</button>}</article>)}{!rows.validations?.items.length && <p>{tr("لا توجد فحوص فنية.", "No technical validations.")}</p>}{loadMore("validations")}</section>{validation && <section className={box}><h3>{tr("سجل النتيجة الفنية", "Technical result record")}</h3>{validation.output_redacted && <p>{tr("الناتج محجوب لعدم توفر صلاحية قراءة المراجع.", "Output is redacted because reference-read permission is absent.")}</p>}{json(validation)}</section>}</>}
    {tab === "passport" && <section className={box}><h3>{academyQualified ? tr("جواز مهني رقمي — تأهيل الأكاديمية", "Digital employee passport — Academy qualification") : tr("جواز مهني رقمي غير مؤهل", "Unqualified digital employee passport")}</h3>{passport ? <><p className="font-bold">{academyQualified ? tr("التأهيل المهني: مؤهل — التوظيف غير مخوّل، B6 مطلوب", "Professional qualification: Qualified — employment not authorized, B6 required") : tr("التأهيل المهني: غير مؤهل — B4 مطلوب", "Professional qualification: Not qualified — B4 required")}</p><p>{passport.name} · {state(passport.state)}</p>{json(passport)}</> : <p>{tr("اختر جواز إصدار من دليل الموظفين.", "Choose a revision passport from Employee directory.")}</p>}</section>}
  </section>;
}
