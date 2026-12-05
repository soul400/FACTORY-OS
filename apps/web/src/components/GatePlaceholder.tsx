"use client";

import { AppShell, useLang } from "@/components/AppShell";

export function GatePlaceholder({
  titleAr,
  titleEn,
  gateAr,
  gateEn,
  descAr,
  descEn,
}: {
  titleAr: string;
  titleEn: string;
  gateAr: string;
  gateEn: string;
  descAr: string;
  descEn: string;
}) {
  return (
    <AppShell titleAr={titleAr} titleEn={titleEn} subtitleAr={gateAr} subtitleEn={gateEn}>
      <PlaceholderBody descAr={descAr} descEn={descEn} gateAr={gateAr} gateEn={gateEn} />
    </AppShell>
  );
}

function PlaceholderBody({
  descAr,
  descEn,
  gateAr,
  gateEn,
}: {
  descAr: string;
  descEn: string;
  gateAr: string;
  gateEn: string;
}) {
  const { lang } = useLang();
  const isAr = lang === "ar";
  return (
    <div className="rounded-xl border border-dashed border-slate-300 bg-white p-8 text-center shadow-sm">
      <div className="inline-block rounded-full bg-blue-50 border border-blue-200 px-3 py-1 text-xs font-semibold text-blue-700 mb-3">
        {isAr ? gateAr : gateEn}
      </div>
      <p className="text-sm text-slate-600 max-w-xl mx-auto">{isAr ? descAr : descEn}</p>
    </div>
  );
}
