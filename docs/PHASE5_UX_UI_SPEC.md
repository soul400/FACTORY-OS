# FACTORY OS — المرحلة 5 (GATE 1)
# مواصفات تجربة المستخدم ونظام التصميم الشامل (النسخة النهائية المعتمدة)
**(`docs/PHASE5_UX_UI_SPEC.md`)**

---

## 1. رؤية التصميم، اللغة، ونظام المكونات الموحد
- **السمة الافتراضية:** فاتحة (`Light Theme`: `#F8FAFC`, `#FFFFFF`, `#E2E8F0`, `#0F172A`, `#2563EB`) مع دعم اختياري متسق لـ `Dark Theme` عبر متغيرات CSS واحدة.
- **اللغة والاتجاه:** العربية (`ar`, `dir="rtl"`) افتراضياً، مع تبديل فوري إلى الإنجليزية (`en`, `dir="ltr"`) يحدّث `document.documentElement.dir` و `lang` والجداول والأيقونات الاتجاهية.
- **المكونات الموحدة (`apps/web/src/components/ui/`):** `AppShell`, `Sidebar`, `TopBar`, `Breadcrumbs`, `PageHeader`, `ActionToolbar`, `DataTable`, `Pagination`, `StatusBadge`, `Tabs`, `Drawer`, `Modal`, `ConfirmDialog` (بدلاً من `window.confirm`/`window.prompt`), `ToastProvider`, `EmptyState`, `LoadingSkeleton`, `ErrorState`, `PermissionDeniedState` (`401`/`403`), `TaskTree`, `ActivityTimeline`.

---

## 2. نظام تصنيف توفر الميزات (على مستوى كل ميزة/إجراء)
لا يجوز استخدام شارة `Available` على مستوى الصفحة لإخفاء ميزات ناقصة؛ بل تُصنّف **كل ميزة وإجراء فردي** وفق:
- **`Available` (متاح):** المسار الخلفي موجود، والمنطق منفذ، ومتاح في الخادم، ومربوط بالواجهة، ومثبت تشغيلياً E2E.
- **`Limited` (محدود):** منفذ جزئياً مع قيود موثقة (تُعرض شارة `Limited` وتلميح يوضح القيد).
- **`Planned` (مخطط):** معتمد في التصميم (Gate 2–4) ولم يُنفذ بعد (الزر معطل `disabled` مع شارة `Planned`).
- **`Unavailable` (غير متاح):** غير مدعوم في البيئة الحالية (مثل تنفيذ شيفرات مستوردة على المضيف دون حاوية عزل).

---

## 3. توضيح سجل المصانع (`Factory Registry`)
تضم المنصة **ثلاثة أنواع مصانع متخصصة فقط**:
1. **مصنع العقول الرقمية (`Digital Mind Factory`)**
2. **مصنع الشركات الافتراضية (`Virtual Company Factory`)**
3. **مسبك المنتجات الذكية (`AI Product Foundry`)**

**سجل المصانع (`/factories`)** هو **واجهة إدارة واكتشاف على مستوى المنصة** لإدارة تسجيل هذه المصانع (أو أي مصنع مخصص يُسجَّل عبر `Factory SDK`)، والتحقق من الـ `Manifest` والإصدارات والحالة — **وليس مصنعاً رابعاً**.

---

## 4. التحقق من عقود API ومصفوفة التوفر التفصيلية لجميع المسارات الـ 14

> [!IMPORTANT]
> **ملاحظة تشغيلية موثقة:** في الشيفرة المصدرية (`apps/api/main.py` v0.8.0)، جميع الموجهات العشرة مسجلة (`VERIFIED_EXISTING` في الكود). أما العملية العاملة حالياً على `127.0.0.1:8010` خلال Gate 1 فهي تعمل بإصدار أقدم (`v0.5.0`) ولا تعرض بعد مسارات `companies_v1`, `foundry_v1`, `factories_v1` حتى يُعاد تشغيلها في Gate 2/4.

