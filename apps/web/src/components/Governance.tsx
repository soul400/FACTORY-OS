"use client";
import {FormEvent,useEffect,useState} from "react";
import {API_URL,apiFetch} from "@/lib/api";
import {useLang} from "@/components/AppShell";
type Obj=Record<string,any>;
const tabs=[
 ["Competency Registry","سجل الكفاءات","Competency"],
 ["Competency Frameworks","أطر الكفاءات","Framework"],
 ["Proficiency Levels","مستويات الإتقان","Framework"],
 ["Competency Equivalence","معادلة الكفاءات","Equivalence"],
 ["Mapping Review Queue","مراجعة الربط","Mapping"],
 ["Readiness Explanations","تفسير الجاهزية",""],
 ["Knowledge Classification","تصنيف المعرفة","Classification"],
 ["Governance Audit","تدقيق الحوكمة",""],
 ["Resource and Capacity Diagnostics","تشخيص الموارد والسعة",""]
];
const states:Record<string,string>={Draft:"مسودة",PendingReview:"بانتظار المراجعة",Approved:"معتمد",Rejected:"مرفوض",Revoked:"مسحوب",Archived:"مؤرشف",Deprecated:"متقادم",Expired:"منتهي",Unmapped:"غير مربوط",Ambiguous:"ملتبس",Mapped:"مربوط",UnknownMapping:"ربط غير معروف",MissingEvidence:"لا دليل",InsufficientLevel:"مستوى غير كاف",ApprovedEquivalence:"معادلة معتمدة",IncompatibleFramework:"إطار غير متوافق",ExactMatch:"مطابقة تامة",ExpiredQualification:"تأهيل منتهٍ",RevokedQualification:"تأهيل مسحوب",SuspendedOrStale:"تعليق أو تغيّر الشروط"};
const actions:Record<string,string[]>={PendingReview:["Submit","إرسال للمراجعة"],Approved:["Approve","اعتماد"],Rejected:["Reject","رفض"],Revoked:["Revoke","سحب"],Deprecated:["Deprecate","إعلان التقادم"],Archived:["Archive","أرشفة"]};
const classes=["GLOBAL_PROFESSIONAL","FACTORY_INTERNAL","DEPARTMENT","COMPANY","TEAM","ASSIGNMENT_PRIVATE","RESTRICTED"];
const levels=["L1 Foundation","L2 Practitioner","L3 Specialist","L4 Expert","L5 Principal"];
const box="bg-white rounded-xl border p-5 space-y-3";
const button="border rounded-lg px-3 py-2 text-sm hover:bg-sky-50 disabled:opacity-40";
const field="block rounded-lg border w-full bg-white p-2 mt-1";
export function Governance({unitId}:{unitId:string}){
 const {lang}=useLang(), ar=lang==="ar", t=(en:string,arabic:string)=>ar?arabic:en;
 const word=(s:string)=>ar?states[s]||s:s;
 const [tab,setTab]=useState(0),[data,setData]=useState<Obj|null>(null),[base,setBase]=useState<Obj|null>(null),[revision,setRevision]=useState(0);
 const [error,setError]=useState(""),[reason,setReason]=useState(""),[busy,setBusy]=useState(false),[cursor,setCursor]=useState(""),[answer,setAnswer]=useState<Obj|null>(null);
 const url=API_URL+"/api/v2/factory/governance/"+unitId;
 const kind=tabs[tab][2], named=kind==="Framework"||kind==="Competency";
 const can=(cap:string)=>data?.capabilities.includes(cap);
 useEffect(()=>{
  const ctl=new AbortController();
  setData(null);setAnswer(null);setError("");
  apiFetch(url+"?after="+encodeURIComponent(cursor),{signal:ctl.signal}).then(async r=>{
    if(!r.ok)throw Error(String(r.status));
    const v=await r.json();if(!ctl.signal.aborted)setData(v);
  }).catch(e=>{if(!ctl.signal.aborted)setError(e.message)});
  return ()=>ctl.abort()
 },[url,cursor,revision]);
 function reset(){setBase(null);setReason("");setAnswer(null);setCursor("");setError("")}
 async function send(path:string,payload?:Obj){
  if(busy)return;
  setBusy(true);setError("");setAnswer(null);
  try{
   const r=await apiFetch(url+path,payload?{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...payload,request_id:crypto.randomUUID()})}:{});
   if(!r.ok)throw Error(String(r.status));
   if(payload){reset();setRevision(x=>x+1)}else setAnswer(await r.json());
  }catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 function draft(e:FormEvent<HTMLFormElement>){
  e.preventDefault();
  const v:Obj=Object.fromEntries(new FormData(e.currentTarget));
  if(v.scale)v.scale=v.scale.split(",").map((s:string)=>s.trim());
  if("step" in v)v.step=Number(v.step);
  if(kind==="Competency")v.mandatory=v.mandatory==="on";
  if(kind==="Classification")v.portable_request=v.portable_request==="on";
  for(const key of ["effective","expires"])v[key]=v[key]?new Date(v[key]).toISOString():null;
  void send("/revisions",{...v,kind,previous:base?.id});
 }
 function input(name:string,en:string,arabic:string,fallback="",type="text",required=true){
  let value=base?.body[name]??fallback;
  if(type==="datetime-local"&&value){const d=new Date(value);value=new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16)}
  return <label className="text-sm">{t(en,arabic)}<input className={field} name={name} type={type} defaultValue={value} required={required} dir="auto"/></label>
 }
 function select(name:string,en:string,arabic:string,options:string[]){
  return <label>{t(en,arabic)}<select name={name} className={field} defaultValue={base?.body[name]||options[0]}>{options.map(x=><option key={x}>{x}</option>)}</select></label>
 }
 const rows:Obj[]=(data?.items||[]).filter((x:Obj)=>tab===7||x.body.kind===kind);
 const form=kind&&tab!==2&&can("registry.author")&&(tab!==6||can("knowledge.read"));
 const origins=[...(can("academy.read")?["Academy"]:[]),...(can("coord.read")?["Team"]:[]),...(can("foundry.read")?["Job","Blueprint"]:[])];
 return <section className="space-y-4" dir={ar?"rtl":"ltr"}>
 <header className="rounded-xl bg-slate-900 p-5 text-white">
  <h2 className="text-xl font-semibold">{tabs[tab][ar?1:0]}</h2>
  <p>{t("Administrative evidence only. No employment, execution or export.","أدلة إدارية فقط. لا توظيف أو تنفيذ أو تصدير.")}</p>
 </header>
 <nav className="flex flex-wrap gap-2">{tabs.map((x,i)=>
  (i===7&&!can("audit.read")||i===8&&!can("resources.read")||i===6&&!can("knowledge.read")||i===4&&!origins.length)?null:
  <button key={i} disabled={busy} className={button+(tab===i?" ring-2 ring-sky-700":"")} onClick={()=>{reset();setTab(i)}}>{x[ar?1:0]}</button>)}</nav>
 {error&&<p role="alert">{error==="403"?t("Permission denied","الصلاحية مرفوضة"):t("Request failed. Check fields, scope and revision.","تعذر الطلب. تحقق من الحقول والنطاق والإصدار.")} {error}</p>}
 {!data&&!error&&<p role="status">{t("Loading…","جارٍ التحميل…")}</p>}
 {data&&<>
 <div className="flex gap-2">
 <button className={button} onClick={()=>{reset();setRevision(n=>n+1)}}>{t("Refresh registry","تحديث السجل")}</button>
 {cursor&&<button className={button} onClick={()=>setCursor("")}>{t("First page","الصفحة الأولى")}</button>}
 {data.after&&<button className={button} onClick={()=>setCursor(data.after)}>{t("Next page","الصفحة التالية")}</button>}
 </div>
 {form&&<form className={box} key={tab+(base?.id||"new")+revision} onSubmit={draft}>
 <h3>{base?t("New revision","إصدار جديد"):t("New draft","مسودة جديدة")}</h3>
 <div className="grid gap-3 md:grid-cols-2">
 {named&&<>
 {input("namespace","Namespace","نطاق التسمية")}
 {input("code","Canonical code","الرمز المعياري")}
 {input("name_ar","Arabic name","الاسم العربي")}
 {input("name_en","English name","الاسم الإنجليزي")}
 {input("domain","Domain","المجال")}
 {input("description","Description","الوصف")}
 </>}
 {tab===1&&input("scale","Ordered levels, comma separated","المستويات مرتبة بفواصل إنجليزية",levels.join(", "))}
 {tab===0&&<>
 {input("framework_id","Framework revision ID","معرف إصدار الإطار")}
 {input("criteria","Evaluation criteria","معايير التقييم")}
 {input("evidence_type","Evidence type","نوع الدليل")}
 {input("critical_failure","Critical failure rules","قواعد الإخفاق الحرج")}
 <label><input name="mandatory" type="checkbox" defaultChecked={base?.body.mandatory??true}/> {t("Mandatory","إلزامي")}</label></>}
 {tab===3&&<>
 {input("source_id","Source competency revision ID","معرف إصدار كفاءة المصدر")}
 {input("minimum","Minimum proficiency","المستوى الأدنى",levels[0])}
 {input("evidence","Supporting evidence reference","مرجع الدليل الداعم")}
 </>}
 {tab===4&&<>
 {select("origin","Origin","المصدر",origins)}
 {input("origin_id","Origin revision ID","معرف إصدار المصدر")}
 {input("step","Team step, otherwise zero","خطوة الفريق أو صفر","0","number")}
 {input("legacy","Legacy code","الرمز القديم")}
 </>}
 {[3,4].includes(tab)&&<>
 {input("target_id","Target competency revision ID","معرف إصدار الكفاءة المستهدفة")}
 {input("justification","Justification","المبرر")}
 </>}
 {[0,3,4].includes(tab)&&input("level","Target proficiency","المستوى المطلوب",levels[0])}
 {tab===6&&<>
 {input("reference_id","Source reference ID","معرف مرجع المعرفة")}
 {select("classification","Classification","التصنيف",classes)}
 {input("license","Permitted use","شروط الاستخدام")}
 <label><input type="checkbox" name="portable_request" defaultChecked={base?.body.portable_request}/> {t("Request portability review only","طلب مراجعة قابلية النقل فقط")}</label>
 </>}
 {input("effective","Effective from","ساري من","","datetime-local",false)}
 {input("expires","Expires","انتهاء الصلاحية","","datetime-local",tab===3)}
 </div>
 <button className={button} disabled={busy}>{t("Save draft","حفظ المسودة")}</button>
 </form>}
 {tab===4&&<form className={box} onSubmit={e=>{e.preventDefault();void send("/mapping?"+new URLSearchParams(new FormData(e.currentTarget) as any))}}>
 {select("origin","Source type","نوع المصدر",origins)}
 {input("identity","Revision to inspect","الإصدار المراد فحصه")}
 {input("step","Step number","رقم الخطوة","0","number")}
 <button className={button}>{t("Check mappings","فحص الربط")}</button>
 {Array.isArray(answer)&&answer.map((x:Obj,i:number)=><p key={i}>{x.code} · {word(x.status)}</p>)}
 </form>}
 {tab===5&&<form className={box} onSubmit={e=>{e.preventDefault();void send("/compare?"+new URLSearchParams(new FormData(e.currentTarget) as any))}}>
 <p>{t("Compare definitions only. See Digital Teams for live evidence.","مقارنة التعريفات فقط. الأدلة الحية في الفرق الرقمية.")}</p>
 {input("source","Source revision","إصدار المصدر")}{input("value","Source level","مستوى المصدر",levels[0])}
 {input("target","Target revision","إصدار الهدف")}{input("needed","Required level","مستوى الهدف",levels[0])}
 <button className={button}>{t("Compare","مقارنة")}</button>{answer?.result&&<p>{word(answer.result)}</p>}
 </form>}
 {tab===8&&<article className={box}><p>{t("Scoped accounting periods","فترات المحاسبة ضمن النطاق")} · {data.diagnostics?.periods??"—"}</p>
 <p>{t("Reserved tokens","رموز محجوزة")} · {data.diagnostics?.reserved??t("Not available","غير متاح")}</p>
 <p>{t("Live GPU capacity unavailable. No automatic model switching.","سعة GPU الحية غير متاحة. لا تبديل تلقائي للنماذج.")}</p></article>}
 {rows.some(x=>x.actions.length)&&tab!==7&&tab!==2&&<label>{t("Decision reason","سبب القرار")}<input className={field} value={reason} onChange={e=>setReason(e.target.value)}/></label>}
 {!rows.length&&![5,8].includes(tab)&&<p>{t("No records on this page","لا سجلات في هذه الصفحة")}</p>}
 {rows.map(x=><article key={x.id} className={box}>
 <h3 className="font-semibold">{(ar?x.body.name_ar:x.body.name_en)||x.body.legacy||x.body.classification||x.body.kind} · v{x.version} · {word(x.state)}</h3>
 <p dir="ltr">{x.id}</p>
 {x.expired&&<p>{word("Expired")}</p>}
 {!x.active&&<p>{t("Not effective","غير ساري")}</p>}
 {x.body.scale&&<p>{x.body.scale.join(" · ")}</p>}
 <details><summary>{t("Revision, digest and decisions","الإصدار والبصمة والقرارات")}</summary>
 <pre dir="ltr" className="whitespace-pre-wrap break-words">{JSON.stringify({body:x.body,digest:x.digest,owner:x.owner,history:x.history},null,2)}</pre></details>
 {tab!==7&&tab!==2&&<>
 {x.can_edit&&form&&<button className={button} onClick={()=>{setBase(x);window.scrollTo(0,0)}}>{t("Edit as new revision","تعديل بإصدار جديد")}</button>}
 {x.actions.map((s:string)=><button className={button} key={s} disabled={busy||!reason.trim()} onClick={()=>send("/revisions/"+x.id+"/decisions",{state:s,digest:x.digest,reason})}>{actions[s][ar?1:0]}</button>)}
 </>}
 </article>)}
 </>}
 </section>
}
