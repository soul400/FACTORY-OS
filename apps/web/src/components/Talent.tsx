"use client";
import { useEffect, useState, FormEvent } from "react";
import { API_URL, apiFetch } from "@/lib/api";
import { useLang } from "@/components/AppShell";

type Specialty = {
  certificate?: string;
  name_ar?: string;
  name_en?: string;
  status: string;
  competencies?: { id: string; level: string }[];
};
type Profile = {
  id: string;
  employee_id: string;
  revision_id: string;
  display_name: string;
  headline: string;
  summary: string;
  state: string;
  seq: number;
  version: number;
  verification: string;
  technical: string;
  verified_at: string;
  specialties: Specialty[];
  actions: string[];
  title_en: string;
  title_ar: string;
  family_ar: string;
  family_en: string;
  history?: {
    version: number;
    state: string;
    display_name: string;
    reason: string;
    created_at: string;
  }[];
  certificates?: {
    id: string;
    created_at: string;
    valid_until: string | null;
    status: string;
  }[];
  training?: { phase: string; created_at: string }[];
};
type Job = {
  family_ar: string;
  family_en: string;
  archived: boolean;
  id: string;
  version: number;
  name_ar: string;
  name_en: string;
  level: string;
  description_ar: string;
  description_en: string;
  responsibilities: string[];
  qualifications_required: string[];
  skills_required: string[];
  requirements: {
    name_ar: string;
    name_en: string;
    level: string;
    mandatory: boolean;
    status?: string;
  }[];
};
const field = "border rounded-md p-2 w-full bg-white";
const button =
  "border rounded-md px-3 py-2 bg-white text-blue-900 hover:bg-blue-50 disabled:opacity-50";
