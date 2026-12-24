"use client";
import { FormEvent, useEffect, useState } from "react";
import { API_URL, apiFetch } from "@/lib/api";
import { useLang } from "@/components/AppShell";

type Term = {
  id: string;
  kind: string;
  name_ar: string;
  name_en: string;
  level?: string;
  weight: number;
  mandatory: boolean;
  passed?: boolean;
  result?: string;
  achieved?: string;
  edge?: string;
  certificate?: string;
};
type Opening = {
  id: string;
  seq: number;
  state: string;
  version: number;
  own: boolean;
  actions: string[];
  run: string | null;
  shortlist: string[];
  expires: string;
  spec: {
    title_ar: string;
    title_en: string;
    requirements: Term[];
    policy: string;
    input: { count: number; blueprint: string; reason: string };
  };
};
type Match = {
  profile: string;
  profile_version: number;
  revision: string;
  name: string | null;
  current: boolean;
  eligible: boolean;
  rank: number | null;
  outcome: string;
  score: string | null;
  observed: number;
  required: number;
  earned: number;
  possible: number;
  technical: string;
  checked_at: string;
  items: Term[];
  failures: string[];
  advice: string[];
  evidence: { certificate: string; program: string; status: string }[];
  recommendations: { action: string; program?: string; id: string }[];
};
type Entry = {
  seq: number;
  actor: string;
  state: string;
  reason: string;
  created_at: string;
  run: string | null;
};
const labels: Record<string, string> = {
  Submit: "إرسال للمراجعة",
  Approve: "اعتماد الطلب",
  Match: "إجراء المطابقة",
  Add: "إضافة للقائمة",
  Remove: "إزالة من القائمة",
  Review: "طلب مراجعة الترشيح",
  Recommend: "اعتماد الترشيح",
  Reject: "رفض الترشيح",
  Return: "إعادة للتقييم",
  Close: "إغلاق الطلب",
  Cancel: "إلغاء الطلب",
  Draft: "مسودة",
  PendingReview: "بانتظار المراجعة",
  ApprovedForMatching: "معتمد للمطابقة",
  CandidatesReady: "النتائج جاهزة",
  UnderReview: "قيد المراجعة",
  Closed: "مغلق",
  Cancelled: "ملغى",
  Expired: "منتهي",
  Revoked: "مسحوب",
  Suspended: "معلق",
  Qualified: "مؤهل",
  TechnicallyValidated: "متحقق تقنيًا",
  ProfessionallyQualified: "مؤهل مهنيًا",
  QualifiedWithOptionalGaps: "مؤهل مع فجوات اختيارية",
  InsufficientEvidence: "أدلة غير كافية",
  MandatoryRequirementFailed: "فشل شرط إلزامي",
  StaleEvidence: "أدلة قديمة",
  MissingCompetency: "كفاءة مفقودة",
  MissingCertificate: "شهادة مفقودة",
  MissingSpecialization: "تخصص مفقود",
  InsufficientLevel: "مستوى غير كافٍ",
  ExactMatch: "تطابق مباشر",
  ApprovedEquivalence: "تكافؤ معتمد",
  UnsupportedEquivalence: "تكافؤ غير معتمد",
  Ambiguous: "ربط ملتبس",
  Satisfied: "مستوفى",
  Disqualified: "مستبعد",
  Competency: "كفاءة",
  Certificate: "شهادة",
  Specialization: "تخصص",
  ExcludedProgram: "برنامج مانع",
  AdditionalAssessment: "تقييم إضافي",
  ExistingProgram: "برنامج معتمد",
  Requalification: "إعادة تأهيل",
  HumanReview: "مراجعة بشرية",
  CertificateRenewal: "تجديد الشهادة",
  NewSpecialization: "تخصص جديد",
  ChangedMapping: "تغيّر الربط",
  InvalidTechnicalRevision: "إصدار تقني غير صالح",
};
const card =
  "space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm";
const btn =
  "rounded-lg border border-slate-300 bg-white px-3 py-2 font-medium text-slate-800 hover:bg-slate-100 disabled:opacity-40";
const primary =
  "rounded-lg bg-blue-700 px-4 py-2 font-medium text-white hover:bg-blue-800 disabled:opacity-40";
const field =
  "block mt-1 w-full rounded-lg border border-slate-300 p-2 font-normal";
const ids = (s: string) =>
  s
    .split(/[,،]/)
    .map((x) => x.trim())
    .filter(Boolean);
