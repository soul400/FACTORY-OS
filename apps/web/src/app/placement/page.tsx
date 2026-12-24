"use client";

import { useState } from "react";

export default function PlacementPage() {
  const [lang, setLang] = useState<"ar" | "en">("ar");
  const isAr = lang === "ar";

  return (
    <main dir={isAr ? "rtl" : "ltr"} className="p-6 max-w-5xl mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-bold">
          {isAr ? "التسكين التشغيلي وإدارة السعة" : "Operational Placement & Capacity"}
        </h1>
        <button
          onClick={() => setLang(isAr ? "en" : "ar")}
          className="px-3 py-1 border rounded"
        >
          {isAr ? "English" : "العربية"}
        </button>
      </div>
      <p className="text-sm text-gray-600">
        {isAr
          ? "إدارة طلبات التسكين المعتمدة من التوصيات المهنية، وحجوزات السعة، ومراكز التكلفة المعزولة، مع الحفاظ على حالة المسودة للوكلاء."
          : "Manage placement requests from approved recommendations, capacity windows, and isolated cost centers while preserving Draft agent status."}
      </p>
      <section className="grid grid-cols-1 md:grid-cols-2 gap-4">
        <div className="p-4 border rounded">
          <h2 className="font-semibold mb-2">
            {isAr ? "طلبات التسكين والموافقات" : "Placement Requests & Approvals"}
          </h2>
          <p className="text-xs text-gray-500">
            {isAr ? "يتطلب موافقة بشرية مستقلة قبل إنشاء الاتفاقية." : "Requires independent human approval before agreement creation."}
          </p>
        </div>
        <div className="p-4 border rounded">
          <h2 className="font-semibold mb-2">
            {isAr ? "التوافر والسعة ومراكز التكلفة" : "Availability, Capacity & Cost Centers"}
          </h2>
          <p className="text-xs text-gray-500">
            {isAr ? "كشف تعارض الجداول وحجز الميزانية المعزولة لكل شركة." : "Scheduling conflict detection and company-isolated budget holds."}
          </p>
        </div>
      </section>
    </main>
  );
}