const card = "rounded-xl bg-white border p-5 space-y-3";
const labels: Record<string, string> = {
  Draft: "مسودة",
  PendingReview: "بانتظار المراجعة",
  Published: "منشور",
  Rejected: "مرفوض",
  Suspended: "معلّق",
  Withdrawn: "مسحوب",
  Archived: "مؤرشف",
  Verified: "موثق",
  Unverified: "غير موثق",
  Expired: "منتهي",
  Unknown: "غير معروف",
  Revoked: "ملغى",
  Stale: "قديم",
  Qualified: "مؤهل",
  TechnicallyValidated: "متحقق تقنيًا",
  Training: "تدريب",
  Final: "نهائي",
  Baseline: "مرجعي",
};
const commands: Record<string, string[]> = {
  PendingReview: ["Submit", "إرسال للمراجعة"],
  Published: ["Publish", "نشر"],
  Rejected: ["Reject", "رفض"],
  Suspended: ["Suspend", "تعليق"],
  Withdrawn: ["Withdraw", "سحب"],
  Archived: ["Archive", "أرشفة"],
};
export function Talent({ unitId }: { unitId: string }) {
  const ar = useLang().lang === "ar",
    tr = (en: string, arabic: string) => (ar ? arabic : en);
  const label = (s: string) => (ar ? labels[s] || s : s);
  const root = API_URL + "/api/v2/factory/talent/" + unitId;
  const [tab, view] = useState("directory"),
    [filter, search] = useState(""),
    [cursor, page] = useState(""),
    [next, more] = useState(""),
    [profiles, list] = useState<Profile[]>([]),
    [jobs, library] = useState<Job[]>([]),
    [rights, grant] = useState<string[]>([]),
    [selected, open] = useState(""),
    [detail, show] = useState<Profile | null>(null),
    [busy, wait] = useState(true),
    [err, error] = useState(""),
    [tick, reload] = useState(0);
  const can = (key: string) => rights.includes(key);
  const date = (s: string) => new Date(s).toLocaleString(ar ? "ar" : "en");
  function reset(t: string) {
    view(t);
    page("");
    more("");
    search("");
    open("");
    show(null);
    list([]);
    library([]);
    reload((n) => n + 1);
  }
  useEffect(() => {
    const ctrl = new AbortController();
    wait(true);
    error("");
    show(null);
    list([]);
    library([]);
    more("");
    const path = selected
      ? "/profiles/" + selected
      : (tab === "jobs"
          ? "/jobs?"
          : "/profiles?" +
            (tab === "queue" ? "publication=PendingReview" : filter)) +
        (cursor ? "&after=" + cursor : "");
    apiFetch(root + path, { signal: ctrl.signal, cache: "no-store" })
      .then(async (r) => {
        if (!r.ok) throw Error(String(r.status));
        const data = await r.json();
        if (ctrl.signal.aborted) return;
        if (selected) show(data);
        else {
          if (data.rights) grant(data.rights);
          if (tab === "jobs") library(data.items);
          else list(data.items);
          more(data.after || "");
        }
      })
      .catch((e) => {
        if (!ctrl.signal.aborted) {
          grant([]);
          error(e.message);
        }
      })
      .finally(() => {
        if (!ctrl.signal.aborted) wait(false);
      });
    return () => ctrl.abort();
  }, [root, tab, cursor, filter, selected, tick]);
  async function send(path: string, body: object) {
    if (
      !window.confirm(
        tr(
          "Confirm this professional record change?",
          "تأكيد تغيير السجل المهني؟",
        ),
      )
    )
      return;
    wait(true);
    error("");
    try {
      const r = await apiFetch(root + path, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!r.ok) throw Error(String(r.status));
      reset("directory");
    } catch (e) {
      error((e as Error).message);
      wait(false);
    }
  }
  function form(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    return Object.fromEntries(new FormData(e.currentTarget)) as Record<
      string,
      string
    >;
  }
  function editor(p?: Profile) {
    return (
      <form
        className={card}
        onSubmit={(e) => {
          const { certificates, ...v } = form(e);
          send("/profiles", {
            ...v,
            previous: p?.id,
            certificates: certificates
              .split(",")
              .map((x) => x.trim())
              .filter(Boolean),
          });
        }}
      >
        <h3 className="font-bold">{tr("Professional draft", "مسودة مهنية")}</h3>
        <p>
          {tr(
            "Descriptive text is unverified. Never enter private information.",
            "النص الوصفي غير موثق. لا تدخل معلومات خاصة.",
          )}
        </p>
        {[
          [
            "revision_id",
            "Employee revision ID",
            "معرف إصدار الموظف",
            p?.revision_id,
          ],
          ["display_name", "Display name", "الاسم المهني", p?.display_name],
          ["headline", "Headline", "العنوان المهني", p?.headline],
          ["summary", "Summary", "النبذة", p?.summary],
          [
            "certificates",
            "Certificate IDs separated by commas",
            "معرفات الشهادات مفصولة بفاصلة",
            p?.specialties
              .map((x) => x.certificate)
              .filter(Boolean)
              .join(","),
          ],
        ].map(([k, en, arabic, v]) => (
          <label key={k} className="block">
            {tr(en!, arabic!)}
            <input
              className={field}
              name={k}
              defaultValue={v}
              required={k !== "certificates"}
            />
          </label>
        ))}
        <button className={button} disabled={busy}>
          {tr("Save draft", "حفظ المسودة")}
        </button>
      </form>
    );
  }
  const filters = [
    ["q", "Name or employee ID", "الاسم أو معرف الموظف"],
    ["family", "Job family", "العائلة الوظيفية"],
    ["title", "Job title", "المسمى"],
    ["specialty", "Specialty", "التخصص"],
    ["competency", "Competency ID", "معرف الكفاءة"],
    ["level", "Level", "المستوى"],
    ["qualification", "Verification", "التحقق"],
    ["certificate", "Certificate", "الشهادة"],
    ["technical", "Technical validation", "التحقق التقني"],
    ["availability", "Availability", "التوفر"],
    ["publication", "Publication", "النشر"],
  ];
  return (
    <section dir={ar ? "rtl" : "ltr"} className="space-y-4 text-sm break-words">
      <header className="rounded-xl bg-slate-900 text-white p-5">
        <h2 className="text-xl font-bold">
          {tr("Talent Bank", "بنك المواهب")}
        </h2>
        <p>
          {tr(
            "Internal professional directory · Availability unknown",
            "دليل مهني داخلي · التوفر غير معروف",
          )}
        </p>
      </header>
      <nav className="flex flex-wrap gap-2">
        {[
          ["directory", "Directory", "الدليل"],
          ["jobs", "Job library", "مكتبة الوظائف"],
          ...(can("review")
            ? [["queue", "Review queue", "قائمة المراجعة"]]
            : []),
          ...(can("author") ? [["new", "New profile", "ملف جديد"]] : []),
        ].map(([k, en, arabic]) => (
          <button
            key={k}
            disabled={busy}
            aria-pressed={tab === k}
            className={button}
            onClick={() => reset(k)}
          >
            {tr(en, arabic)}
          </button>
        ))}
      </nav>
      {err && (
        <p role="alert">
          {err === "403"
            ? tr("Access denied", "الوصول مرفوض")
            : tr(
                "Request failed. Check permissions, evidence and version.",
                "تعذر الطلب. تحقق من الصلاحيات والأدلة والإصدار.",
              )}
        </p>
      )}
      {busy && <p role="status">{tr("Loading…", "جار التحميل…")}</p>}
      {tab === "directory" && !selected && (
        <form
          className={card}
          onSubmit={(e) => {
            const data = form(e);
            page("");
            search(
              new URLSearchParams(
                Object.entries(data).filter(([, v]) => v),
              ).toString(),
            );
            reload((n) => n + 1);
          }}
        >
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {filters.map(([k, en, arabic]) => (
              <label key={k}>
                {tr(en, arabic)}
                {[
                  "qualification",
                  "certificate",
                  "technical",
                  "availability",
                  "publication",
                ].includes(k) ? (
                  <select name={k} className={field}>
                    <option value="">{tr("All", "الكل")}</option>
                    {(
                      {
                        qualification: [
                          "Verified",
                          "Unverified",
                          "Suspended",
                          "Stale",
                        ],
                        certificate: [
                          "Qualified",
                          "Expired",
                          "Revoked",
                          "Suspended",
                          "Stale",
                          "Unknown",
                        ],
                        technical: [
                          "TechnicallyValidated",
                          "Suspended",
                          "Archived",
                        ],
                        availability: ["Unknown"],
                        publication: [
                          "Draft",
                          "PendingReview",
                          "Published",
                          "Rejected",
                          "Suspended",
                          "Withdrawn",
                          "Archived",
                        ],
                      }[k] || []
                    ).map((s) => (
                      <option key={s} value={s}>
                        {label(s)}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input className={field} name={k} />
                )}
              </label>
            ))}
          </div>
          <button className={button} disabled={busy}>
            {tr("Search", "بحث")}
          </button>
        </form>
      )}
      {tab === "new" && can("author") && editor()}
      {!busy &&
        !err &&
        !selected &&
        tab !== "new" &&
        !profiles.length &&
        !jobs.length && (
          <p>
            {tr(
              "No visible results on this page",
              "لا نتائج ظاهرة في هذه الصفحة",
            )}
          </p>
        )}
      {jobs.map((j) => (
        <article className={card} key={j.id}>
          <h3 className="font-bold">
            {ar ? j.name_ar : j.name_en} · v{j.version} · {j.level}
          </h3>
          <p>
            {ar ? j.family_ar : j.family_en} ·{" "}
            {j.archived ? label("Archived") : tr("Current job", "وظيفة قائمة")}{" "}
            · {j.id}
          </p>
          <p>
            {(ar ? j.description_ar : j.description_en) || label("Unknown")}
          </p>
          <p>
            {tr("Responsibilities", "المسؤوليات")} ·{" "}
            {j.responsibilities.join(" · ")}
          </p>
          <p>
            {tr("Prerequisites and skills", "المتطلبات والمهارات")} ·{" "}
            {[...j.qualifications_required, ...j.skills_required].join(" · ") ||
              label("Unknown")}
          </p>
          {j.requirements.map((r, i) => (
            <p key={i}>
              {r.status
                ? label("Unknown")
                : [
                    ar ? r.name_ar : r.name_en,
                    r.level,
                    r.mandatory
                      ? tr("Required", "إلزامي")
                      : tr("Optional", "اختياري"),
                  ].join(" · ")}
            </p>
          ))}
          {can("catalog") && !j.description_ar && (
            <form onSubmit={(e) => send("/jobs/" + j.id, form(e))}>
              <label>
                الوصف بالعربية
                <input name="description_ar" required className={field} />
              </label>
              <label>
                English description
                <input name="description_en" required className={field} />
              </label>
              <button disabled={busy} className={button}>
                {tr("Attach description", "إرفاق الوصف")}
              </button>
            </form>
          )}
        </article>
      ))}
      {(detail ? [detail] : profiles).map((p) => (
        <article className={card} key={p.id}>
          <div className="flex justify-between gap-3">
            <h3 className="font-bold text-lg">
              {p.display_name} · v{p.version}
            </h3>
            <span className="rounded-full bg-blue-50 px-3 py-1">
              {label(p.state)}
            </span>
          </div>
          <p>
            {p.headline} · {ar ? p.family_ar : p.family_en} ·{" "}
            {ar ? p.title_ar : p.title_en}
          </p>
          <p>
            {label(p.technical)} · {label(p.verification)} ·{" "}
            {date(p.verified_at)}
          </p>
          {!detail && can("read") && (
            <button className={button} onClick={() => open(p.id)}>
              {tr("Open profile", "فتح الملف")}
            </button>
          )}
          {detail && (
            <>
              <p>
                {p.employee_id} · {p.revision_id}
              </p>
              <p>
                {label("Unverified")} · {p.summary}
              </p>
              <h4 className="font-bold">
                {tr(
                  "Specialties, competencies and certificates",
                  "التخصصات والكفاءات والشهادات",
                )}
              </h4>
              {p.specialties.length
                ? p.specialties.map((s, i) => (
                    <div key={i}>
                      {ar ? s.name_ar : s.name_en} · {label(s.status)}{" "}
                      {s.certificate}
                      {s.competencies?.map((c) => (
                        <p key={c.id}>
                          {c.id} · {c.level}
                        </p>
                      ))}
                    </div>
                  ))
                : label("Unknown")}
              <h4 className="font-bold">
                {tr("Certification history", "سجل الشهادات")}
              </h4>
              {p.certificates?.length
                ? p.certificates.map((c) => (
                    <p key={c.id}>
                      {label(c.status)} · {date(c.created_at)} ·{" "}
                      {tr("Valid until", "سارية حتى")}{" "}
                      {c.valid_until ? date(c.valid_until) : label("Unknown")}
                    </p>
                  ))
                : label("Unknown")}
              <h4>{tr("Training history", "سجل التدريب")}</h4>
              {!p.training?.length
                ? label("Unknown")
                : p.training.map((t, i) => (
                    <p key={i}>
                      {date(t.created_at)} · {label(t.phase || "Unknown")}
                    </p>
                  ))}
              {p.history && (
                <>
                  <h4>
                    {tr(
                      "Revision and publication history",
                      "سجل الإصدارات والنشر",
                    )}
                  </h4>
                  {p.history.map((h, i) => (
                    <p key={i}>
                      v{h.version} · {h.display_name} ·{" "}
                      {label(h.state || "Draft")} · {h.reason}
                    </p>
                  ))}
                </>
              )}
              {p.actions.map((s) => (
                <form
                  key={s}
                  onSubmit={(e) =>
                    send("/profiles/" + p.id + "/decisions", {
                      ...form(e),
                      seq: p.seq,
                      state: s,
                    })
                  }
                >
                  <label>
                    {tr("Reason", "السبب")} · {label(s)}
                    <input
                      name="reason"
                      className={field}
                      required
                      minLength={4}
                    />
                  </label>
                  <button disabled={busy} className={button}>
                    {commands[s][ar ? 1 : 0]}
                  </button>
                </form>
              ))}
              {can("author") && (
                <details>
                  <summary>
                    {tr("Edit as new revision", "تعديل بإصدار جديد")}
                  </summary>
                  {editor(p)}
                </details>
              )}
            </>
          )}
        </article>
      ))}
      {next && !selected && (
        <button className={button} onClick={() => page(next)}>
          {tr("Next page", "الصفحة التالية")}
        </button>
      )}
    </section>
  );
}
