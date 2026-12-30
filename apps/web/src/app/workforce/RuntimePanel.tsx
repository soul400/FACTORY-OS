import { useState } from "react";
import type { Lab } from "./ModelLab";

type Spec = {
  model: string; version: string; threads: number; gpu_layers: number;
  ram: number; vram: number; context: number; input_limit: number; output_limit: number;
  timeout: number; think: boolean; concurrency: number; rate: number; currency: string;
  company_cost:number; employee_cost:number; task_cost:number;
  company_limit: number; employee_limit: number; task_limit: number;
};

export type Telemetry = {ram:number;vram:number;gpu:number} | null;
export type Runtime = {
  bindings:{unit_id:string;employee:string;revision:string;name:string;model:string;job:string;profile:string|null}[];
  templates: Record<string,Spec>;
  profiles: {id:string; unit_id:string; spec:Spec; job_code:string; active:boolean; employees:string[]}[];
  free: Telemetry;
  providers: Record<string,string>;
  usage: {profile:string; company:string;employee:string;task:string;reserved:number;model:string|null;
    duration_ms:number|null;input_tokens:number|null;output_tokens:number|null;cost:number;estimated:boolean}[];
};

type Props = {lab:Lab;unit:string;ar:boolean;busy:boolean;submit:(url:string,body:unknown)=>void};

