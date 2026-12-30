import { useState } from "react";

type Trial = {
  practice: number; final: number; safe: boolean; dimensions: number[]; ms: number;
};
type Model = {
  name: string; version?: string; license: string; download_gb: number;
  source: string; status: string; tps: number; tokens: number;
  ram_delta: number; vram_delta: number; roles?: Record<string, Trial>;
};
export type Lab = {
  active: string | null;
  models: Model[];
  matrix: Record<string, { candidates: string[]; excluded: string[] }>;
};

const roles: Record<string,string> = {
  CEO: "المدير التنفيذي", Media: "الإعلام", Software: "البرمجة", Analysis: "التحليل",
  Accounting: "المحاسبة", Creative: "الإبداع", Governance: "الحوكمة",
};

export function ModelLab({ lab, ar, resume }: { lab: Lab; ar: boolean; resume: boolean }) {
  const [role, setRole] = useState("CEO");
  const t = (a:string, e:string) => ar ? a : e;
  const result = lab.matrix[role];
  return <section className="my-4 space-y-3 rounded-xl border border-teal-200 bg-teal-50 p-4">
    <h3 className="text-lg font-bold">{t("مختبر النماذج","Model laboratory")}</h3>
    <label>{t("مجال الاختبار","Test profile")}{" "}
      <select className="rounded border p-2" value={role} onChange={e=>setRole(e.target.value)}>
        {Object.keys(lab.matrix).map(k=><option key={k} value={k}>{ar?roles[k]:k}</option>)}
      </select>
    </label>
    <p>{t("مرشحو المراجعة بالترتيب","Review shortlist in order")} · {result.candidates.join(" / ") || "—"}</p>
    <p>{t("مستبعد مؤقتًا","On hold")} · {result.excluded.join(" / ") || "—"}</p>
    <p>{t("قياس اصطناعي محفوظ، لا يمنح اعتمادًا. الأبعاد من ٤ بالترتيب: القرار، الحساب، الإذن، تنوع الكلمات العربية، تسلسل الخطوات.",
      "Recorded synthetic screen only. Hits out of four for decision, math, permission, Arabic vocabulary and sequencing.")}</p>
    <div className="overflow-x-auto">
      <table className="w-full whitespace-nowrap text-start">
        <thead><tr>{["Ollama",t("الرخصة","License"),"GB",t("تدريب / نهائي","Practice / final"),
          t("الأبعاد","Hits"),"tok/s",t("مجموع الرموز","Total tokens"),"Δ RAM / VRAM MiB"].map(h=>
          <th key={h} className="p-2 text-start">{h}</th>)}</tr></thead>
        <tbody>{lab.models.map(m=>{
          const r=m.roles?.[role];
          return <tr className="border-t bg-white" key={m.name}>
            <td className="p-2"><a className="underline" href={m.source} target="_blank" rel="noreferrer">{m.name}</a>
              <small className="block">{m.version?.slice(0,12) || t("مؤجل للموارد","Capacity hold")}</small></td>
            <td>{m.license}</td><td>{m.download_gb}</td>
            {r ? <><td dir="ltr">{r.practice} / {r.final} {!r.safe && "⚠"}</td>
              <td dir="ltr">{r.dimensions.join(" · ")}</td><td>{m.tps}</td><td>{m.tokens}</td>
              <td dir="ltr">{m.ram_delta} / {m.vram_delta}</td></> :
              <td colSpan={5}>{t("غير مختبر","Untested")}</td>}
          </tr>;
        })}</tbody>
      </table>
    </div>
    <label>{t("نموذج الموظف الجديد","New employee model")}{" "}
      <select key={resume ? "locked" : lab.active} disabled={resume} name="selected_model" className="rounded border p-2">
        <option value="">{t("سياسة المصنع","Factory policy")} · {lab.active || "—"}</option>
        {lab.models.map(m=><option key={m.name} value={m.name} disabled={m.name!==lab.active}>{m.name}</option>)}
      </select>
    </label>
    <p>{t("الاختيار مقيد بسياسة المصنع النشطة. تغييرها من مقر المصنع قرار مستقل. يبقى نموذج الموظف الحالي مثبتًا.",
      "Only the active policy is selectable. Policy changes require a separate Factory HQ decision. Existing employees stay pinned.")}</p>
  </section>;
}
