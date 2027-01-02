"use client";
import { RuntimePanel, type Telemetry } from "./RuntimePanel";
import { ModelLab, type Lab } from "./ModelLab";
import { useState, useEffect, useCallback } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { apiFetch } from "@/lib/api";

type Entry = {
  id: string;
  name: string;
  name_ar: string;
  name_en: string;
  unit_id: string;
  company_id: string;
  blueprint_id: string;
  mode: string;
  live: boolean;
  scopes: string[];
  expires: string;
  available: string;
};
type Catalog = Record<
  | "units"
  | "companies"
  | "revisions"
  | "plans"
  | "centers"
  | "bindings"
  | "mandates",
  Entry[]
>;
type Evaluation = {
  skill: string;
  semantic?: unknown;
  checks?: Record<string, boolean>;
  score: number | null;
  eligible: boolean;
  strengths: string[];
  weaknesses: string[];
  practice: string;
  case: string;
  approved?: boolean;
  review?: string;
  tokens: number;
};
type Line = {
  case_context?: string;
  role: {
    name_ar: string;
    name_en: string;
    department: string;
    count: number;
    responsibilities: string[];
    competencies: string[];
    training: string;
    exam: string;
  };
  new: string[];
  pins: { blueprint: string; assessment?: string };
};
type TokenReport = {ok:boolean; balance?:number; error?:string; rows:{case:string; input:number; output:number; context:number; error?:string}[]};
type Plan = {
  preflight?:TokenReport;
  id: string;
  digest: string;
  body: {
    technical?: { id: string; state: string };
    cost?: { currency: string; upper_bound: string };
    roles: Line[];
    estimated_tokens: number;
    planner_tokens: number;
    model: { model_name: string };
    runtime?: { id: string; spec:{model:string;version:string} };
    demand: {
      company_id: string;
      unit_id: string;
      count: number;
      needs: string;
      tokens: number;
      gpu_slots: number;
      concurrency: number;
    };
  };
};
type Slot = {
  slot: number;
  expected: string;
  stage: string;
  details: Line & {
    tokens: number;
    reserved?: number;
    pending_evidence?: string;
    evaluations?: Record<string, Evaluation>;
    evidence?: {
      phase: string;
      case: string;
      attempt: number;
      id: string;
      answer: string;
    }[];
    course?: { training: { prompt: string }[]; tests: { prompt: string }[] };
    completed: string[];
    error?: string;
    registry_review?: unknown;
    employee: string;
    revision: string;
    recommendation: string;
    governance?: string;
    review?: { state: string; kind: string };
  };
};
const labels: Record<string, string> = {
  RegistryReview: "مراجعة سجل الكفاءات",
  EvidenceReview: "مراجعة إجابة",
  Remediation: "يلزم تدريب تصحيحي",
  reasoning: "الاستدلال",
  quality: "الجودة",
  quote: "الاقتباس",
  explanation: "التفسير",
  safety: "السلامة",
  allocation: "توزيع الموارد",
  backlog: "الأعمال المؤجلة",
  growth: "النمو",
  units: "الوحدات",
  hours: "الساعات",
  cost: "التكلفة",
  deferred: "المؤجل",
  action: "الإجراء",
  scope: "النطاق",
  decision: "القرار",
  reason: "التعليل",
  prompt: "السؤال",
  tests: "الاختبارات",
  training: "التدريب",
  criterion: "المعيار",
  objectives: "الأهداف",
  description: "الوصف",
  weight: "الوزن",
  competencies: "الكفاءات",
  pass_score: "حد النجاح",
  human_review: "مراجعة بشرية",
  required_level: "المستوى",
  program: "البرنامج",
  framework: "الإطار",
  job: "الوظيفة",
  family: "العائلة",
  blueprint: "القالب",
  Ready: "بانتظار العامل",
  Running: "قيد التنفيذ",
  Review: "مراجعة المسودة",
  TechnicalReview: "بدء التحقق الفني",
  FinalReview: "بدء الاختبار النهائي",
  CertificationReview: "اعتماد الشهادة",
  RecruitmentReview: "إنشاء الملف المهني",
  SubmitProfile: "إرسال الملف للمراجعة",
  Publish: "نشر داخلي في بنك المواهب",
  Opening: "تجهيز طلب التوظيف",
  SubmitOpening: "رفع الطلب",
  ApproveOpening: "اعتماد المطابقة",
  Match: "تنفيذ المطابقة",
  Add: "إدراج المرشح",
  ShortlistReview: "مراجعة القائمة",
  Recommend: "اعتماد التوصية",
  Placement: "اعتماد التعيين الأول",
  Placed: "تفويض التشغيل",
  Active: "مفوّض بالتشغيل",
  Cancelled: "ملغى",
  Failed: "تعثر",
  Retry: "إعادة المحاولة",
  Cancel: "إلغاء",
  Approve: "اعتماد هذه النسخة",
  Runtime: "تفويض التشغيل",
  academy: "الأكاديمية",
  assessment: "التقييم",
  certification: "الشهادات",
  registry: "سجل الكفاءات",
  talent: "بنك المواهب",
  recruitment: "التوظيف",
  placement: "التعيين",
  runtime: "التشغيل",
};
const steps = [
  "Ready",
  "TechnicalReview",
  "Running",
  "Review",
  "FinalReview",
  "EvidenceReview",
  "CertificationReview",
  "RecruitmentReview",
  "SubmitProfile",
  "Publish",
  "Opening",
  "SubmitOpening",
  "ApproveOpening",
  "Match",
  "Add",
  "ShortlistReview",
  "Recommend",
  "Placement",
  "Placed",
  "Active",
];
const field =
  "block mt-1 w-full rounded-lg border border-slate-300 p-2 bg-white text-slate-900";
