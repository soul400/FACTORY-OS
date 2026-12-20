"use client";
import {useState,useEffect,FormEvent} from "react";
import {API_URL,apiFetch} from "@/lib/api";
import {useLang} from "@/components/AppShell";
type Row=Record<string,any>;
const names=["Executive Command Center","Digital Teams","Team Readiness","Executive Plans","Milestones and Deliverables","Workflow Designer","Coordination Center","Risks and Blockers","KPI Dashboard","Administrative Approvals"];
const arabic=["مركز القيادة التنفيذية","الفرق الرقمية","جاهزية الفريق","الخطط التنفيذية","المراحل والمخرجات","مصمم سير العمل","مركز التنسيق","المخاطر والعوائق","لوحة مؤشرات الأداء","الاعتمادات الإدارية"];
const words:Record<string,string>={Draft:"مسودة",Submit:"إرسال للمراجعة",Review:"مراجعة",Approve:"اعتماد",Reject:"رفض",Cancel:"إلغاء",Accept:"قبول المخرج",Complete:"إتمام إداري",Progress:"تحديث التقدم",Decision:"قرار",Change:"طلب تغيير",Block:"تسجيل عائق",Resolve:"حل العائق",Risk:"إضافة خطر",CloseRisk:"إغلاق الخطر",Handoff:"تسليم إداري",Escalate:"تصعيد",RequestReview:"طلب مراجعة",Approval:"اعتماد",progress:"نسبة تقدم الخطة",completed:"مراحل مكتملة",milestones:"مراحل معتمدة",readiness:"جاهزية الفريق",coverage:"تغطية الكفاءات",validity:"صلاحية التأهيل",estimate_tokens:"تقدير الرموز",actual_tokens:"الرموز الفعلية",pending:"بانتظار قرار",reviews:"مراجعات معلقة",risks:"مخاطر مفتوحة",blockers:"عوائق",reviewed:"مخرجات مقبولة",Plan:"خطة",Workflow:"سير عمل",Team:"فريق"};
const card="rounded-xl border bg-white p-5 space-y-3";
const btn="rounded-lg border px-3 py-2 text-sm bg-white hover:bg-sky-50 disabled:opacity-40";
const input="block w-full rounded-lg border p-2 text-sm";
export function Coordination({unitId}:{unitId:string}){
 const {lang}=useLang(),ar=lang==="ar",t=(a:string,b:string)=>ar?a:b,w=(s:string)=>ar?words[s]||s:s.replaceAll("_"," ");
 const [tab,setTab]=useState(0),[board,setBoard]=useState<Row|null>(null),[error,setError]=useState(""),[busy,setBusy]=useState(false),[refresh,setRefresh]=useState(0),[base,setBase]=useState<Row|null>(null),[num,setNum]=useState(1),[note,setNote]=useState("");
 const [cursor,setCursor]=useState("");
 const url=API_URL+"/api/v2/factory/coordination/"+unitId;
 const kind=({1:"Team",3:"Plan",5:"Workflow"} as Record<number,string>)[tab];
 useEffect(()=>{const ctrl=new AbortController();setBoard(null);setError("");
 apiFetch(url+"?after="+encodeURIComponent(cursor),{signal:ctrl.signal}).then(async r=>{if(!r.ok)throw Error(String(r.status));const data=await r.json();if(!ctrl.signal.aborted)setBoard(data)}).catch(e=>{if(!ctrl.signal.aborted)setError(e.message)});
 return ()=>ctrl.abort()},[url,refresh,cursor]);
 function reset(){setBase(null);setNum(1);setNote("");setError("")}
 async function save(path:string,body:Row){
 if(busy)return;setBusy(true);setError("");
 try{const r=await apiFetch(url+path,{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify({...body,request_id:crypto.randomUUID()})});if(!r.ok)throw Error(String(r.status));reset();setCursor("");setRefresh(x=>x+1)}
 catch(e){setError((e as Error).message)}finally{setBusy(false)}
 }
 function submit(e:FormEvent<HTMLFormElement>){
 e.preventDefault();const d=new FormData(e.currentTarget),get=(k:string)=>String(d.get(k)||"").trim();
 const steps=Array.from({length:num},(_,i)=>({title:get("stage"+i),role:get("role"+i),responsibility:get("duty"+i),competencies:get("codes"+i).split(/[,،]/).map(x=>x.trim()).filter(Boolean),candidate:get("candidate"+i)||null,deliverable:get("output"+i),validation:get("check"+i),gate:get("gate"+i),due:get("due"+i)||null,after:Number(get("after"+i))}));
 void save("/drafts",{kind,steps,previous:base?.id,title:get("title"),objective:get("objective"),reason:get("reason"),estimate_tokens:get("tokens")?Number(get("tokens")):null})
 }
 function field(name:string,label:string,value="",type="text",required=true,max?:number){return <label className="block text-sm">{label}<input className={input} name={name} required={required} type={type} defaultValue={value} min={type==="number"?0:undefined} max={max} dir="auto"/></label>}
 const rows:Row[]=(board?.records||[]).filter((r:Row)=>kind?r.kind===kind:tab===4?r.kind==="Plan":tab===9?["Submit","Review"].includes(r.state)&&r.latest:tab===2?r.kind==="Team"&&r.latest:tab===7?r.body.steps.some((s:Row)=>s.blocked||s.risk)&&r.latest:tab===6?r.latest&&r.state==="Approve":tab!==8);
 return <section className="space-y-4" dir={ar?"rtl":"ltr"}>
 <header className="bg-slate-900 text-white rounded-xl p-5"><h2 className="font-bold text-xl">{ar?arabic[tab]:names[tab]}</h2><p>{t("تنسيق إداري فقط. التشغيل والتوظيف غير متاحين.","Administrative only. Execution and employment are unavailable.")}</p></header>
 <nav className="flex flex-wrap gap-2">{names.map((n,i)=>i===8&&!board?.metrics?null:<button key={n} disabled={busy} className={btn+(tab===i?" ring-2 ring-sky-700":"")} onClick={()=>{reset();setTab(i)}}>{ar?arabic[i]:n}</button>)}</nav>
 {error&&<p role="alert">{t("تعذر إتمام الطلب. تحقق من الوحدة والحقول والصلاحيات.","Check the selected unit, fields and permissions.")} {error}</p>}
 {!board&&!error&&<p role="status">{t("تحميل…","Loading…")}</p>}
 {board&&<>
 {cursor&&<button className={btn} onClick={()=>setCursor("")}>{t("الأولى","First page")}</button>}
 {board.after&&<button className={btn} onClick={()=>setCursor(board.after)}>{t("التالية","Next page")}</button>}
 <p className="text-sm">{t("وقت القياس","Measured at")} {new Date(board.as_of).toLocaleString(ar?"ar":"en")} <button className={btn} onClick={()=>setRefresh(x=>x+1)}>{t("إعادة التحميل","Reload")}</button></p>
 {tab===0&&<aside className={card}><h3>{t("تنبيهات الوحدة","Unit notifications")}</h3>{!board.notifications.length&&<p>{t("لا تنبيهات","No notifications")}</p>}{board.notifications.map((n:Row,i:number)=><p key={i}>{n.title} · {w(n.action)} {n.step}</p>)}</aside>}
 {board.metrics&&[0,2,8].includes(tab)&&<div className="grid grid-cols-2 lg:grid-cols-4 gap-3">{Object.entries(board.metrics).map(([key,val])=><div className={card} key={key}><p>{w(key)}</p><strong>{val==null?t("غير متاح","Not available"):["progress","coverage","readiness","validity"].includes(key)?(Number(val)*100).toFixed(1)+"%":String(val)}</strong></div>)}</div>}
 {kind&&board.kinds.includes(kind)&&<form className={card} key={kind+(base?.id||"")} onSubmit={submit}>
 <h3>{base?t("إصدار جديد","New revision"):t("مسودة جديدة","New draft")}</h3>
 {field("title",t("العنوان","Title"),base?.body.title)}
 {field("objective",t("الهدف","Objective"),base?.body.objective)}
 {field("reason",t("مبرر الإصدار","Revision reason"))}
 {field("tokens",t("تقدير الرموز الاختياري","Estimated tokens (optional)"),base?.body.estimate_tokens??"","number",false)}
 {Array.from({length:num},(_,i)=>{const s=base?.body.steps[i];return <fieldset key={i} className="grid md:grid-cols-2 gap-3 border rounded-lg p-3"><legend>{i+1}</legend>
 {field("stage"+i,t("المرحلة أو المقعد","Stage or seat"),s?.title)}
 {field("role"+i,t("الدور","Role"),s?.role)}
 {field("duty"+i,t("المسؤولية","Responsibility"),s?.responsibility)}
 {field("codes"+i,t("رموز الكفاءات بفاصلة","Competency codes, comma separated"),s?.competencies.join(", "))}
 {kind==="Team"&&board.personal&&field("candidate"+i,t("معرف إصدار المرشح الاختياري","Candidate revision ID (optional)"),s?.candidate||"","text",false)}
 {field("output"+i,t("المخرج المتوقع","Deliverable"),s?.deliverable)}
 {field("check"+i,t("قاعدة التحقق","Validation rule"),s?.validation)}
 {field("due"+i,t("الموعد الاختياري","Due date (optional)"),s?.due||"","date",false)}
 {field("after"+i,t("رقم المتطلب السابق أو صفر","Predecessor number or zero"),s?.after??"0","number",true,i)}
 <label>{t("البوابة","Gate")}<select className={input} name={"gate"+i} defaultValue={s?.gate}><option value="Review">{w("Review")}</option><option value="Approval">{w("Approval")}</option></select></label>
 </fieldset>})}
 <button type="button" className={btn} disabled={num>=50} onClick={()=>setNum(num+1)}>{t("إضافة خطوة","Add step")}</button>
 <button type="button" className={btn} disabled={num<=1} onClick={()=>setNum(num-1)}>{t("إزالة الأخيرة","Remove last")}</button>
 <button className={btn} disabled={busy}>{t("حفظ المسودة","Save draft")}</button></form>}
 {rows.some(r=>r.body.steps.some((s:Row)=>s.actions.length))&&<label>{t("سبب القرار أو تحديث التنسيق","Decision reason or coordination update")}<input className={input} value={note} onChange={e=>setNote(e.target.value)}/></label>}
 {!rows.length&&tab!==8&&<p>{t("لا سجلات ضمن النطاق","No records in scope")}</p>}
 {rows.map(r=><article className={card} key={r.id}>
 <h3 className="font-semibold">{r.body.title} · {w(r.kind)} #{r.version} · {w(r.state)} {!r.latest&&(r.live?t("معتمد ساري","Effective approval"):t("تاريخي","Historical"))}</h3>
 <p>{r.body.objective} · {r.body.reason} · {w("estimate_tokens")} {r.body.estimate_tokens??"—"}</p>
 {kind&&r.can_revise&&<button className={btn} onClick={()=>{setBase(r);setNum(r.body.steps.length);window.scrollTo(0,0)}}>{t("إصدار جديد","New revision")}</button>}
 {r.body.steps.map((s:Row,i:number)=><div key={i} className="border-t pt-2 space-y-2">
 <p>{i+1}. {s.title} · {s.role} · {s.responsibility} · {s.due} · {t("يتبع","After")} {s.after}</p>
 <p>{s.deliverable} · {s.validation} · {w(s.gate)} · {s.competencies.join(", ")}</p>
 {s.candidate&&<p>{s.candidate} · {s.qualified?t("تأهيل صالح","Valid qualification"):t("لا تأهيل صالح","No valid qualification")} · {s.covered.join(", ")}</p>}
 {s.explanations&&Object.entries(s.explanations as Record<string,Row>).map(([code,x])=><p key={code}>{code} · {ar?({ExactMatch:"مطابقة تامة",ApprovedEquivalence:"معادلة معتمدة",UnknownMapping:"ربط غير معروف",MissingEvidence:"دليل غير متاح",SuspendedOrStale:"تعليق أو تغير المتطلبات",InsufficientLevel:"مستوى غير كاف",IncompatibleFramework:"إطار مختلف",ExpiredQualification:"تأهيل منتهٍ",RevokedQualification:"تأهيل مسحوب"} as Record<string,string>)[x.result]:x.result}</p>)}
 <p>{s.done&&w("Complete")} {s.blocked&&w("Block")} {s.risk&&w("Risk")} {s.accepted&&w("Accept")}</p>
 {s.actions.map((a:string)=>i>0&&["Submit","Review","Reject","Approve","Cancel"].includes(a)?null:<button key={a} className={btn} disabled={busy||!note.trim()} onClick={()=>save("/"+r.id+"/events",{action:a,seq:r.records.length+1,step:i+1,note})}>{w(a)}</button>)}
 </div>)}
 {r.records.map((e:Row)=><p className="text-sm" key={e.seq}>{e.step} · {w(e.action)} · {e.note} · {e.actor} · {new Date(e.at).toLocaleString(ar?"ar":"en")}</p>)}
 </article>)}
 </>}</section>
}
