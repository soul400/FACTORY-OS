"use client";

import { useCallback, useEffect, useState } from "react";
import { AppShell, useLang } from "@/components/AppShell";
import { API_URL, apiFetch as fetch } from "@/lib/api";

interface ProjectItem {
  id: string;
  slug: string;
  name: string;
  idea_summary: string;
  current_stage: string;
  workspace_path: string;
  git_initialized: boolean;
}

interface ArtifactItem {
  id: string;
  stage: string;
  title: string;
  file_path: string;
  content: string;
}

function FoundryContent() {
  const { lang } = useLang();
  const isAr = lang === "ar";

  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [stages, setStages] = useState<string[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [artifacts, setArtifacts] = useState<ArtifactItem[]>([]);

  const [slug, setSlug] = useState("");
  const [name, setName] = useState("");
  const [idea, setIdea] = useState("");

  const [stage, setStage] = useState("prd_generation");
  const [artTitle, setArtTitle] = useState("Product Requirements Document");
  const [filePath, setFilePath] = useState("docs/04_prd.md");
  const [useModel, setUseModel] = useState(true);
  const [err, setErr] = useState<string | null>(null);

  const loadBase = useCallback(async () => {
    const [pRes, sRes] = await Promise.all([
      fetch(`${API_URL}/api/v1/foundry/projects`),
      fetch(`${API_URL}/api/v1/foundry/stages`),
    ]);
    if (pRes.ok) {
      const pList: ProjectItem[] = await pRes.json();
      setProjects(pList);
      if (pList.length > 0 && !selectedId) setSelectedId(pList[0].id);
    }
    if (sRes.ok) setStages(await sRes.json());
  }, [selectedId]);

  const loadArtifacts = useCallback(async (id: string) => {
    if (!id) return;
    const res = await fetch(`${API_URL}/api/v1/foundry/projects/${id}/artifacts`);
    if (res.ok) setArtifacts(await res.json());
  }, []);

  useEffect(() => {
    loadBase();
  }, [loadBase]);

  useEffect(() => {
    if (selectedId) loadArtifacts(selectedId);
  }, [selectedId, loadArtifacts]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    setErr(null);
    const res = await fetch(`${API_URL}/api/v1/foundry/projects`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ slug: slug.trim(), name: name.trim(), idea_summary: idea.trim() }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErr(data.detail || "Failed to create project");
      return;
    }
    setSlug("");
    setName("");
    setIdea("");
    setSelectedId(data.id);
    await loadBase();
  };

  const handleAdvance = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedId) return;
    setErr(null);
    const res = await fetch(`${API_URL}/api/v1/foundry/projects/${selectedId}/stages`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ stage, title: artTitle, file_path: filePath, use_model: useModel }),
    });
    const data = await res.json();
    if (!res.ok) {
      setErr(data.detail || "Stage generation failed");
      return;
    }
    await loadBase();
    await loadArtifacts(selectedId);
  };

  const selectedProject = projects.find((p) => p.id === selectedId);

  return (
    <div className="space-y-6">
      {err && <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">{err}</div>}

      <form onSubmit={handleCreate} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
        <h2 className="text-base font-semibold text-slate-900">{isAr ? "بدء مشروع جديد (مع مساحة عمل و Git)" : "New Project (Controlled Workspace + Git)"}</h2>
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <input value={slug} onChange={(e) => setSlug(e.target.value)} placeholder="slug (e.g. invoice-app)" className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
          <input value={name} onChange={(e) => setName(e.target.value)} placeholder={isAr ? "اسم المنتج" : "Product name"} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
        </div>
        <textarea value={idea} onChange={(e) => setIdea(e.target.value)} placeholder={isAr ? "وصف الفكرة..." : "Idea summary..."} className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm h-20" required />
        <button type="submit" className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-semibold text-white hover:bg-blue-700">{isAr ? "إنشاء المشروع ومساحة العمل" : "Create Project & Workspace"}</button>
      </form>

      {projects.length > 0 && (
        <div className="space-y-4">
          <select value={selectedId} onChange={(e) => setSelectedId(e.target.value)} className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm">
            {projects.map((p) => <option key={p.id} value={p.id}>{p.name} ({p.current_stage})</option>)}
          </select>

          {selectedProject && (
            <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm text-xs space-y-1">
              <div><strong>Workspace:</strong> {selectedProject.workspace_path}</div>
              <div><strong>Git Initialized:</strong> {selectedProject.git_initialized ? "Yes" : "No"} · <strong>Stage:</strong> {selectedProject.current_stage}</div>
            </div>
          )}

          <form onSubmit={handleAdvance} className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-3">
            <h3 className="text-base font-semibold">{isAr ? "تنفيذ مرحلة وإنتاج مخرج في مساحة العمل" : "Advance Stage & Generate Artifact"}</h3>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <select value={stage} onChange={(e) => setStage(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm">
                {stages.map((s) => <option key={s} value={s}>{s}</option>)}
              </select>
              <input value={artTitle} onChange={(e) => setArtTitle(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
              <input value={filePath} onChange={(e) => setFilePath(e.target.value)} className="rounded-lg border border-slate-300 px-3 py-2 text-sm" required />
            </div>
            <label className="flex items-center gap-2 text-xs text-slate-600">
              <input type="checkbox" checked={useModel} onChange={(e) => setUseModel(e.target.checked)} />
              <span>{isAr ? "توليد المحتوى عبر Ollama المحلي" : "Generate via local Ollama"}</span>
            </label>
            <button type="submit" className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-semibold text-white">{isAr ? "تنفيذ وحفظ المخرج" : "Execute Stage"}</button>
          </form>

          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-2.5">
            <h3 className="text-base font-semibold">{isAr ? `مخرجات المشروع (${artifacts.length})` : `Project Artifacts (${artifacts.length})`}</h3>
            {artifacts.map((a) => (
              <div key={a.id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1">
                <div className="flex justify-between font-semibold">
                  <span>{a.title} ({a.file_path})</span>
                  <span className="text-blue-700">{a.stage}</span>
                </div>
                <pre className="whitespace-pre-wrap text-slate-700 font-sans">{a.content.slice(0, 400)}</pre>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

export default function FoundryPage() {
  return (
    <AppShell
      titleAr="مسبك المنتجات الذكية"
      titleEn="AI Product Foundry"
      subtitleAr="تحويل الأفكار إلى مشاريع برمجية عبر 12 مرحلة داخل مساحات عمل معزولة مع Git"
      subtitleEn="Convert ideas into software projects across 12 stages in sandboxed Git workspaces"
    >
      <FoundryContent />
    </AppShell>
  );
}
