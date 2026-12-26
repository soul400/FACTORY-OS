"use client";

import { useState } from "react";

export default function MobilityPage() {
  const [lang, setLang] = useState<"ar" | "en">("ar");
  const isAr = lang === "ar";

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

      <section className="grid grid-cols-1 md:grid-cols-4 gap-3">
        {[
          { ar: "نقل موظف", en: "Transfer Employee" },
          { ar: "إعارة موظف", en: "Second Employee" },
          { ar: "الموافقة على النقل", en: "Approve Mobility" },
          { ar: "رفض الطلب", en: "Reject Request" },
          { ar: "تمديد الإعارة", en: "Extend Secondment" },
          { ar: "إنهاء الإعارة", en: "End Secondment" },
          { ar: "إعادة الموظف", en: "Return Employee" },
          { ar: "سجل التنقلات", en: "Mobility History" },
        ].map((item) => (
          <div key={item.en} className="p-3 rounded border text-sm font-medium">
            {isAr ? item.ar : item.en}
          </div>
        ))}
      </section>
    </main>
  );
}
