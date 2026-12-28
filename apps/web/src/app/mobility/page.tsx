"use client";

import { useEffect, useState } from "react";

type MobilityRequestItem = {
  id: string;
  mobility_type: string;
  employee_id: string;
  revision_id: string;
  source_company_id: string;
  destination_company_id: string;
  destination_role: string;
  status: string;
  start_at: string;
  end_at: string | null;
};

type MobilityEventItem = {
  id: string;
  event_type: string;
  from_status: string | null;
  to_status: string | null;
  actor_id: string;
  created_at: string;
};

type MobilityExtensionItem = {
  id: string;
  mobility_request_id: string;
  requested_by: string;
  new_end_at: string;
  status: string;
  source_decision: string | null;
  destination_decision: string | null;
};

type MobilityOptions = {
  companies: { id: string; name: string }[];
  employees: { id: string; name: string; revision_id: string; assignment_id: string; role: string }[];
  units: { id: string; company_id: string; name: string }[];
  cost_centers: { id: string; company_id: string; name: string; code: string }[];
  bindings: {id:string; company_id:string; department_id:string; title:string; job_ar:string; job_en:string}[];
};

export default function MobilityPage() {
  const [lang, setLang] = useState<"ar" | "en">("ar");
  const isAr = lang === "ar";

  const [companyId, setCompanyId] = useState("");
  const [options, setOptions] = useState<MobilityOptions>({ companies: [], employees: [], units: [], cost_centers: [], bindings: [] });
  const [requests, setRequests] = useState<MobilityRequestItem[]>([]);
  const [selectedHistory, setSelectedHistory] = useState<MobilityEventItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [extEndAt, setExtEndAt] = useState("");
  const [extensionsByReq, setExtensionsByReq] = useState<Record<string, MobilityExtensionItem[]>>({});
  const [error, setError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const [form, setForm] = useState({
    mobility_type: "PermanentTransfer",
    employee_id: "",
    revision_id: "",
    source_assignment_id: "",
    destination_company_id: "",
    destination_unit_id: "",
    destination_role: "",
    binding_id: "",
    destination_cost_center_id: "",
    start_at: new Date(Date.now() - new Date().getTimezoneOffset()*60000).toISOString().slice(0, 16),
    end_at: "",
    reserved_amount: "0.00",
  });

  useEffect(() => { setStatusMsg(null); setError(null); }, [form]);

  async function loadRequests(cid: string) {
    if (!cid) return;
    setLoading(true);
    setError(null);
    try {
      const [res, optRes] = await Promise.all([
        fetch(`/api/v1/mobility/requests?company_id=${encodeURIComponent(cid)}`, { credentials: "include" }),
        fetch(`/api/v1/mobility/options?company_id=${encodeURIComponent(cid)}`, { credentials: "include" }),
      ]);
      if (!res.ok) throw new Error(await res.text());
      setRequests(await res.json());
      if (optRes.ok) setOptions(await optRes.json());
    } catch (e: unknown) {
      setError(e instanceof Error ? e.message : "Failed to load mobility requests");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    fetch("/api/v1/mobility/options", { credentials: "include" })
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data) setOptions(data); else setError("Unable to load companies");
      })
      .catch(err => setError(String(err)));
  }, []);

  useEffect(() => {
    if (companyId) loadRequests(companyId);
  }, [companyId]);

  async function handleCreate(e: React.FormEvent) {
    e.preventDefault();
    await submit(false);
  }

  async function submit(preview:boolean) {
    setError(null);
    setStatusMsg(null);
    try {
      const res = await fetch(preview ? "/api/v1/mobility/qualification" : "/api/v1/mobility/requests", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({
          ...form,
          source_company_id: companyId,
          start_at: new Date(form.start_at).toISOString(),
          end_at: form.end_at ? new Date(form.end_at).toISOString() : null,
        }),
      });
      if (!res.ok) throw new Error(await res.text());
      if (preview) {
        const result = await res.json();
        if (result.eligible) setStatusMsg(isAr ? "مؤهل للمنصب" : "Qualified for this position");
        else setError((isAr ? "متطلبات غير مستوفاة — " : "Missing requirements — ") + result.gaps.join(", "));
        return;
      }
      setStatusMsg(isAr ? "تم إنشاء طلب التنقل بنجاح" : "Mobility request created");
      await loadRequests(companyId);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Request creation failed");
    }
  }

  async function handleAction(id: string, path: string, body?: object) {
    setError(null);
    setStatusMsg(null);
    try {
      const res = await fetch(`/api/v1/mobility/requests/${id}/${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: body ? JSON.stringify(body) : undefined,
      });
      if (!res.ok) throw new Error(await res.text());
      setStatusMsg(isAr ? "تم تنفيذ الإجراء بنجاح" : "Action completed");
      await loadRequests(companyId);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Action failed");
    }
  }

  async function loadExtensions(reqId: string) {
    if (!companyId) return;
    try {
      const res = await fetch(
        `/api/v1/mobility/requests/${reqId}/extensions?company_id=${encodeURIComponent(companyId)}`,
        { credentials: "include" }
      );
      if (res.ok) {
        const rows = await res.json();
        setExtensionsByReq((prev) => ({ ...prev, [reqId]: rows }));
      }
      else throw new Error(await res.text());
    } catch (err) {
      setError(String(err));
    }
  }

  async function handleExtensionDecision(extId: string, reqId: string, side: "source" | "destination", cid: string, decision: string) {
    setError(null);
    setStatusMsg(null);
    try {
      const res = await fetch(`/api/v1/mobility/extensions/${extId}/${side}-decision`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        credentials: "include",
        body: JSON.stringify({ company_id: cid, decision }),
      });
      if (!res.ok) throw new Error(await res.text());
      setStatusMsg(isAr ? "تم تنفيذ قرار التمديد بنجاح" : "Extension decision recorded");
      await loadExtensions(reqId);
      await loadRequests(companyId);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Extension decision failed");
    }
  }

  async function loadHistory(id: string) {
    if (!companyId) return;
    try {
      const res = await fetch(
        `/api/v1/mobility/requests/${id}/history?company_id=${encodeURIComponent(companyId)}`,
        { credentials: "include" }
      );
      if (!res.ok) throw new Error(await res.text());
      setSelectedHistory(await res.json());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load history");
    }
  }

  return (
    <main dir={isAr ? "rtl" : "ltr"} className="min-h-screen p-6 space-y-6">
      <header className="flex items-center justify-between border-b pb-4">
        <div>
          <h1 className="text-2xl font-bold">
            {isAr ? "إدارة نقل وإعارة الموظفين" : "Employee Transfer & Secondment"}
          </h1>
          <p className="text-sm text-gray-500">
            {isAr
              ? "حوكمة التنقل المهني بين الشركات المستقلة مع عزل البيانات والميزانية"
              : "Governed cross-company professional mobility with strict data and budget isolation"}
          </p>
        </div>
        <button
          type="button"
          onClick={() => setLang(isAr ? "en" : "ar")}
          className="px-3 py-1.5 rounded border text-sm"
        >
          {isAr ? "English" : "العربية"}
        </button>
      </header>

      <section className="flex flex-wrap gap-3 items-end">
        <div>
          <label className="block text-xs font-medium mb-1">
            {isAr ? "الشركة النشطة" : "Active Company"}
          </label>
          <select
            value={companyId}
            onChange={(e) => {
              setCompanyId(e.target.value);
              setSelectedHistory([]); setRequests([]); setExtensionsByReq({}); setStatusMsg(null);
              setForm({...form, employee_id:"", revision_id:"", source_assignment_id:"",
                destination_company_id:"", destination_unit_id:"", binding_id:"", destination_role:"", destination_cost_center_id:""});
            }}
            className="border rounded px-3 py-1.5 text-sm min-w-[200px]"
          >
            <option value="">{isAr ? "اختر الشركة" : "Select Company"}</option>
            {options.companies.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={() => loadRequests(companyId)}
          className="px-3 py-1.5 rounded bg-black text-white text-sm"
        >
          {isAr ? "تحديث" : "Refresh"}
        </button>
      </section>

      {error && <div className="p-3 rounded border border-red-400 text-red-700 text-sm">{error}</div>}
      {statusMsg && <div className="p-3 rounded border border-green-400 text-green-700 text-sm">{statusMsg}</div>}

      <form onSubmit={handleCreate} className="grid grid-cols-1 md:grid-cols-3 gap-3 p-4 border rounded">
        <select
          value={form.mobility_type}
          onChange={(e) => setForm({ ...form, mobility_type: e.target.value })}
          className="border rounded px-2 py-1.5 text-sm"
        >
          <option value="PermanentTransfer">{isAr ? "نقل موظف (دائم)" : "Permanent Transfer"}</option>
          <option value="TemporarySecondment">{isAr ? "إعارة موظف (مؤقتة)" : "Temporary Secondment"}</option>
        </select>
        <select
          value={form.employee_id}
          onChange={(e) => {
            const emp = options.employees.find((x) => x.id === e.target.value);
            setForm({
              ...form,
              employee_id: e.target.value,
              revision_id: emp?.revision_id ?? "",
              source_assignment_id: emp?.assignment_id ?? "",
            });
          }}
          className="border rounded px-2 py-1.5 text-sm"
          required
        >
          <option value="">{isAr ? "اختر الموظف" : "Select Employee"}</option>
          {options.employees.map((emp) => (
            <option key={emp.id} value={emp.id}>{emp.name} ({emp.role})</option>
          ))}
        </select>
        <select
          value={form.destination_company_id}
          onChange={(e) => setForm({ ...form, destination_company_id: e.target.value, destination_unit_id:"", binding_id:"", destination_role:"", destination_cost_center_id:"" })}
          className="border rounded px-2 py-1.5 text-sm"
          required
        >
          <option value="">{isAr ? "اختر الشركة الوجهة" : "Select Destination Company"}</option>
          {options.companies.filter((c) => c.id !== companyId).map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
        <select
          value={form.destination_unit_id}
          onChange={(e) => setForm({ ...form, destination_unit_id: e.target.value, binding_id:"", destination_role:"" })}
          className="border rounded px-2 py-1.5 text-sm"
          required
        >
          <option value="">{isAr ? "اختر الوحدة الوجهة" : "Select Destination Unit"}</option>
          {options.units.filter((u) => !form.destination_company_id || u.company_id === form.destination_company_id).map((u) => (
            <option key={u.id} value={u.id}>{u.name}</option>
          ))}
        </select>
        <select
          value={form.binding_id}
          onChange={(e) => {
            const binding = options.bindings.find(b => b.id === e.target.value);
            setForm({...form, binding_id:e.target.value, destination_role:binding?.title ?? ""});
          }}
          className="border rounded px-2 py-1.5 text-sm"
          required
        >
          <option value="">{isAr ? "المنصب والوظيفة المعتمدة" : "Position and approved job"}</option>
          {options.bindings.filter(b => b.company_id === form.destination_company_id &&
            b.department_id === form.destination_unit_id).map(b => (
            <option key={b.id} value={b.id}>{b.title} — {isAr ? b.job_ar : b.job_en}</option>
          ))}
        </select>
        <button type="button" className="border rounded p-2" disabled={!form.binding_id || !form.employee_id}
          onClick={() => submit(true)}>{isAr ? "تحقق من التأهيل" : "Check qualification"}</button>
        <select
          value={form.destination_cost_center_id}
          onChange={(e) => setForm({ ...form, destination_cost_center_id: e.target.value })}
          className="border rounded px-2 py-1.5 text-sm"
          required
        >
          <option value="">{isAr ? "اختر مركز التكلفة" : "Select Cost Center"}</option>
          {options.cost_centers.filter((cc) => !form.destination_company_id || cc.company_id === form.destination_company_id).map((cc) => (
            <option key={cc.id} value={cc.id}>{cc.name} ({cc.code})</option>
          ))}
        </select>
        <input
          type="datetime-local"
          aria-label={isAr ? "تاريخ البدء" : "Start Date"}
          value={form.start_at}
          onChange={(e) => setForm({ ...form, start_at: e.target.value })}
          className="border rounded px-2 py-1.5 text-sm"
          required
        />
        <input
          type="datetime-local"
          aria-label={isAr ? "تاريخ الانتهاء" : "End Date"}
          value={form.end_at}
          onChange={(e) => setForm({ ...form, end_at: e.target.value })}
          className="border rounded px-2 py-1.5 text-sm"
          required={form.mobility_type === "TemporarySecondment"}
        />
        <input
          placeholder={isAr ? "المبلغ المحجوز" : "Reserved Amount"}
          value={form.reserved_amount}
          onChange={(e) => setForm({ ...form, reserved_amount: e.target.value })}
          className="border rounded px-2 py-1.5 text-sm"
        />
        <button type="submit" className="px-4 py-1.5 rounded bg-blue-600 text-white text-sm">
          {form.mobility_type === "PermanentTransfer"
            ? isAr ? "نقل موظف" : "Transfer Employee"
            : isAr ? "إعارة موظف" : "Second Employee"}
        </button>
      </form>

      <section className="space-y-3">
        <h2 className="text-lg font-semibold">{isAr ? "طلبات النقل والإعارة" : "Mobility Requests"}</h2>
        {loading && <p className="text-sm text-gray-500">{isAr ? "جاري التحميل..." : "Loading..."}</p>}
        {!loading && requests.length === 0 && (
          <p className="text-sm text-gray-500">{isAr ? "لا توجد طلبات" : "No mobility requests"}</p>
        )}
        {requests.map((r) => (
          <div key={r.id} className="p-4 border rounded flex flex-wrap items-center justify-between gap-3">
            <div className="text-sm space-y-1">
              <div className="font-medium">{r.mobility_type} — {r.destination_role} ({r.status})</div>
              <div className="text-xs text-gray-500">
                {r.employee_id} | {r.source_company_id} → {r.destination_company_id}
              </div>
            </div>
            <div className="flex flex-wrap gap-2">
              {r.status === "PendingSourceApproval" && companyId === r.source_company_id && (
                <>
                  <button
                    type="button"
                    onClick={() => handleAction(r.id, "source-decision", { company_id: r.source_company_id, decision: "Approved" })}
                    className="px-2.5 py-1 rounded bg-green-600 text-white text-xs"
                  >
                    {isAr ? "الموافقة على النقل" : "Approve Source"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleAction(r.id, "source-decision", { company_id: r.source_company_id, decision: "Rejected" })}
                    className="px-2.5 py-1 rounded bg-red-600 text-white text-xs"
                  >
                    {isAr ? "رفض الطلب" : "Reject"}
                  </button>
                </>
              )}
              {r.status === "PendingDestinationApproval" && companyId === r.destination_company_id && (
                <>
                  <button
                    type="button"
                    onClick={() => handleAction(r.id, "destination-decision", { company_id: r.destination_company_id, decision: "Approved" })}
                    className="px-2.5 py-1 rounded bg-green-600 text-white text-xs"
                  >
                    {isAr ? "موافقة الوجهة" : "Approve Destination"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleAction(r.id, "destination-decision", { company_id: r.destination_company_id, decision: "Rejected" })}
                    className="px-2.5 py-1 rounded bg-red-600 text-white text-xs"
                  >
                    {isAr ? "رفض الوجهة" : "Reject Destination"}
                  </button>
                </>
              )}
              {r.status === "Approved" && companyId === r.destination_company_id && (
                <button
                  type="button"
                  onClick={() => handleAction(r.id, `execute?company_id=${encodeURIComponent(r.destination_company_id)}`)}
                  className="px-2.5 py-1 rounded bg-indigo-600 text-white text-xs"
                >
                  {isAr ? "تنفيذ" : "Execute"}
                </button>
              )}
              {r.status === "InProgress" && (
                <>
                  <input
                    type="datetime-local"
                    aria-label={isAr ? "تاريخ التمديد المقترح" : "Proposed Extension End"}
                    value={extEndAt}
                    onChange={(e) => setExtEndAt(e.target.value)}
                    className="border rounded px-2 py-1 text-xs"
                  />
                  <button
                    type="button"
                    onClick={() => {
                      if (!extEndAt) {
                        setError(isAr ? "يرجى تحديد تاريخ التمديد المقترح" : "Please select proposed extension end date");
                        return;
                      }
                      handleAction(r.id, "extensions", {
                        company_id: companyId,
                        new_end_at: new Date(extEndAt).toISOString(),
                      });
                    }}
                    className="px-2.5 py-1 rounded bg-purple-600 text-white text-xs"
                  >
                    {isAr ? "تمديد الإعارة" : "Request Extension"}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleAction(r.id, `return?company_id=${encodeURIComponent(companyId)}`, { reason: "Early return" })}
                    className="px-2.5 py-1 rounded bg-amber-600 text-white text-xs"
                  >
                    {isAr ? "إعادة الموظف" : "Return Employee"}
                  </button>
                </>
              )}
              <button
                type="button"
                onClick={() => loadExtensions(r.id)}
                className="px-2.5 py-1 rounded border text-xs"
              >
                {isAr ? "طلبات التمديد" : "Extensions"}
              </button>
              <button
                type="button"
                onClick={() => loadHistory(r.id)}
                className="px-2.5 py-1 rounded border text-xs"
              >
                {isAr ? "سجل التنقلات" : "Mobility History"}
              </button>
            </div>
            {(extensionsByReq[r.id] || []).length > 0 && (
              <div className="w-full pt-2 border-t space-y-1">
                {(extensionsByReq[r.id] || []).map((ext) => (
                  <div key={ext.id} className="flex flex-wrap items-center justify-between gap-2 text-xs bg-gray-50 p-2 rounded">
                    <span>{ext.status} — {ext.new_end_at} ({ext.requested_by})</span>
                    <div className="flex gap-1">
                      {ext.status === "PendingSourceApproval" && companyId === r.source_company_id && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleExtensionDecision(ext.id, r.id, "source", r.source_company_id, "Approved")}
                            className="px-2 py-0.5 rounded bg-green-600 text-white"
                          >
                            {isAr ? "موافقة المصدر" : "Approve Source Ext"}
                          </button>
                          <button
                            type="button"
                            onClick={() => handleExtensionDecision(ext.id, r.id, "source", r.source_company_id, "Rejected")}
                            className="px-2 py-0.5 rounded bg-red-600 text-white"
                          >
                            {isAr ? "رفض المصدر" : "Reject Source Ext"}
                          </button>
                        </>
                      )}
                      {ext.status === "PendingDestinationApproval" && companyId === r.destination_company_id && (
                        <>
                          <button
                            type="button"
                            onClick={() => handleExtensionDecision(ext.id, r.id, "destination", r.destination_company_id, "Approved")}
                            className="px-2 py-0.5 rounded bg-green-600 text-white"
                          >
                            {isAr ? "موافقة الوجهة" : "Approve Dest Ext"}
                          </button>
                          <button
                            type="button"
                            onClick={() => handleExtensionDecision(ext.id, r.id, "destination", r.destination_company_id, "Rejected")}
                            className="px-2 py-0.5 rounded bg-red-600 text-white"
                          >
                            {isAr ? "رفض الوجهة" : "Reject Dest Ext"}
                          </button>
                        </>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        ))}
      </section>

      {selectedHistory.length > 0 && (
        <section className="p-4 border rounded space-y-2">
          <h3 className="font-semibold text-sm">{isAr ? "سجل التنقلات" : "Mobility History"}</h3>
          {selectedHistory.map((ev) => (
            <div key={ev.id} className="text-xs text-gray-600">
              {ev.created_at} — {ev.event_type} ({ev.from_status ?? "-"} → {ev.to_status ?? "-"}) [{ev.actor_id}]
            </div>
          ))}
        </section>
      )}
    </main>
  );
}