export function Recruitment({ unitId }: { unitId: string }) {
  const ar = useLang().lang === "ar",
    t = (en: string, arabic: string) => (ar ? arabic : en);
  const label = (key: string) =>
    ar ? labels[key] || key : key.replace(/([a-z])([A-Z])/g, "$1 $2");
  const date = (s: string) => new Date(s).toLocaleString(ar ? "ar" : "en");
  const root = API_URL + "/api/v2/factory/recruitment/" + unitId;
  const [rows, setRows] = useState<Opening[]>([]),
    [rights, grant] = useState<string[]>([]),
    [id, select] = useState(""),
    [next, more] = useState(""),
    [after, page] = useState(""),
    [q, search] = useState(""),
    [tick, refresh] = useState(0);
  const [busy, wait] = useState(true),
    [error, fail] = useState(""),
    [edit, editor] = useState(false),
    [previous, revise] = useState(""),
    [terms, setTerms] = useState(0),
    [reason, explain] = useState("");
  const [items, results] = useState<Match[]>([]),
    [offset, skip] = useState(0),
    [following, forward] = useState<number | null>(null),
    [picked, pick] = useState<string[]>([]),
    [compare, show] = useState(false),
    [entries, history] = useState<Entry[]>([]),
    [filter, narrow] = useState("");
  const selected = rows.find((x) => x.id === id);
  const can = (cap: string) => rights.includes(cap);
  function reset() {
    pick([]);
    show(false);
    skip(0);
    narrow("");
    results([]);
    history([]);
    explain("");
  }
  async function read(path: string, signal: AbortSignal) {
    const r = await apiFetch(root + path, { signal, cache: "no-store" });
    if (!r.ok) throw Error(String(r.status));
    return r.json();
  }
  useEffect(() => {
    const c = new AbortController();
    wait(true);
    fail("");
    results([]);
    history([]);
    forward(null);
    (async () => {
      const d = await read(
        "?" + new URLSearchParams({ q, ...(after ? { after } : {}) }),
        c.signal,
      );
      if (c.signal.aborted) return;
      grant(d.rights);
      setRows(d.items);
      more(d.after || "");
      const r: Opening | undefined = d.items.find((x: Opening) => x.id === id);
      if (!r) return;
      if (r.run) {
        const params = new URLSearchParams({
          offset: String(compare ? 0 : offset),
        });
        if (compare) picked.forEach((p) => params.append("profiles", p));
        const response = await read("/" + id + "/results?" + params, c.signal);
        if (c.signal.aborted) return;
        results(response.items);
        forward(response.next);
      }
      if (d.rights.includes("audit")) {
        const h = await read("/" + id + "/history", c.signal);
        if (!c.signal.aborted) history(h);
      }
    })()
      .catch((e) => {
        if (!c.signal.aborted) {
          fail(e.message);
          grant([]);
          setRows([]);
        }
      })
      .finally(() => {
        if (!c.signal.aborted) wait(false);
      });
    return () => c.abort();
  }, [root, id, after, q, tick, offset, compare]);
  async function send(path: string, body: object) {
    if (
      !window.confirm(
        t("Confirm this professional decision?", "تأكيد هذا الإجراء المهني؟"),
      )
    )
      return;
    wait(true);
    fail("");
    try {
      const r = await apiFetch(root + path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...body, key: crypto.randomUUID() }),
      });
      if (!r.ok) throw Error(String(r.status));
      const d = await r.json();
      reset();
      editor(false);
      select(d.id);
      if (!path) {
        page("");
        search(d.id);
      }
      refresh((n) => n + 1);
    } catch (e) {
      fail((e as Error).message);
      wait(false);
    }
  }
  function create(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const v = Object.fromEntries(new FormData(e.currentTarget)) as Record<
      string,
      string
    >;
    send("", {
      blueprint: v.blueprint.trim(),
      programs: ids(v.programs),
      specialization: v.specialization.trim() || null,
      excluded: ids(v.excluded),
      count: Number(v.count),
      reason: v.reason,
      previous: previous || null,
      expires: new Date(v.expires).toISOString(),
      criteria: Array.from({ length: terms }, (_, i) => ({
        id: v["id" + i].trim(),
        level: v["level" + i],
        mandatory: !!v["mandatory" + i],
        weight: Number(v["weight" + i]),
      })),
    });
  }
  function command(kind: string, profile?: string) {
    if (selected)
      send("/" + id + "/actions", { seq: selected.seq, reason, kind, profile });
  }
  function back() {
    select("");
    reset();
    page("");
    search("");
    editor(false);
    refresh((n) => n + 1);
  }
  function start(old = "") {
    reset();
    revise(old);
    setTerms(0);
    editor(true);
  }
  const allowed = !busy && reason.trim().length >= 4;
  return (
    <section
      data-testid="recruitment"
      dir={ar ? "rtl" : "ltr"}
      className="space-y-4 text-sm break-words"
    >
      <header className="rounded-xl bg-slate-900 p-6 text-white space-y-2">
        <h2 className="font-bold text-xl">
          {t("Professional recruitment", "الاستقطاب المهني")}
        </h2>
        <p className="text-blue-100">
          {t(
            "Internal review only. A recommendation does not hire or activate an employee.",
            "مراجعة داخلية فقط. الترشيح لا يعني التوظيف أو التشغيل.",
          )}
        </p>
      </header>
      <nav className="flex flex-wrap gap-2">
        <button className={btn} disabled={busy} onClick={back}>
          {t("Requests", "طلبات الاستقطاب")}
        </button>
        {can("create") && (
          <button className={primary} disabled={busy} onClick={() => start()}>
            {t("New request", "طلب جديد")}
          </button>
        )}
      </nav>
      {busy && <p role="status">{t("Loading…", "جار التحميل…")}</p>}
      {error && (
        <p role="alert" className="rounded-lg bg-red-50 p-3 text-red-900">
          {error === "403"
            ? t("Access denied", "الوصول مرفوض")
            : t(
                "Could not complete the request. Check scope, current evidence and version.",
                "تعذر إكمال الطلب. تحقّق من النطاق والأدلة والإصدار.",
              )}
        </p>
      )}
      {edit && can("create") ? (
        <form className={card} onSubmit={create} key={previous}>
          <h3 className="font-bold">
            {t("Job requirements", "متطلبات الوظيفة")}
          </h3>
          <p>
            {t(
              "Use exact approved revision IDs. Specify a required program or competency when the job has none.",
              "استخدم معرفات إصدارات معتمدة. حدد برنامجًا أو كفاءة إلزامية عند غيابها في الوظيفة.",
            )}
          </p>
          <div className="grid gap-4 md:grid-cols-2">
            <label>
              {t("Approved blueprint ID", "معرف القالب المعتمد")}
              <input required className={field} name="blueprint" />
            </label>
            <label>
              {t(
                "Required program IDs, comma separated",
                "معرفات البرامج الإلزامية بفواصل",
              )}
              <input className={field} name="programs" />
            </label>
            <label>
              {t("Specialization program ID", "معرف برنامج التخصص")}
              <input className={field} name="specialization" />
            </label>
            <label>
              {t("Excluded program IDs", "معرفات البرامج المانعة")}
              <input className={field} name="excluded" />
            </label>
            <label>
              {t("Requested count", "العدد المطلوب")}
              <input
                required
                type="number"
                min="1"
                max="20"
                defaultValue={2}
                className={field}
                name="count"
              />
            </label>
            <label>
              {t("Expires locally", "الانتهاء بالتوقيت المحلي")}
              <input
                required
                type="datetime-local"
                className={field}
                name="expires"
              />
            </label>
          </div>
          {Array.from({ length: terms }, (_, i) => (
            <fieldset
              key={i}
              className="grid gap-3 sm:grid-cols-2 rounded-lg bg-slate-50 p-4"
            >
              <legend>
                {t("Competency", "كفاءة")} {i + 1}
              </legend>
              <label>
                {t("Competency revision", "إصدار الكفاءة")}
                <input className={field} name={"id" + i} required />
              </label>
              <label>
                {t("Minimum level", "المستوى الأدنى")}
                <input className={field} name={"level" + i} required />
              </label>
              <label>
                <input type="checkbox" defaultChecked name={"mandatory" + i} />{" "}
                {t("Mandatory", "إلزامي")}
              </label>
              <label>
                {t("Optional weight", "وزن الاختياري")}
                <input
                  className={field}
                  name={"weight" + i}
                  type="number"
                  min="1"
                  max="100"
                  required
                  defaultValue={1}
                />
              </label>
            </fieldset>
          ))}
          <button
            type="button"
            className={btn}
            disabled={terms >= 32}
            onClick={() => setTerms((n) => n + 1)}
          >
            {t("Add competency", "إضافة كفاءة")}
          </button>
          {terms > 0 && (
            <button
              type="button"
              className={btn}
              onClick={() => setTerms((n) => n - 1)}
            >
              {t("Remove last", "حذف الأخير")}
            </button>
          )}
          <label className="block">
            {t("Justification", "المبرر")}
            <textarea
              name="reason"
              className={field}
              minLength={4}
              maxLength={300}
              required
            />
          </label>
          <button className={primary} disabled={busy}>
            {t("Save draft", "حفظ المسودة")}
          </button>
        </form>
      ) : !selected ? (
        <div className={card}>
          <form
            className="flex gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              page("");
              search(String(new FormData(e.currentTarget).get("q") || ""));
            }}
          >
            <input
              name="q"
              className={field}
              aria-label={t("Job or request", "الوظيفة أو الطلب")}
              placeholder={t("Job title or request ID", "المسمى أو معرف الطلب")}
            />
            <button className={btn}>{t("Search", "بحث")}</button>
          </form>
          {!busy && !rows.length && (
            <p>{t("No visible requests", "لا طلبات ظاهرة")}</p>
          )}
          {rows.map((r) => (
            <article key={r.id} className="border-t pt-4">
              <button
                className="font-semibold text-blue-800"
                onClick={() => {
                  reset();
                  select(r.id);
                }}
              >
                {ar ? r.spec.title_ar : r.spec.title_en} · v{r.version}
              </button>
              <p>
                {label(r.state)} · {r.spec.input.reason}
              </p>
              <small>{r.id}</small>
            </article>
          ))}
          {next && (
            <button className={btn} onClick={() => page(next)}>
              {t("More requests", "طلبات أخرى")}
            </button>
          )}
        </div>
      ) : (
        <>
          <article className={card}>
            <div className="flex justify-between gap-2">
              <h3 className="text-lg font-bold">
                {ar ? selected.spec.title_ar : selected.spec.title_en} · v
                {selected.version}
              </h3>
              <span
                data-testid="request-state"
                className="rounded-lg bg-blue-50 px-3 py-2 text-blue-900"
              >
                {label(selected.state)}
              </span>
            </div>
            <p>{selected.spec.input.reason}</p>
            <p>
              {t("Expires", "الانتهاء")} {date(selected.expires)} ·{" "}
              {selected.spec.policy} · {t("Shortlist", "القائمة المختصرة")}{" "}
              {selected.shortlist.length}/{selected.spec.input.count}
            </p>
            <small>{selected.id}</small>
            {selected.spec.requirements.map((r) => (
              <p key={r.id}>
                {label(r.kind)} · {ar ? r.name_ar : r.name_en} · {r.level}{" "}
                {r.mandatory
                  ? t("Required", "إلزامي")
                  : t("Weight", "الوزن") + " " + r.weight}
              </p>
            ))}
            {selected.actions.length > 0 && (
              <label className="block">
                {t("Decision reason", "سبب القرار")}
                <input
                  name="decision"
                  className={field}
                  value={reason}
                  onChange={(e) => explain(e.target.value)}
                  maxLength={300}
                />
              </label>
            )}
            <div className="flex gap-2 flex-wrap">
              {selected.actions
                .filter((k) => !["Add", "Remove"].includes(k))
                .map((k) => (
                  <button
                    key={k}
                    disabled={
                      !allowed || (k === "Review" && !selected.shortlist.length)
                    }
                    className={k === "Cancel" ? btn : primary}
                    onClick={() => command(k)}
                  >
                    {label(k)}
                  </button>
                ))}
            </div>
            {selected.own &&
              can("create") &&
              ["Cancelled", "Expired"].includes(selected.state) && (
                <button className={btn} onClick={() => start(id)}>
                  {t("New revision", "إصدار جديد")}
                </button>
              )}
          </article>
          {selected.run && (
            <div className={card}>
              <h3 className="font-bold">
                {t("Ranked evidence and gaps", "ترتيب الأدلة والفجوات")}
              </h3>
              <p>
                {t(
                  "Scores are weighted evidence, not probabilities. Availability unknown. Ranks belong to the recorded scan.",
                  "الدرجات أوزان للأدلة وليست احتمالات. التوفر غير معروف. الترتيب يخص جولة الفحص المسجلة.",
                )}
              </p>
              <div className="flex flex-wrap gap-2">
                <select
                  className={btn}
                  value={filter}
                  aria-label={t("Filter page", "تصفية الصفحة")}
                  onChange={(e) => narrow(e.target.value)}
                >
                  <option value="">{t("All on page", "كل الصفحة")}</option>
                  <option value="pass">{t("Qualified", "مؤهل")}</option>
                  <option value="gap">{t("Not qualified", "غير مؤهل")}</option>
                </select>
                {can("compare") && (
                  <button
                    disabled={!compare && !picked.length}
                    className={btn}
                    onClick={() => show(!compare)}
                  >
                    {compare
                      ? t("Show ranking", "عرض الترتيب")
                      : t("Compare selected", "مقارنة المحددين")}
                  </button>
                )}
              </div>
              {!busy && !items.length && (
                <p>
                  {t(
                    "No results. Consider a separate manufacturing review.",
                    "لا نتائج. يمكن مراجعة الحاجة للتصنيع بشكل مستقل.",
                  )}
                </p>
              )}
              <div className="grid gap-3 lg:grid-cols-2">
                {items
                  .filter((m) => !filter || (filter === "pass") === m.eligible)
                  .map((m) => (
                    <article
                      key={m.profile}
                      className="rounded-lg border p-4 space-y-3"
                      data-testid="candidate"
                    >
                      <div className="flex justify-between">
                        <strong>
                          {m.rank ?? "—"} ·{" "}
                          {m.name ?? t("Historical", "تاريخي")} · v
                          {m.profile_version}
                        </strong>
                        <strong>{m.score ?? "—"}</strong>
                      </div>
                      {!m.current && (
                        <p role="alert" className="text-red-800">
                          {t(
                            "Outdated or historical decision. Recheck before review.",
                            "قرار سابق أو قديم. أعد التحقق قبل المراجعة.",
                          )}
                        </p>
                      )}
                      <p>
                        {label(m.outcome)} · {label(m.technical)} ·{" "}
                        {date(m.checked_at)}
                      </p>
                      <p>
                        {t("Evidence", "الأدلة")} {m.observed}/{m.required} ·{" "}
                        {t("Weight", "الوزن")} {m.earned}/{m.possible}
                      </p>
                      {m.failures.map((x, i) => (
                        <p key={i}>{label(x)}</p>
                      ))}
                      {m.evidence.map((e) => (
                        <p key={e.certificate}>
                          {label(e.status)} · {e.certificate} · {e.program}
                        </p>
                      ))}
                      {m.items.map((i) => (
                        <div className="border-t pt-2" key={i.id}>
                          <p>
                            {ar ? i.name_ar : i.name_en} ·{" "}
                            {i.mandatory ? t("Required", "إلزامي") : i.weight} ·{" "}
                            {label(i.result || "")}
                          </p>
                          {i.level && (
                            <p>
                              {t("Required / observed", "المطلوب / المحقق")}{" "}
                              {i.level} / {i.achieved ?? "—"}
                            </p>
                          )}
                          {i.edge && (
                            <small>
                              {t("Directed equivalence", "تكافؤ موجه")} ·{" "}
                              {i.edge}
                            </small>
                          )}
                        </div>
                      ))}
                      {m.recommendations.map((g) => (
                        <p key={g.id} className="bg-amber-50 p-2">
                          {label(g.action)} {g.program}
                        </p>
                      ))}
                      {m.advice.map((k) => (
                        <p key={k}>{label(k)}</p>
                      ))}
                      {can("compare") && !compare && (
                        <label className="block">
                          <input
                            type="checkbox"
                            checked={picked.includes(m.profile)}
                            disabled={
                              !picked.includes(m.profile) && picked.length >= 20
                            }
                            onChange={(e) =>
                              pick(
                                e.target.checked
                                  ? [...picked, m.profile]
                                  : picked.filter((x) => x !== m.profile),
                              )
                            }
                          />{" "}
                          {t("Select for comparison", "تحديد للمقارنة")}
                        </label>
                      )}
                      {selected.shortlist.includes(m.profile) ? (
                        <>
                          <strong>{t("Shortlisted", "ضمن القائمة")}</strong>
                          {selected.actions.includes("Remove") && (
                            <button
                              disabled={!allowed}
                              className={btn}
                              onClick={() => command("Remove", m.profile)}
                            >
                              {label("Remove")}
                            </button>
                          )}
                        </>
                      ) : (
                        m.eligible &&
                        m.current &&
                        selected.actions.includes("Add") && (
                          <button
                            disabled={
                              !allowed ||
                              selected.shortlist.length >=
                                selected.spec.input.count
                            }
                            className={btn}
                            onClick={() => command("Add", m.profile)}
                          >
                            {label("Add")}
                          </button>
                        )
                      )}
                    </article>
                  ))}
              </div>
              {!compare && offset > 0 && (
                <button className={btn} onClick={() => skip(offset - 20)}>
                  {t("Previous", "السابق")}
                </button>
              )}
              {!compare && following !== null && (
                <button className={btn} onClick={() => skip(following)}>
                  {t("Next", "التالي")}
                </button>
              )}
            </div>
          )}
          {!!entries.length && (
            <details className={card}>
              <summary>{t("Decision history", "سجل القرارات")}</summary>
              {entries.map((e) => (
                <p key={e.seq}>
                  {label(e.state)} · {date(e.created_at)} · {e.reason} ·{" "}
                  {e.actor}
                </p>
              ))}
            </details>
          )}
        </>
      )}
    </section>
  );
}
