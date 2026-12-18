"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface MemoryItem {
  id: string;
  scope: string;
  owner_id: string;
  title: string;
  content: string;
  source_type: string;
  trust_level: string;
  is_conflict: boolean;
  conflict_notes: string | null;
}

function MemoryContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [items, setItems] = useState<MemoryItem[]>([]);
  const [scopeFilter, setScopeFilter] = useState("");
  const [search, setSearch] = useState("");

  const [scope, setScope] = useState("KnowledgeBase");
  const [ownerId, setOwnerId] = useState("global");
  const [title, setTitle] = useState("");
  const [content, setContent] = useState("");
  const [sourceType, setSourceType] = useState("user_input");
  const [err, setErr] = useState<string | null>(null);

  const loadMemories = useCallback(async () => {
    const params = new URLSearchParams();
    if (scopeFilter) params.set("scope", scopeFilter);
    if (search.trim()) params.set("search", search.trim());
    const res = await fetch(`${API_URL}/api/v1/memories/query?${params.toString()}`);
    if (res.ok) setItems(await res.json());
  }, [scopeFilter, search]);

  useEffect(() => {
    loadMemories();
  }, [loadMemories]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    const res = await fetch(`${API_URL}/api/v1/memories`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scope,
        owner_id: ownerId.trim(),
        title: title.trim(),
        content: content.trim(),
        source_type: sourceType,
      }),
    });
    if (!res.ok) {
      const d = await res.json();
      setErr(d.detail || "Failed to save memory");
      return;
    }
    setTitle("");
    setContent("");
    await loadMemories();
  };

  const handleCorrect = async (m: MemoryItem) => {
    const updated = window.prompt(isAr ? "تعديل وتصحيح المحتوى:" : "Correct memory content:", m.content);
    if (updated === null) return;
    await fetch(`${API_URL}/api/v1/memories/${m.id}/correct`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ new_content: updated, mark_resolved: true }),
    });
    await loadMemories();
  };

  return (
    <div className="space-y-6">
      {err && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      <form onSubmit={handleCreate} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900">{isAr ? "إضافة سجل ذاكرة / معرفة" : "Add Memory / Knowledge Record"}</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <select value={scope} onChange={(e) => setScope(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
            <option value="Working">Working</option>
            <option value="Agent">Agent</option>
            <option value="Team">Team</option>
            <option value="Organization">Organization</option>
            <option value="KnowledgeBase">KnowledgeBase</option>
          </select>
          <input value={ownerId} onChange={(e) => setOwnerId(e.target.value)} placeholder="owner_id (agent/team/org ID)" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <select value={sourceType} onChange={(e) => setSourceType(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
            <option value="user_input">user_input</option>
            <option value="document">document</option>
            <option value="agent_output">agent_output (unverified_model)</option>
          </select>
        </div>
        <input value={title} onChange={(e) => setTitle(e.target.value)} placeholder={isAr ? "العنوان" : "Title"} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
        <textarea value={content} onChange={(e) => setContent(e.target.value)} placeholder={isAr ? "المحتوى..." : "Content..."} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm h-20" required />
        <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">
          {isAr ? "حفظ في الذاكرة" : "Save Memory"}
        </button>
      </form>

      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
        <div className="flex flex-wrap gap-3 items-center justify-between">
          <h2 className="text-base font-semibold text-slate-900">{isAr ? `السجلات (${items.length})` : `Records (${items.length})`}</h2>
          <div className="flex gap-2">
            <select value={scopeFilter} onChange={(e) => setScopeFilter(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm">
              <option value="">{isAr ? "كل النطاقات" : "All scopes"}</option>
              <option value="Working">Working</option>
              <option value="Agent">Agent</option>
              <option value="Team">Team</option>
              <option value="Organization">Organization</option>
              <option value="KnowledgeBase">KnowledgeBase</option>
            </select>
            <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder={isAr ? "بحث..." : "Search..."} className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm" />
          </div>
        </div>

        <div className="space-y-2.5">
          {items.map((m) => (
            <div key={m.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-sm space-y-1">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-semibold text-slate-900">{m.title}</span>
                <div className="flex gap-2 text-xs">
                  <span className="rounded bg-blue-50 border border-blue-200 px-2 py-0.5 text-blue-700">{m.scope}:{m.owner_id}</span>
                  <span className="rounded bg-white border border-slate-200 px-2 py-0.5 text-slate-700">{m.trust_level}</span>
                </div>
              </div>
              <p className="text-xs text-slate-700">{m.content}</p>
              <div className="flex justify-end">
                <button onClick={() => handleCorrect(m)} className="text-xs font-medium text-blue-600 hover:underline">
                  {isAr ? "تصحيح واعتماد بشري" : "Correct & Approve"}
                </button>
              </div>
            </div>
          ))}
          {items.length === 0 && <p className="text-sm text-slate-400">{isAr ? "لا توجد سجلات ذاكرة" : "No memory records"}</p>}
        </div>
      </div>
    </div>
  );
}

export default function MemoryPage() {
  return (
    <AppShell
      titleAr="الذاكرة والمعرفة"
      titleEn="Memory & Knowledge"
      subtitleAr="نطاقات الذاكرة الخمسة، تتبع المصادر، الحماية من الوصول غير المصرح به، والتصحيح البشري"
      subtitleEn="Five memory scopes, source attribution, isolation enforcement, and human correction"
    >
      <MemoryContent />
    </AppShell>
  );
}
