"use client";

import Link from "next/link";
import { useOperatorRole } from "./AuthGate";
import { usePathname } from "next/navigation";
import { createContext, useContext, useState, useEffect } from "react";
import {
  Activity,
  Award,
  Bot,
  Brain,
  Building2,
  GitBranch,
  LayoutDashboard,
  Settings,
  ShieldCheck,
  Sliders,
  Sparkles,
} from "lucide-react";

export type Lang = "ar" | "en";

const LangContext = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({
  lang: "ar",
  setLang: () => {},
});

export function useLang() {
  return useContext(LangContext);
}

const NAV_ITEMS = [
  { href: "/workforce", ar: "بناء القوى العاملة", en: "Workforce Builder", icon: Award },
  { href: "/factory-hq", ar: "مقر المصنع", en: "Factory HQ", icon: Building2 },
  { href: "/", ar: "مركز القيادة", en: "Command Center", icon: LayoutDashboard },
  { href: "/agents", ar: "الوكلاء الرقميون", en: "Digital Agents", icon: Bot },
  { href: "/studio", ar: "استوديو الوكيل", en: "Agent Studio", icon: Sliders },
  { href: "/organization", ar: "الهيكل التنظيمي", en: "Organization", icon: Building2 },
  { href: "/mobility", ar: "نقل وإعارة الموظفين", en: "Employee Mobility", icon: Building2 },
  { href: "/company-workspace", ar: "مساحة الشركات", en: "Company Workspace", icon: Building2 },
  { href: "/companies", ar: "الشركات الافتراضية", en: "Virtual Companies", icon: Building2 },
  { href: "/foundry", ar: "مسبك المنتجات", en: "Product Foundry", icon: Sparkles },
  { href: "/skills", ar: "المهارات", en: "Skills", icon: Sparkles },
  { href: "/memory", ar: "الذاكرة والمعرفة", en: "Memory & Knowledge", icon: Brain },
  { href: "/collaboration", ar: "التعاون والتفويض", en: "Collaboration", icon: GitBranch },
  { href: "/operations", ar: "العمليات", en: "Operations", icon: Activity },
  { href: "/evaluation", ar: "التقييم", en: "Evaluation", icon: Award },
  { href: "/governance", ar: "الحوكمة", en: "Governance", icon: ShieldCheck },
  { href: "/settings", ar: "الإعدادات", en: "Settings", icon: Settings },
];

export function AppShell({
  titleAr,
  titleEn,
  subtitleAr,
  subtitleEn,
  children,
}: {
  titleAr: string;
  titleEn: string;
  subtitleAr?: string;
  subtitleEn?: string;
  children: React.ReactNode;
}) {
  const [lang, setLang] = useState<Lang>("ar");
  useEffect(() => { const saved = localStorage.getItem("factory-lang"); if (saved === "ar" || saved === "en") setLang(saved); }, []);
  const pathname = usePathname();
  const operatorRole = useOperatorRole();
  const isAr = lang === "ar";

  return (
    <LangContext.Provider value={{ lang, setLang }}>
      <div
        dir={isAr ? "rtl" : "ltr"}
        className="min-h-screen bg-slate-50 text-slate-900 flex flex-col lg:flex-row"
      >
        {/* Sidebar */}
        <aside className="w-full lg:w-64 shrink-0 border-b lg:border-b-0 lg:border-e border-slate-200 bg-white">
          <div className="flex items-center justify-between px-5 py-4 border-b border-slate-200">
            <div>
              <div className="text-base font-bold text-slate-900 tracking-tight">FACTORY OS</div>
              <div className="text-xs text-blue-600 font-medium">
                {isAr ? "مصنع العقول الرقمية" : "Digital Mind Factory"}
              </div>
            </div>
            <button
              type="button"
              onClick={() => { const next = isAr ? "en" : "ar"; setLang(next); localStorage.setItem("factory-lang", next); window.dispatchEvent(new Event("factory-language-change")); }}
              className="rounded-md border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-100"
            >
              {isAr ? "EN" : "عربي"}
            </button>
          </div>
          <nav className="p-3 flex lg:flex-col gap-1 overflow-x-auto">
            {NAV_ITEMS.filter(item => operatorRole === "owner" || ["/company-workspace", "/factory-hq", "/mobility"].includes(item.href)).map((item) => {
              const Icon = item.icon;
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`flex items-center gap-2.5 rounded-lg px-3 py-2 text-sm font-medium whitespace-nowrap transition-colors ${
                    active
                      ? "bg-blue-50 text-blue-700 border border-blue-200"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  <Icon className="h-4 w-4 shrink-0" />
                  <span>{isAr ? item.ar : item.en}</span>
                </Link>
              );
            })}
          </nav>
        </aside>

        {/* Main Content */}
        <div className="flex-1 min-w-0">
          <header className="bg-white border-b border-slate-200 px-6 py-4">
            <h1 className="text-xl font-bold text-slate-900">{isAr ? titleAr : titleEn}</h1>
            {(subtitleAr || subtitleEn) && (
              <p className="text-sm text-slate-500 mt-0.5">{isAr ? subtitleAr : subtitleEn}</p>
            )}
          </header>
          <main className="p-6 max-w-7xl mx-auto">{children}</main>
        </div>
      </div>
    </LangContext.Provider>
  );
}