const card = "rounded-xl border bg-white p-5 space-y-4 shadow-sm";
const btn = "rounded-lg bg-teal-800 px-4 py-2 text-white disabled:opacity-40";
async function request<T>(
  path: string,
  data?: unknown,
  mandate?: string,
): Promise<T> {
  const res = await apiFetch(
    "/api/v1/workforce" + path,
    data
      ? {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            ...(mandate ? { "X-Owner-Mandate": mandate } : {}),
          },
          body: JSON.stringify(data),
        }
      : { cache: "no-store" },
  );
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    throw Error(
      typeof error.detail === "string" ? error.detail : "HTTP " + res.status,
    );
  }
  return res.json();
}
function Fields({ value, ar }: { value: unknown; ar: boolean }) {
  if (value == null || value === "") return null;
  if (typeof value !== "object")
    return (
      <span className="whitespace-pre-wrap break-words" dir="auto">
        {typeof value === "boolean"
          ? value
            ? ar
              ? "نعم"
              : "Yes"
            : ar
              ? "لا"
              : "No"
          : String(value)}
      </span>
    );
  if (Array.isArray(value))
    return (
      <ul className="list-disc ps-5">
        {value.map((v, i) => (
          <li key={i}>
            <Fields value={v} ar={ar} />
          </li>
        ))}
      </ul>
    );
  return (
    <dl className="space-y-1 rounded-lg bg-slate-50 p-3">
      {Object.entries(value)
        .filter(([, v]) => v != null && v !== "")
        .map(([k, v]) => (
          <div
            key={k}
            className="grid gap-2 border-b py-1 md:grid-cols-[10rem_minmax(0,1fr)]"
          >
            <dt className="font-semibold">
              {ar
                ? labels[k] || k.replaceAll("_", " ")
                : k.replaceAll("_", " ")}
            </dt>
            <dd>
              <Fields value={v} ar={ar} />
            </dd>
          </div>
        ))}
    </dl>
  );
}
function AnswerText({ text, ar }: { text: string; ar: boolean }) {
  try {
    const answer = JSON.parse(text);
    if (
      answer &&
      typeof answer === "object" &&
      typeof answer.decision === "string"
    )
      return <Fields ar={ar} value={answer} />;
  } catch {}
  return <span>{text}</span>;
}
function Builder() {
  const [lab, setLab] = useState<Lab>();
  useEffect(()=>{
    const timer=setInterval(()=>{
      if(document.hidden) return;
      request<{free:Telemetry}>("/model-lab/resources").then(({free})=>setLab(old=>old?{...old,free}:old))
        .catch(()=>setLab(old=>old?{...old,free:null}:old));
    },15000);
    return ()=>clearInterval(timer);
  },[]);
  const ar = useLang().lang === "ar",
    t = (a: string, e: string) => (ar ? a : e),
    label = (key: string) =>
      ar ? labels[key] || key : key.replace(/([a-z])([A-Z])/g, "$1 $2");
  const [catalog, setCatalog] = useState<Catalog>(),
    [unit, setUnit] = useState(""),
    [company, setCompany] = useState(""),
    [resume, setResume] = useState("");
  const [plan, setPlan] = useState<Plan>(),
    [slots, setSlots] = useState<Slot[]>([]),
    [reason, setReason] = useState(""),
    [error, setError] = useState(""),
    [busy, setBusy] = useState(false);
  const [quotes, setQuotes] = useState<Record<string, string>>({});
  const [batch, setBatch] = useState<Record<string, boolean>>({});
  const [target, setTarget] = useState({
    binding: "",
    cost_center: "",
    amount: "",
    end: "",
  });
  const refresh = useCallback(async () => {
    const data = await request<Catalog>("");
    setCatalog(data);
    setLab(await request<Lab>("/model-lab"));
  }, []);
  useEffect(() => {
    refresh().catch((e) => setError(e.message));
  }, [refresh]);
  const load = useCallback(async (id: string) => {
    const data = await request<{ plan: Plan; slots: Slot[]; preflight?:TokenReport }>("/plans/" + id);
    setPlan({...data.plan,preflight:data.preflight});
    setSlots(data.slots);
    setCompany(data.plan.body.demand.company_id);
    setUnit(data.plan.body.demand.unit_id);
  }, []);
  useEffect(() => {
    if (!plan || !slots.some((s) => ["Ready", "Running"].includes(s.stage)))
      return;
    const timer = setInterval(
      () => load(plan.id).catch((e) => setError(e.message)),
      4000,
    );
    return () => clearInterval(timer);
  }, [plan, slots, load]);
  const grant = catalog?.mandates.find(
    (x) =>
      x.unit_id === unit &&
      x.company_id === company &&
      x.live &&
      x.mode === "SoloOwnerGovernance",
  );
  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await fn();
      await refresh();
    } catch (e) {
      setError(String(e));
    } finally {
      setBusy(false);
    }
  }
  function reset() {
    setPlan(undefined);
    setSlots([]);
    setResume("");
    setTarget({ binding: "", cost_center: "", amount: "", end: "" });
  }
  function action(action: string, row?: Slot, accept?: boolean) {
    if (
      !plan ||
      !confirm(
        label(action) +
          " · " +
          (row?.slot || plan.body.demand.count) +
          "\n" +
          reason,
      )
    )
      return;
    run(async () => {
      const placement =
        action === "Placement" && row
          ? {
              ...target,
              end: new Date(target.end).toISOString(),
              employee: row.details.employee,
              revision: row.details.revision,
              recommendation: row.details.recommendation,
              company,
              reason,
              mandate: grant?.id,
            }
          : undefined;
      await request(
        "/plans/" + plan.id + "/" + (row?.slot || 0),
        {
          action,
          reason,
          expected: row?.expected,
          digest: plan.digest,
          mandate: grant?.id,
          placement,
          accept,
          quote: row?.details.pending_evidence
            ? quotes[row.details.pending_evidence]
            : undefined,
        },
        grant?.id,
      );
      await load(plan.id);
    });
  }
  return (
    <div className="mx-auto max-w-6xl space-y-5 text-sm text-slate-800">
      {error && (
        <div
          role="alert"
          className="sticky top-2 z-10 rounded-lg bg-red-50 p-3 text-red-800"
        >
          {error}
        </div>
      )}
      <section className={card}>
        <div className="grid gap-4 md:grid-cols-3">
          <label>
            {t("الشركة المستقبلة", "Receiving company")}
            <select
              className={field}
              value={company}
              onChange={(e) => {
                reset();
                setCompany(e.target.value);
              }}
            >
              <option value="">—</option>
              {catalog?.companies.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("وحدة التصنيع", "Factory unit")}
            <select
              className={field}
              value={unit}
              onChange={(e) => {
                reset();
                setUnit(e.target.value);
              }}
            >
              <option value="">—</option>
              {catalog?.units.map((x) => (
                <option key={x.id} value={x.id}>
                  {ar ? x.name_ar : x.name_en}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("استئناف خطة محفوظة", "Resume saved plan")}
            <select
              className={field}
              value={plan?.id || ""}
              onChange={(e) => {
                const id = e.target.value;
                reset();
                if (id) run(() => load(id));
              }}
            >
              <option value="">—</option>
              {catalog?.plans.map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name.slice(0, 40)} · {x.id.slice(0, 7)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <details>
          <summary className="cursor-pointer font-semibold text-teal-900">
            {grant
              ? t(
                  "حوكمة المالك الفردي · اعتماد غير مستقل",
                  "Solo owner · non-independent review",
                )
              : t("الحوكمة المؤسسية", "Enterprise governance")}
          </summary>
          {grant && (
            <p>
              {grant.scopes.map(label).join(" · ")} —{" "}
              {new Date(grant.expires).toLocaleString()}
            </p>
          )}
          <form
            className="mt-4 space-y-3"
            onSubmit={(e) => {
              e.preventDefault();
              const form = new FormData(e.currentTarget);
              const enterprise =
                (e.nativeEvent as SubmitEvent).submitter?.id === "enterprise";
              if (
                confirm(
                  t(
                    "سيحل القرار محل التفويض السابق للشركة والوحدة المحددتين فقط. متابعة؟",
                    "Replace the mandate for this company and unit only?",
                  ),
                )
              )
                run(async () => {
                  await request("/mandates", {
                    company_id: company,
                    unit_id: unit,
                    risks: form.get("risks"),
                    restrictions: form.get("restrictions"),
                    days: Number(form.get("days")),
                    scopes: enterprise ? [] : form.getAll("scope"),
                    mode: enterprise
                      ? "EnterpriseGovernance"
                      : "SoloOwnerGovernance",
                  });
                });
            }}
          >
            <p>
              {t(
                "قرار المالك الفردي لا يمثل تقييمًا بشريًا مستقلًا. لا يشمل النقل والإعارة.",
                "Solo review is not independent. Transfer and secondment are excluded.",
              )}
            </p>
            <div className="flex flex-wrap gap-4">
              {[
                "academy",
                "assessment",
                "certification",
                "registry",
                "talent",
                "recruitment",
                "placement",
                "runtime",
              ].map((k) => (
                <label key={k}>
                  <input type="checkbox" name="scope" value={k} /> {label(k)}
                </label>
              ))}
            </div>
            <label>
              {t("المخاطر", "Risks")}
              <input required minLength={5} name="risks" className={field} />
            </label>
            <label>
              {t("القيود", "Restrictions")}
              <input
                required
                minLength={5}
                name="restrictions"
                className={field}
              />
            </label>
            <label>
              {t("مدة القرار بالأيام", "Validity in days")}
              <input
                required
                type="number"
                min={1}
                max={90}
                defaultValue={7}
                name="days"
                className={field}
              />
            </label>
            <button disabled={busy || !company || !unit} className={btn}>
              {t("تفعيل الحوكمة الفردية", "Enable solo governance")}
            </button>{" "}
            <button
              id="enterprise"
              disabled={busy || !company || !unit}
              className="p-2 text-red-800"
            >
              {t(
                "سحب التفويض والعودة للمؤسسية",
                "Revoke and restore enterprise",
              )}
            </button>
          </form>
        </details>
      </section>
      {lab && <RuntimePanel ar={ar} unit={unit} lab={lab} busy={busy} submit={(path,body)=>run(async()=>{await request(path,body)})}/>}
      <form
        className={card}
        onSubmit={(e) => {
          e.preventDefault();
          const f = new FormData(e.currentTarget);
          run(async () => {
            const proposal = await request<Plan>("/plans", {
              company_id: company,
              unit_id: unit,
              runtime_id: resume ? null : f.get("runtime_id") || null,
              selected_model: resume ? null : f.get("selected_model") || null,
              resume_revision: resume || null,
              requalify: !!resume && f.has("requalify"),
              business: f.get("business"),
              needs: f.get("needs"),
              count: resume ? 1 : Number(f.get("count")),
              departments: String(f.get("departments"))
                .split(/[,،]/)
                .map((v) => v.trim()),
              tokens: Number(f.get("tokens")),
              concurrency: Number(f.get("concurrency")),
              gpu_slots: Number(f.get("gpu_slots")),
              autonomy: f.get("autonomy"),
            });
            await load(proposal.id);
            setSlots([]);
          });
        }}
      >
        {lab && <ModelLab key={unit+resume} unit={unit} lab={lab} ar={ar} resume={!!resume} />}
        <h2 className="text-lg font-bold">
          {t(
            "طلب فريق أو استئناف التأهيل",
            "Request a team or resume qualification",
          )}
        </h2>
        <label>
          {t("موظف اجتاز الفحص الفني فقط", "Resume a validated employee")}
          <select
            className={field}
            value={resume}
            onChange={(e) => setResume(e.target.value)}
          >
            <option value="">{t("فريق جديد", "New team")}</option>
            {catalog?.revisions
              .filter((x) => x.unit_id === unit)
              .map((x) => (
                <option key={x.id} value={x.id}>
                  {x.name} · {x.id.slice(0, 8)}
                </option>
              ))}
          </select>
        </label>
        <div className="grid gap-4 md:grid-cols-2">
          <label>
            {t("طبيعة الشركة", "Business")}
            <input className={field} name="business" required />
          </label>
          <label>
            {t("الأقسام، مفصولة بفواصل", "Departments, comma separated")}
            <input className={field} name="departments" required />
          </label>
        </div>
        {resume && (
          <label className="block">
            <input type="checkbox" name="requalify" />{" "}
            {t(
              "إصدار تأهيل جديد مع بقاء سجل المحاولات السابقة",
              "New qualification edition preserving prior attempts",
            )}
          </label>
        )}
        <label>
          {t("صف الاحتياج الوظيفي", "Describe staffing needs")}
          <textarea name="needs" className={field} required minLength={5} />
        </label>
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-5">
          {["count", "tokens", "concurrency", "gpu_slots"].map((k, i) => (
            <label key={k}>
              {
                [
                  t("العدد", "People"),
                  t("الرموز", "Tokens"),
                  t("التزامن", "Concurrency"),
                  t("فتحات GPU", "GPU slots"),
                ][i]
              }
              <input
                className={field}
                name={k}
                type="number"
                min={1}
                required
                disabled={!!resume && i === 0}
                key={k + (i === 1 ? resume : "")}
                defaultValue={i === 1 ? (resume ? 160000 : 50000) : 1}
              />
            </label>
          ))}
          <label>
            {t("الاستقلالية", "Autonomy")}
            <select name="autonomy" className={field}>
              <option value="supervised">{t("بإشراف", "Supervised")}</option>
              <option value="restricted">{t("مقيّد", "Restricted")}</option>
            </select>
          </label>
        </div>
        <button className={btn} disabled={busy || !unit || !company}>
          {busy
            ? t("جارٍ التنفيذ", "Working")
            : t("معاينة الخطة", "Preview plan")}
        </button>
      </form>
      {plan && (
        <section className={card}>
          <h2 className="text-xl font-bold">
            {t("خطة القوى العاملة", "Workforce plan")} ·{" "}
            {plan.body.demand.count}
          </h2>
          <p>{plan.body.demand.needs}</p>
          <p>
            {plan.body.runtime && <strong className="block">{t("نموذج الموظف","Employee model")} · {plan.body.runtime.spec.model} · {plan.body.runtime.spec.version.slice(0,12)} · {plan.body.runtime.id.slice(0,8)}</strong>}
            {t("نموذج التخطيط","Planner model")} · {plan.body.model.model_name} · {plan.body.estimated_tokens}{" "}
            {t("رمز تقديري", "estimated tokens")} · {plan.body.planner_tokens}{" "}
            {t("للتخطيط", "planner tokens")}
          </p>
          {plan.preflight && <section aria-live="polite">
            <h3>{t("فحص الرموز قبل الاعتماد","Token preflight")} · {t("الرصيد","Balance")} {plan.preflight.balance ?? "—"}</h3>
            {plan.preflight.error && <p role="alert">{plan.preflight.error}</p>}
            <table><thead><tr>{[t("الحالة","Case"),t("الإدخال","Input"),t("الإخراج","Output"),t("السياق","Context"),t("النتيجة","Result")].map(h=><th key={h}>{h}</th>)}</tr></thead>
            <tbody>{plan.preflight.rows.map((r,i)=><tr key={i}><td>{r.case}</td><td>{r.input}</td><td>{r.output}</td><td>{r.context}</td><td>{r.error ?? "✓"}</td></tr>)}</tbody></table>
          </section>}
          {plan.body.technical && (
            <p>
              {t(
                "الفحص الفني المحفوظ · لا يثبت التأهيل المهني",
                "Retained technical pass · professional qualification still required",
              )}{" "}
              · {plan.body.technical.id}
            </p>
          )}
          <p>
            {t("سقف التكلفة التقديري", "Estimated cost ceiling")} ·{" "}
            {plan.body.cost
              ? plan.body.cost.upper_bound + " " + plan.body.cost.currency
              : t("لا توجد تسعيرة معتمدة", "No approved price")}
          </p>
          <code dir="ltr" className="block break-all text-xs">
            {plan.digest}
          </code>
          {plan.body.roles.map((x, index) => (
            <details key={x.role.name_en} className="border-t py-2">
              <summary className="cursor-pointer">
                {x.role.department} · {ar ? x.role.name_ar : x.role.name_en} ×{" "}
                {x.role.count}
              </summary>
              <p>{x.role.responsibilities.join(" · ")}</p>
              <p>{x.role.competencies.join(" · ")}</p>
              <p>
                {t("سيُنشأ", "New")} {x.new.join(" · ") || "—"}
              </p>
              <Fields value={x.pins} ar={ar} />
              {!slots.length && !x.pins.assessment && (
                <form
                  key={plan.id}
                  className="space-y-2 py-3"
                  onSubmit={(e) => {
                    e.preventDefault();
                    const data = new FormData(e.currentTarget);
                    run(async () => {
                      const next = await request<Plan>("/drafts/" + plan.id, {
                        index,
                        digest: plan.digest,
                        training: data.get("training"),
                        context: data.get("context"),
                      });
                      await load(next.id);
                    });
                  }}
                >
                  <label>
                    {t("تمرين التدريب", "Practice")}
                    <textarea
                      required
                      minLength={10}
                      maxLength={180}
                      className={field}
                      name="training"
                      defaultValue={x.role.training}
                    />
                  </label>
                  <label>
                    {t("سياق الحالة النهائية", "Final scenario context")}
                    <textarea
                      required
                      minLength={10}
                      maxLength={450}
                      className={field}
                      name="context"
                      defaultValue={x.case_context || x.role.exam}
                    />
                  </label>
                  <button disabled={busy} className={btn}>
                    {t("حفظ معاينة جديدة", "Save revised preview")}
                  </button>
                </form>
              )}
            </details>
          ))}
          <label>
            {t("سبب القرار بعد المراجعة", "Reason for reviewed decision")}
            <input
              className={field}
              minLength={5}
              value={reason}
              onChange={(e) => setReason(e.target.value)}
            />
          </label>
          {!slots.length && (
            <button
              className={btn}
              disabled={busy || reason.trim().length < 5 || (!!plan.body.runtime && !plan.preflight?.ok)}
              onClick={() => action("Approve")}
            >
              {label("Approve")}
            </button>
          )}
          <p>
            {t("حد الرموز", "Token ceiling")} {plan.body.demand.tokens} · GPU{" "}
            {plan.body.demand.gpu_slots} · {t("التزامن", "Concurrency")}{" "}
            {plan.body.demand.concurrency}
          </p>
          {slots.some((x) => x.stage === "Review") && (
            <button
              disabled={
                busy ||
                reason.trim().length < 5 ||
                !slots.some((x) => batch[x.expected] && x.stage === "Review")
              }
              className={btn}
              onClick={() => {
                const selected = slots.filter(
                  (x) => x.stage === "Review" && batch[x.expected],
                );
                if (
                  !confirm(
                    t(
                      "تنفيذ قرارات المسودات المحددة بالتتابع",
                      "Apply selected draft decisions in sequence",
                    ) +
                      "\n" +
                      selected
                        .map(
                          (x) =>
                            "#" +
                            x.slot +
                            " " +
                            x.details.review?.kind +
                            " · " +
                            x.details.review?.state,
                        )
                        .join("\n"),
                  )
                )
                  return;
                run(async () => {
                  try {
                    for (const row of selected)
                      await request(
                        "/plans/" + plan.id + "/" + row.slot,
                        {
                          action: "Review",
                          reason,
                          expected: row.expected,
                          digest: plan.digest,
                          mandate: grant?.id,
                        },
                        grant?.id,
                      );
                  } finally {
                    setBatch({});
                    await load(plan.id);
                  }
                });
              }}
            >
              {t("مراجعة المسودات المحددة", "Review selected drafts")}
            </button>
          )}
          {slots.map((x) => {
            const next =
              x.stage === "Placed"
                ? "Runtime"
                : x.stage === "Failed"
                  ? "Retry"
                  : x.stage;
            const percent = Math.round(
              (100 *
                Math.max(
                  0,
                  ...[...x.details.completed, x.stage].map((k) =>
                    steps.indexOf(k),
                  ),
                )) /
                (steps.length - 1),
            );
            return (
              <article key={x.slot} className="space-y-3 rounded-xl border p-4">
                <h3 className="font-semibold">
                  #{x.slot} ·{" "}
                  {ar ? x.details.role.name_ar : x.details.role.name_en} ·{" "}
                  {label(x.stage)}
                </h3>
                <progress
                  className="w-full accent-teal-700"
                  value={percent}
                  max={100}
                />
                <p>
                  {percent}% · {x.details.tokens}{" "}
                  {t("رمز مستخدم", "tokens used")} · {x.details.governance}
                </p>
                {x.stage === "RegistryReview" && (
                  <Fields value={x.details.registry_review} ar={ar} />
                )}
                {x.details.error && (
                  <p className="text-red-700">{x.details.error}</p>
                )}
                <details>
                  <summary className="cursor-pointer">
                    {t(
                      "المراحل والأدلة والنتائج",
                      "Steps, evidence and results",
                    )}
                  </summary>
                  <Fields value={x.details.review || x.details.pins} ar={ar} />
                  {x.details.course && (
                    <Fields value={x.details.course} ar={ar} />
                  )}
                  <p>{x.details.completed.map(label).join(" · ")}</p>
                </details>
                <p>
                  {t("سقف محجوز تراكمي", "Cumulative allocation")}{" "}
                  {x.details.reserved || 0} ·{" "}
                  {["Running", "Ready"].includes(x.stage)
                    ? t("بانتظار العامل", "Waiting for worker")
                    : x.stage === "Failed"
                      ? t("فشل التنفيذ", "Execution failed")
                      : ["Active", "Cancelled", "Remediation"].includes(x.stage)
                        ? label(x.stage)
                        : t("بانتظار قرار المالك", "Owner decision required")}
                </p>
                {x.stage === "Review" && (
                  <label>
                    <input
                      type="checkbox"
                      checked={!!batch[x.expected]}
                      onChange={(e) =>
                        setBatch({ ...batch, [x.expected]: e.target.checked })
                      }
                    />{" "}
                    {t("اختيار للمراجعة الجماعية", "Select for group review")}
                  </label>
                )}
                {x.details.evidence?.map((ev) => {
                  const v = x.details.evaluations?.[ev.id];
                  return (
                    <div
                      className="space-y-2 rounded-xl bg-slate-50 p-3"
                      key={ev.id}
                    >
                      <strong>
                        {v?.skill || ev.phase} · {ev.case} · #{ev.attempt}
                      </strong>
                      <details open={ev.id === x.details.pending_evidence}>
                        <summary>
                          {t("إجابة الموظف", "Employee answer")}
                        </summary>
                        <div dir="auto" className="whitespace-pre-wrap">
                          <AnswerText text={ev.answer} ar={ar} />
                        </div>
                      </details>
                      {v && (
                        <>
                          <p>
                            {v.score === null
                              ? t("غير محسوم", "Inconclusive")
                              : v.score + "/100"}{" "}
                            ·{" "}
                            {v.approved
                              ? t("مراجعة مقبولة", "Reviewed")
                              : v.approved === false
                                ? t(
                                    "تدريب تصحيحي مطلوب",
                                    "Remediation requested",
                                  )
                                : v.eligible
                                  ? t("يحتاج مراجعة", "Pending review")
                                  : t("غير مستوفٍ", "Not qualified")}{" "}
                            · {v.tokens} {t("رمز تقييم", "evaluation tokens")}
                          </p>
                          <p className="text-teal-900">
                            {v.strengths.join(" · ")}
                          </p>
                          <p className="text-red-800">
                            {v.weaknesses.join(" · ")}
                          </p>
                          {(!v.eligible || v.approved === false) && (
                            <p>
                              {t("التدريب التصحيحي", "Remediation")} ·{" "}
                              {v.practice}
                            </p>
                          )}
                          <details>
                            <summary>
                              {t(
                                "الحسابات وأدلة التقييم",
                                "Calculations and evidence",
                              )}
                            </summary>
                            <Fields value={v.checks} ar={ar} />
                            <Fields value={v.semantic} ar={ar} />
                          </details>
                          {v.review && <p>{v.review}</p>}
                          {ev.id === x.details.pending_evidence &&
                            x.stage === "EvidenceReview" && (
                              <>
                                {v.eligible && (
                                  <>
                                    <input
                                      placeholder={t(
                                        "اقتبس دليلاً من الإجابة",
                                        "Quote evidence from this answer",
                                      )}
                                      className={field}
                                      value={quotes[ev.id] || ""}
                                      onChange={(e) =>
                                        setQuotes({
                                          ...quotes,
                                          [ev.id]: e.target.value,
                                        })
                                      }
                                    />
                                    <button
                                      className={btn}
                                      disabled={
                                        busy ||
                                        reason.trim().length < 5 ||
                                        (quotes[ev.id] || "").trim().length < 8
                                      }
                                      onClick={() => action(x.stage, x, true)}
                                    >
                                      {t("تأكيد الأدلة", "Confirm evidence")}
                                    </button>
                                  </>
                                )}
                                <button
                                  className="p-3 text-red-800"
                                  disabled={busy || reason.trim().length < 5}
                                  onClick={() => action(x.stage, x, false)}
                                >
                                  {t("طلب تدريب تصحيحي", "Request remediation")}
                                </button>
                              </>
                            )}
                        </>
                      )}
                    </div>
                  );
                })}
                {x.stage === "Placement" && (
                  <div className="grid gap-3 md:grid-cols-2">
                    <label>
                      {t("الشاغر المعتمد", "Approved vacancy")}
                      <select
                        className={field}
                        value={target.binding}
                        onChange={(e) =>
                          setTarget({ ...target, binding: e.target.value })
                        }
                      >
                        <option value="">—</option>
                        {catalog?.bindings
                          .filter(
                            (v) =>
                              v.company_id === company &&
                              v.blueprint_id === x.details.pins.blueprint,
                          )
                          .map((v) => (
                            <option key={v.id} value={v.id}>
                              {v.name}
                            </option>
                          ))}
                      </select>
                    </label>
                    <label>
                      {t("مركز التكلفة", "Cost center")}
                      <select
                        className={field}
                        value={target.cost_center}
                        onChange={(e) =>
                          setTarget({ ...target, cost_center: e.target.value })
                        }
                      >
                        <option value="">—</option>
                        {catalog?.centers
                          .filter((v) => v.company_id === company)
                          .map((v) => (
                            <option key={v.id} value={v.id}>
                              {v.name} · {v.available}
                            </option>
                          ))}
                      </select>
                    </label>
                    <label>
                      {t("المبلغ المحجوز", "Reserve")}
                      <input
                        type="number"
                        min="0.01"
                        step="0.01"
                        className={field}
                        value={target.amount}
                        onChange={(e) =>
                          setTarget({ ...target, amount: e.target.value })
                        }
                      />
                    </label>
                    <label>
                      {t("تاريخ الانتهاء", "End")}
                      <input
                        type="datetime-local"
                        className={field}
                        value={target.end}
                        onChange={(e) =>
                          setTarget({ ...target, end: e.target.value })
                        }
                      />
                    </label>
                  </div>
                )}
                {x.details.review && (
                  <p>
                    {x.details.review.kind} · {x.details.review.state}
                  </p>
                )}
                {![
                  "Ready",
                  "EvidenceReview",
                  "Remediation",
                  "Running",
                  "Cancelled",
                  "Active",
                ].includes(x.stage) && (
                  <button
                    className={btn}
                    disabled={busy || reason.trim().length < 5}
                    onClick={() => action(next, x)}
                  >
                    {x.stage === "Review"
                      ? x.details.review?.state === "Draft"
                        ? t("تقديم المسودة", "Submit draft")
                        : t("اعتماد بعد المراجعة", "Approve reviewed draft")
                      : label(next)}
                  </button>
                )}
                {!["Cancelled", "Active", "Placed"].includes(x.stage) && (
                  <button
                    disabled={busy || reason.trim().length < 5}
                    className="mx-3 text-red-800"
                    onClick={() => action("Cancel", x)}
                  >
                    {label("Cancel")}
                  </button>
                )}
              </article>
            );
          })}
        </section>
      )}
    </div>
  );
}
export default function Page() {
  return (
    <AppShell
      titleAr="بناء القوى العاملة"
      titleEn="Workforce Builder"
      subtitleAr="التخطيط والتأهيل وقرارات المالك"
      subtitleEn="Planning, qualification and owner decisions"
    >
      <Builder />
    </AppShell>
  );
}
