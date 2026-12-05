# FACTORY OS — المرحلة 2: مصنع العقول الرقمية (Digital Mind Factory)

نظام تشغيل محلي أولاً (Local-First) لإدارة وتنسيق الوكلاء الرقميين والمنظمات والمهارات والذاكرة والحوكمة والتقييم.

## المتطلبات المحلية
- Python 3.11+
- Node.js 20+ و `pnpm`
- PostgreSQL 18 (`localhost:5432`, قاعدة `factory_os`)
- Ollama (`http://localhost:11434`, النماذج المتوفرة: `qwen2.5:3b`, `qwen3.5:9b`)

## الترحيلات (Alembic)
- `0001_initial_phase1` — النواة الأساسية والطابور والصلاحيات والتدقيق
- `0002_gate2_agents_org` — إصدارات الوكلاء والهيكل التنظيمي ومنع الحلقات
- `0003_gate3_skills_memory` — محرك المهارات والفحص الأمني والذاكرة المعزولة
- `0004_gate4_orchestration` — التفويض والتبعيات والتسليمات والمدير التنفيذي الهجين
- `0005_gate5_evaluations` — محرك التقييم المنفصل المصادر

## تشغيل المنصة محلياً
```powershell
.\.venv\Scripts\alembic.exe upgrade head
.\.venv\Scripts\uvicorn.exe apps.api.main:app --host 127.0.0.1 --port 8010
.\.venv\Scripts\python.exe -m apps.worker.runner
pnpm --dir apps\web start
```

## الصفحات (Light Theme + Arabic RTL / English LTR)
- `/` — مركز القيادة
- `/agents` — الوكلاء الرقميون (الإصدارات، المقارنة، الاستعادة)
- `/studio` — استوديو الوكيل (معالج 12 خطوة + اختبار آمن)
- `/organization` — الهيكل التنظيمي (المنظمات، الأقسام، الفرق، المخطط التنظيمي)
- `/skills` — مكتبة المهارات والفحص الأمني للاستيراد
- `/memory` — الذاكرة والمعرفة متعددة النطاقات
- `/collaboration` — التعاون والتفويض والمدير التنفيذي الهجين
- `/operations` — طابور العمليات المباشر
- `/evaluation` — التقييم (آلي وبشري)
- `/governance` — الحوكمة والموافقات والإيقاف الطارئ
- `/settings` — الإعدادات والنماذج المحلية

## الاختبارات
```powershell
.\.venv\Scripts\pytest.exe -v
pnpm --dir apps\web build
```