| المسار | الميزة / الإجراء الفردي | حالة الخلفية | متاح بالخادم العامل؟ | الواجهة | التوفر (`Label`) |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **`/`** | مؤشرات PostgreSQL و Ollama والمهام والموافقات والأحداث | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/`** | إرسال مهمة سريعة + الموافقة/الرفض | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/`** | مصادقة المشغل وهوية المستخدم في الشريط العلوي | `PROPOSED` | لا | مخطط | **`Planned`** |
| **`/agents`** | قائمة الوكلاء، التعديل، الإصدارات، المقارنة، الاستعادة، التفعيل | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/agents`** | استبدال `window.confirm` بـ `ConfirmDialog` والبحث/الفلترة | `VERIFIED_EXISTING` | نعم | إعادة تصميم | **`Planned`** |
| **`/studio`** | الخطوات 1–6 و 8 و 10–12 (إنشاء، نموذج، اختبار آمن، تفعيل) | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/studio`** | الخطوة 7: ربط المهارات تفاعلياً في المعالج | `VERIFIED_EXISTING` (`/skills`) | نعم | غير مربوطة بعد | **`Planned`** |
| **`/studio`** | الخطوة 9: إعداد الذاكرة في المعالج + حقنها في Runtime | `PARTIALLY_IMPLEMENTED` | API فقط | غير مربوطة بعد | **`Limited`** |
| **`/organization`** | المنظمات، الأقسام، الفرق، المناصب، منع الدوائر `422`، المخطط | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/companies`** | إنشاء شركة، الأهداف، KPIs، سير العمل، التحليلات | `VERIFIED_EXISTING` (v0.8.0) | لا (تحتاج إعادة تشغيل) | مربوطة | **`Limited`** |
| **`/companies`** | تقارير الأداء المفصلة لكل قسم مستقل | `PROPOSED` | لا | غير موجود | **`Planned`** |
| **`/foundry`** | إنشاء مشروع، `git init` معزول، توليد وثائق عبر Ollama، تجهيز الإصدار | `VERIFIED_EXISTING` (v0.8.0) | لا (تحتاج إعادة تشغيل) | مربوطة | **`Limited`** |
| **`/foundry`** | تشغيل البناء البرمجي الفعلي والاختبارات الآلية داخل مساحة العمل | `MISSING` | لا | غير موجود | **`Planned`** |
| **`/factories`** | عرض وتسجيل المصانع وتغيير حالتها وإصداراتها (`factories_v1`) | `VERIFIED_EXISTING` (v0.8.0) | لا (تحتاج إعادة تشغيل) | صفحة جديدة | **`Planned`** |
| **`/skills`** | تسجيل المهارات، الإصدارات، الفحص الأمني للاستيراد، التعيين، الاختبار | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/skills`** | تنفيذ سكريبتات خارجية مستوردة على المضيف (`ExecuteWorkspace`) | `MISSING` | لا | محظور | **`Unavailable`** |
| **`/memory`** | حفظ واسترجاع الذاكرة، العزل `403`، التصحيح البشري | `VERIFIED_EXISTING` | نعم | مربوطة (`window.prompt` سابقاً) | **`Available`** |
| **`/memory`** | إدارة سياسات المشاركة `MemoryAccessPolicy` + حقن Runtime | `PARTIALLY_IMPLEMENTED` | جزئي | غير مربوط | **`Planned`** |
| **`/collaboration`** | التفويض، خطط المدير التنفيذي، التسليمات، شجرة المهام، التبعيات | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/collaboration`** | إغلاق المهمة الأبوية تلقائياً والإلغاء التعاوني | `PARTIALLY_IMPLEMENTED` | جزئي | جزئي | **`Limited`** |
| **`/operations`** | مراقبة الطابور، الإلغاء، إعادة المحاولة المقيدة | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/operations`** | مراقبة `lease_expires_at`, `heartbeat_at`, استعادة المهام المتروكة | `PROPOSED` | لا | مخطط | **`Planned`** |
| **`/evaluation`** | القياس الآلي من DB، المراجعة البشرية، فصل المصادر | `VERIFIED_EXISTING` | نعم | مربوطة (`window.prompt` سابقاً) | **`Available`** |
| **`/evaluation`** | استدعاء `independent_model` آلياً من الواجهة | `PARTIALLY_IMPLEMENTED` | لا | مخطط | **`Limited`** |
| **`/governance`** | الموافقات المعلقة، السياسات، الإيقاف الطارئ (`emergency_stop`) | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/governance`** | فرض حدود التوكنز والتكرارات التراكمية في `runtime.py` + ربط واجهة `/budgets` | `PARTIALLY_IMPLEMENTED` | جزئي | غير مربوط | **`Limited`** |
| **`/settings`** | عرض نماذج Ollama المكتشفة والسياسة المحلية | `VERIFIED_EXISTING` | نعم | مربوطة | **`Available`** |
| **`/settings`** | إدارة حسابات المستخدمين والأدوار والمصادقة والميزانيات | `PROPOSED` | لا | مخطط | **`Planned`** |

---

## 5. متطلبات التجاوب والاتجاه وإتاحة الوصول
- استخدام الخصائص المنطقية (`ms-*`, `me-*`, `ps-*`, `pe-*`, `text-start`, `text-end`) في جميع المكونات لمنع أخطاء المحاذاة عند التبديل بين `RTL` و `LTR`.
- شريط جانبي قابل للطي على الشاشات الصغيرة (`Drawer`)، وجداول داخل `overflow-x-auto`.
- تباين WCAG AA (`>= 4.5:1`)، ودعم كامل للوحة المفاتيح (`Tab`, `Escape`) ووسوم `aria-label`.
