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

## Package A — runtime hardening (local development)

The additive Alembic revision is `0008_runtime_hardening`.
See [implementation and acceptance notes](docs/PACKAGE_A_IMPLEMENTATION.md)
before upgrading an existing installation. Back up and verify restore on a
separate database first. The operator must bootstrap using a private
`BOOTSTRAP_SECRET` of at least 32 characters, then log in from the web UI.

Integration tests are isolated from production. Set `TEST_DATABASE_URL`
to a PostgreSQL database named exactly `factory_os_test`, with a dedicated
non-admin role named `factory_os_tester`. Never grant that role access to
`factory_os`. With no test URL, integration tests skip and unit tests
remain disconnected. By default integration tests substitute only the
Ollama model adapter; set `FACTORY_TEST_REAL_OLLAMA=1` to use an installed
local Ollama model. The API and worker always execute against the test DB.

## Package B1 — managed companies (isolated development only)

The additive company-scoping revision is `0009_company_scope`, on the Package B
development branch. See [B1 implementation and verification](docs/PACKAGE_B_IMPLEMENTATION.md).
New scoped companies and reusable employee assignments are operated through
`/company-workspace` and `/api/v2/companies`. Existing records are **not**
automatically assigned to a company. The group owner retains legacy access;
ordinary operators require explicit managed-company membership.

**Do not run the migration on the existing operating database.** The Package A
operational upgrade is deferred and its independent recovery condition remains
open. B1 is engineering-tested on isolated PostgreSQL, not operationally
accepted on Windows.