export function RuntimePanel({lab,unit,ar,busy,submit}:Props){
  const t=(a:string,e:string)=>ar?a:e;
  const [reason,setReason]=useState("");
  const field="rounded border px-2 py-1 bg-white";
  const profiles=lab.profiles.filter(p=>p.unit_id===unit);
  return <section className="space-y-4 rounded-xl border bg-white p-5">
    <h2 className="text-lg font-bold">{t("ملفات التشغيل والموارد","Runtime profiles and resources")}</h2>
    <div className="flex flex-wrap gap-3">
      {Object.entries(lab.providers).map(([name,state])=>
        <span key={name} className="rounded bg-slate-100 px-2 py-1">{name} · {ar?({local:"محلي",mock:"محاكاة",disabled:"معطل"} as Record<string,string>)[state]:state}</span>)}
    </div>
    <p aria-live="polite">{lab.free ? <>{t("المتاح الآن","Available now")} <b dir="ltr">RAM {lab.free.ram} MiB · VRAM {lab.free.vram} MiB · GPU {lab.free.gpu}%</b></>:
      t("القياس غير متاح","Telemetry unavailable")}</p>
    <div className="grid gap-3 md:grid-cols-2">{Object.values(lab.templates).map(x=>
      <div className="rounded-lg bg-slate-50 p-3" key={x.model}>
        <b dir="ltr">{x.model} · {x.version.slice(0,12)}</b>
        <p dir="ltr">GPU {x.gpu_layers===-1?"Auto":x.gpu_layers} · CPU {x.threads} · RAM {x.ram} / VRAM {x.vram} MiB</p>
        <p>{t("السياق والمدخلات والمخرجات","Context, input and output")} <b dir="ltr">{x.context} / {x.input_limit} / {x.output_limit}</b></p>
        <p>{t("التزامن","Concurrency")} {x.concurrency} · {x.timeout}s · {t("التفكير معطل","Thinking off")} · {x.rate} {x.currency}</p>
      </div>)}</div>
    <details><summary>{t("الإصدارات الحالية في هذه الوحدة","Current revisions in this unit")}</summary>
      {lab.bindings.filter(x=>x.unit_id===unit).map(x=><p key={x.revision} className="py-1">
        {x.name} · {x.job} · {x.model} · {x.profile?.slice(0,8)||t("سياسة المخطط","Blueprint policy")} · {x.revision.slice(0,8)}
      </p>)}
    </details>
    <details><summary className="cursor-pointer font-semibold">{t("اعتماد ملف لوظيفة في الوحدة المحددة","Approve a profile for a job in the selected unit")}</summary>
      <p className="my-3">{t("الحدود الإجمالية بالرموز لكل شركة وموظف ومهمة. لا يغيّر الاعتماد موظفًا قائمًا. تحقق من الرخصة والصلاحيات قبل الاعتماد.","Cumulative token ceilings per company, employee and task. Existing staff remain pinned. Check licensing and authority before approval.")}</p>
      <form key={unit} className="flex flex-wrap items-end gap-3" onSubmit={e=>{
        e.preventDefault();
        const data=new FormData(e.currentTarget);
        submit("/model-lab/profiles",{unit_id:unit,job_code:data.get("code"),model:data.get("model"),reason:data.get("reason"),
          rate:Number(data.get("rate")),company_cost:Number(data.get("company_cost")),
          employee_cost:Number(data.get("employee_cost")),task_cost:Number(data.get("task_cost")),
          company_limit:Number(data.get("company")),employee_limit:Number(data.get("employee")),task_limit:Number(data.get("task"))});
      }}>
        <label>{t("رمز الوظيفة","Job code")} <input name="code" required pattern="[a-z0-9_\-]{2,80}" className={field}/></label>
        <label>{t("النموذج","Model")} <select name="model" className={field}>{Object.keys(lab.templates).map(m=><option key={m}>{m}</option>)}</select></label>
        {([["company",t("الشركة","Company"),500000],["employee",t("الموظف","Employee"),100000],["task",t("المهمة","Task"),4096]] as const).map(([name,label,n])=>
          <label key={name}>{label} <input className={field+" w-28"} required name={name} type="number" min={1} max={n} defaultValue={n}/></label>)}
        <p className="w-full">{t("تقدير تكلفة التشغيل المحلي بالميكرو دولار. الصفر للاستخدام المجاني فقط. لا تفعيل لأي خدمة مدفوعة.","Local cost estimates in micro-USD. Zero for free usage. No paid service is enabled.")}</p>
        {([["rate",t("سعر الرمز","Per token")],["company_cost",t("سقف الشركة","Company ceiling")],["employee_cost",t("سقف الموظف","Employee ceiling")],["task_cost",t("سقف المهمة","Task ceiling")]] as const).map(([name,label])=>
          <label key={name}>{label} <input className={field+" w-28"} required name={name} type="number" min={0} max={1000000000} defaultValue={0}/></label>)}
        <label>{t("مبرر الاعتماد","Approval reason")} <input className={field} name="reason" required minLength={5} maxLength={500}/></label>
        <button className="rounded bg-teal-900 px-3 py-2 text-white disabled:opacity-40" disabled={!unit||busy}>{t("اعتماد ملف جديد","Approve new profile")}</button>
      </form>
    </details>
    {profiles.length>0&&<details><summary>{t("اعتمادات الوحدة والموظفون المرتبطون","Unit approvals and linked employees")}</summary>
      {profiles.map(p=><div key={p.id} className="my-2 border-t py-2">
        <b dir="ltr">{p.job_code} · {p.spec.model} · {p.id.slice(0,8)}</b> · {p.active?t("معتمد","Approved"):t("ملغى","Revoked")}
        <p dir="ltr">{p.spec.company_limit} / {p.spec.employee_limit} / {p.spec.task_limit}</p>
        <p dir="ltr">{p.spec.rate} µUSD/token · {p.spec.company_cost} / {p.spec.employee_cost} / {p.spec.task_cost} µUSD</p>
        <p>{t("الموظفون","Employees")} · {p.employees.join(", ")||"—"}</p>
        {p.active&&<button type="button" disabled={busy||reason.trim().length<5} className="text-red-800 disabled:opacity-40"
          onClick={()=>{submit("/model-lab/profiles/"+p.id+"/revoke",{reason});setReason("")}}>{t("إلغاء هذا الاعتماد","Revoke this approval")}</button>}
      </div>)}
      <label>{t("سبب الإلغاء","Revocation reason")} <input className={field} maxLength={500} value={reason} onChange={e=>setReason(e.target.value)}/></label>
    </details>}
    <details><summary>{t("آخر ١٠٠ حجز واستهلاك","Latest 100 reservations and receipts")}</summary>
      {lab.usage.filter(x=>profiles.some(p=>p.id===x.profile)).map(x=>
        <div key={x.task+x.profile+String(x.duration_ms)} className="break-all border-t py-2">
          <p>{t("الشركة والموظف والمهمة","Company, employee and task")} · {x.company} / {x.employee} / {x.task}</p>
          <p>{x.model||t("حجز دون إيصال","Reservation without receipt")} · {x.input_tokens??"—"} + {x.output_tokens??"—"} / {x.reserved} · {x.duration_ms??"—"} ms · {x.cost} µUSD · {x.estimated?t("تقديري","Estimated"):t("فعلي","Actual")}</p>
        </div>)}
    </details>
  </section>;
}
