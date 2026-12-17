# FACTORY OS — المرحلة 5 (GATE 1)
# مواصفات المعمارية التقنية وتحصين نواة التنفيذ (النسخة النهائية المعتمدة)
**(`docs/PHASE5_TECHNICAL_ARCHITECTURE_SPEC.md`)**

---

## 1. الحالة الفعلية المثبتة مقابل المقترحة
- **`VERIFIED_EXISTING`:** `Modular Monolith` (`apps/api`, `apps/worker`, `apps/web`, `core/`, `factories/`), طابور PostgreSQL (`SELECT ... FOR UPDATE SKIP LOCKED`) مع `TaskDependency`, بوابة `OllamaAdapter`, صلاحيات `authorize_tool_call`, سجل `audit_events`, وعزل الذاكرة في `core/memory/service.py`.
- **`PARTIALLY_IMPLEMENTED`:**
  - `create_executive_plan()` ينشئ مهمة أبوية في `Running` ولا يغلقها عند اكتمال المهام الفرعية (6 مهام عالقة).
  - `ResourceBudget` يتحقق من `emergency_stop` فقط دون فرض `max_iterations` أو `max_tokens_per_task` في `runtime.py`.
  - `core/memory/service.py` غير مربوط بـ `execute_task()` في `core/agents/runtime.py`.
- **`MISSING` / `PROPOSED`:** المصادقة (`users` فارغ)، عقود الإيجار والحاجز (`lease_token`, `lease_generation`, `lease_expires_at`, `heartbeat_at`), الإلغاء التعاوني للأب-الابن (`CancellationRequested`), فرض `lifecycle_status == "Active"` في التنفيذ، وعزل قاعدة بيانات الاختبارات `factory_os_test`.

---

## 2. الحلول التقنية التفصيلية (الأجزاء 1–6)

### 2.1 فرض ميزانيات الموارد التراكمية قبل التوليد وبعده (`Resource Budget Enforcement`)
- **الموقع المستهدف:** `core/models/gateway.py`, `core/agents/runtime.py`, `core/permissions/engine.py`, `infrastructure/database/models.py` (`ResourceBudget`, `Task`, `ModelUsage`).
- **التمييز الصريح بين الحدود الستة:**
  1. `max_prompt_tokens`: الحد الأقصى لتوكنز الإدخال في الطلب الواحد (افتراضي `6144`).
  2. `max_completion_tokens`: الحد الأقصى لتوكنز الإخراج في الطلب الواحد (افتراضي `2048`).
  3. `max_tokens_per_task`: السقف التراكمي الإجمالي (إدخال + إخراج) عبر **جميع** استدعاءات النموذج وإعادة المحاولات لنفس المهمة (افتراضي `8192`).
  4. `max_iterations`: الحد الأقصى لحلقات التنفيذ داخل المهمة (افتراضي `5`).
  5. `max_tool_calls`: الحد الأقصى لاستدعاءات الأدوات داخل المهمة (افتراضي `5`).
  6. `max_duration_seconds`: المهلة الزمنية الإجمالية للمهمة (افتراضي `120`).
- **بروتوكول الفحص والاحتساب الذري (`Pre-Generation & Cumulative Accounting`):**
  1. **حساب المتبقي قبل كل استدعاء:** داخل قفل صف المهمة (`SELECT ... FOR UPDATE` على `tasks`), يُحسب `remaining = max_tokens_per_task - (cumulative_prompt_tokens + cumulative_completion_tokens + reserved_tokens)`.
  2. **الحجز الذري المتزامن (`Atomic Reservation`):** لمنع استدعاءين متوازيين لنفس المهمة من تجاوز الميزانية، تُحجز السعة المطلوبة ذرياً في `tasks.reserved_tokens` قبل إطلاق طلب النموذج.
  3. **فحص الإدخال وحساب حد الإخراج الفعلي:** يُقدّر حجم الـ Prompt (`est_prompt = max(1, len(prompt) // 4)`). إذا كان `est_prompt > max_prompt_tokens` أو `est_prompt >= remaining`، يُرفض الطلب قبل التوليد (أو يُقتطع السياق الآمن وفق السياسة) دون استدعاء Ollama. وإلا يُحسب `effective_output_limit = min(max_completion_tokens, remaining - est_prompt)`.
  4. **تمرير الحد إلى محول النموذج:** `ModelGateway.generate(..., max_output_tokens=effective_output_limit)` يمرر `options={"num_predict": effective_output_limit}` إلى `OllamaAdapter.chat()`.
  5. **المحاسبة بعد التوليد (`Actual vs Estimated`):** تُسجل الأرقام الفعلية في `ModelUsage` مع `usage_source="actual"`. إذا أعاد المزود `0` أو قيماً ناقصة، تُحسب القيمة الاحتياطية `max(1, len(text) // 4)` وتُسجل في حقل `estimated_tokens` مع `usage_source="estimated"`، وتُضاف إلى `cumulative_prompt_tokens` / `cumulative_completion_tokens` (بما فيها المحاولات المعادة).
  6. **الاستنفاد والمخرجات الجزئية:** عند بلوغ أي حد، تُحفظ المخرجات الجزئية في `task.output_payload` وتُنهى المهمة بحالة `Failed` (`failure_category="budget_exceeded"`) مع حدث `budget.exceeded`. ولا يُسمح لأي وكيل بتعديل ميزانيته.

### 2.2 بروتوكول إلغاء الأب والأبناء (`Parent-Child Lifecycle & Cancellation`)
- **الموقع المستهدف:** `core/orchestration/service.py`, `core/agents/runtime.py`, `apps/worker/runner.py`.
- **القاعدة الحاكمة:** يُحظر وضع المهمة الأبوية في الحالة النهائية `Cancelled` ما دامت هناك مهام فرعية نشطة غير محسومة.
- **الحالات الجديدة:** إضافة `WaitingChildren` و `CancellationRequested` إلى حالات `Task`.
- **بروتوكول الإلغاء (10 خطوات):**
  1. **طلب الإلغاء:** `cancel_task(parent)` ينقل المهمة الأبوية إلى `CancellationRequested` (مع `cancel_requested_at = now`) ويسجل `task.cancel_requested`.
  2. **النشر للأبناء المنتظرين:** أي ابن في `Queued` أو `WaitingApproval` ينتقل فوراً إلى `Cancelled` (`failure_category="cancelled"`) مع حدث `task.cancel_propagated`.
  3. **الإلغاء التعاوني للأبناء الجارية (`Running`):** تُضبط حالة الابن إلى `CancellationRequested` دون كسر المعاملة.
  4. **نقاط الفحص داخل `runtime.py`:** يفحص العامل حالة المهمة (`status == 'CancellationRequested'`) قبل استدعاء الأداة، وقبل استدعاء النموذج، وبعد استدعاء النموذج، وقبل حفظ النتيجة؛ وعند رصدها يتوقف فوراً وينتقل الابن إلى `Cancelled` مع حدث `task.cancel_acknowledged`.
  5. **فترة السماح القصوى (`CANCEL_GRACE_SECONDS = 30`):** إذا لم يتوقف ابن `CancellationRequested` خلال 30 ثانية (مثلاً لتعطل العامل)، يقوم `recover_expired_leases()` بتحويله إلى `Cancelled` (`failure_category="cancelled"`) وتحرير ملكيته.
  6. **ملكية الإيجار أثناء الإلغاء:** يبقى فحص `lease_token` و `lease_generation` سارياً بحيث لا يستطيع العامل المتأخر الكتابة فوق حالة `Cancelled`.
  7. **الإغلاق النهائي للأب:** تستدعي `reconcile_parent_task()` بعد كل انتقال لابن؛ ولا ينتقل الأب إلى `Cancelled` إلا عندما تصل **جميع** المهام الفرعية إلى حالات نهائية، مع تسجيل `task.cancelled`.
  8. **الأب المتداخل:** يصعد الإلغاء والتسوية إلى `parent.parent_task_id` بنفس القواعد.

| الحالة الحالية للمهمة | الحدث | الحالة الجديدة | الملاحظة |
| :--- | :--- | :--- | :--- |
| `Queued` / `WaitingApproval` | نشر إلغاء الأب (`cancel_task`) | `Cancelled` | إغلاق فوري آمن |
| `Running` (ابن) | طلب إلغاء (`cancel_task`) | `CancellationRequested` | يتوقف عند نقطة الفحص التالية |
| `CancellationRequested` | اعتراف العامل أو انتهاء مهلة 30ث | `Cancelled` | تحرير الإيجار وتسوية الأب |
| `WaitingChildren` (أب) | طلب إلغاء الأب | `CancellationRequested` | ينتظر حسم كل الأبناء أولاً |
| `CancellationRequested` (أب) | وصول كل الأبناء لحالات نهائية | `Cancelled` | إنهاء نهائي للأب |
| `WaitingChildren` (أب) | فشل ابن وبقاء أشقاء جاريين | `WaitingChildren` | تستمر الأشقاء لحفظ الناجح منها |
| `WaitingChildren` (أب) | انتهاء كل الأبناء (أحدهم `Failed`) | `Failed` | حفظ مخرجات الناجحين وتفاصيل الفشل |
| `Failed` (أب) | إعادة محاولة ابن فاشل فقط | `WaitingChildren` | لا تُعاد الأشقاء `Completed` |

- **إجراء تسوية المهام الست العالقة (في Gate 2 فقط):** سكريبت `infrastructure/scripts/reconcile_stuck_parents.py` يفحص كل أب `Running` (`17aaeb32`, `b285f964`, `f6d018f8`, `d40ae1ed`, `e1440e5c`, `08bedd4c`) ويتأكد من اكتمال أبنائه ثم يغلقه إلى `Completed` مع حدث `migration.reconcile_stuck_parent`.

### 2.3 ملكية الإيجار، الحاجز، والاستعادة وإعادة المحاولة (`Lease, Fencing & Retry Policy`)
- **حقول `tasks` المقترحة:** `lease_token` (`String(36)`), `lease_generation` (`Integer`, default `0`), `lease_expires_at` (`DateTime`), `heartbeat_at` (`DateTime`), `next_retry_at` (`DateTime`), `failure_category` (`String(60)`).
- **بروتوكول الحاجز (`Fencing`):**
  - `claim_next_queued_task()` يضبط `lease_token = uuid4()`, `lease_generation += 1`, `lease_expires_at = now + 180s` بشرط `status == 'Queued' AND (next_retry_at IS NULL OR next_retry_at <= now)` وباحترام `TaskDependency`.
  - كل `heartbeat` وكل `commit` نهائي يشترط `WHERE id = :id AND status IN ('Running', 'CancellationRequested') AND lease_token = :token AND lease_generation = :gen`.
  - أي عامل متأخر يفقد ملكيته يُرفض التزامه ويُسجل `task.stale_worker_fenced`.
- **سياسة الإعادة والتأخير الأسي (`Exponential Backoff`) وتصنيف الفشل:**
  - التأخير الأسي: `delay = min(MAX_BACKOFF_SECONDS, BASE_BACKOFF_SECONDS * (2 ** (retry_count - 1)))` حيث `BASE_BACKOFF_SECONDS = 5`, `MAX_BACKOFF_SECONDS = 300`, ويُضبط `next_retry_at = now + delay`.
  - **`WaitingApproval`:** لا تُستعاد ولا تُعاد محاولتها تلقائياً أبداً.

| `failure_category` | السبب | قابل للإعادة؟ | السلوك |
| :--- | :--- | :---: | :--- |
| `worker_lost` | انتهاء `lease_expires_at` / تعطل العامل | نعم (ضمن `max_retries`) | إعادة لـ `Queued` مع `next_retry_at` ورفع `retry_count` |
| `model_timeout` | انتهاء مهلة Ollama | نعم (ضمن `max_retries`) | إعادة مع backoff أو `Failed` عند استنفاد المحاولات |
| `tool_timeout` | انتهاء مهلة الأداة | نعم (ضمن `max_retries`) | إعادة مع backoff أو `Failed` |
| `execution_error` | خطأ تشغيل غير متوقع | نعم (ضمن `max_retries`) | إعادة مع backoff أو `Failed` |
| `budget_exceeded` | تجاوز التوكنز/التكرار/المدة | **لا (Terminal)** | `Failed` فوراً + حفظ المخرجات الجزئية |
| `agent_inactive` | الوكيل ليس `Active` | **لا (Terminal)** | `Failed` فوراً + حدث تدقيق |
| `cancelled` | إلغاء بطلب المشغّل | **لا (Terminal)** | `Cancelled` فوراً |

### 2.4 منع تكرار الآثار الجانبية الخارجية (`External Side-Effect Idempotency`)
- **توضيح جوهري:** رموز الحاجز (`Fencing Tokens`) وحدها **لا تضمن** `Exactly-Once Execution` للعمليات الخارجية التي بدأت فعلاً قبل فقدان الإيجار؛ لذا تُطبّق 4 طبقات حماية متدرجة:
  1. **حماية معاملات قاعدة البيانات:** `SKIP LOCKED` + تحديثات مشروطة بـ `lease_token` و `lease_generation`.
  2. **التحقق من الحاجز قبل الأداة:** فحص `renew_lease` قبل بدء أي أداة خارجية.
  3. **مفتاح التكرار الآمن (`Idempotency Key`):** توليد مفتاح ثابت لكل إجراء منطقي `idempotency_key = f"{task.id}:{step_index}:{action_name}"` وتخزينه في سجل `external_action_ledger` (أو `AuditEvent.details`) قبل الإرسال:
     - **الأدوات وكتابة الملفات:** كتابة ذرية إلى ملف مؤقت ثم استبداله، مع التحقق من بصمة المحتوى (`sha256`).
     - **المخرجات (`ProjectArtifact`):** التحقق من عدم وجود سجل سابق بنفس `idempotency_key` قبل الإدراج.
     - **واجهات API الخارجية والإشعارات:** إرسال ترويسة `Idempotency-Key` للمزودين الداعمين لها.
  4. **العمليات غير القابلة للتكرار الآمن (مزودون لا يدعمون `Idempotency-Key`):** قبل التنفيذ، يُسجل حالة `pending_external` في سجل الإجراءات؛ وإذا فُقد الإيجار أثناء التنفيذ، تُوسم المهمة عند الاستعادة بـ `needs_reconciliation` ولا يُعاد إرسال الإجراء أعمى، بل يتطلب فحصاً/تسوية.

### 2.5 فرض دورة حياة الوكيل والذاكرة والمصادقة (ملخص الحوكمة)
- **دورة حياة الوكيل:** اشتراط `agent.lifecycle_status == "Active"` في `enqueue_task`, `delegate_task`, `execute_task` (الاختبار الآمن عبر `test_agent_safe` فقط).
- **الذاكرة في وقت التشغيل:** حقن الذكريات المصرح بها (`Agent`, `Team`, `Organization`, `KnowledgeBase`) بحد أقصى 5 سجلات / 1500 حرف مع وسم الثقة والمصدر وتسجيل `memory.runtime_retrieved`.
- **المصادقة والجلسات:** `hashlib.pbkdf2_hmac("sha256", ..., 600_000)` + salt عشوائي 16 بايت، قفل الحساب بعد 5 محاولات فاشلة (`failed_login_attempts`, `locked_until`), `secrets.token_urlsafe(32)` مخزن كـ `SHA-256` في `user_sessions`، حماية `bootstrap` بـ `users == 0` + `BOOTSTRAP_SECRET`، وفصل تام بين `User` البشري و `Agent`.

---

## 3. العزل الصارم لقاعدة بيانات الاختبارات (`Test Database Hard Isolation`)
- **اسم القاعدة الإلزامي:** `factory_os_test` حصراً (لا يُكتفى بـ `endswith("_test")`).
- **متغير البيئة المستقل:** `TEST_DATABASE_URL` فقط؛ **يُمنع منعاً باتاً** الرجوع إلى `DATABASE_URL` كخيار احتياطي.
- **بيانات الاعتماد والصلاحيات:** مستخدم اختباري مخصص (`factory_os_tester`) يملك صلاحيات على `factory_os_test` فقط وليس لديه أي صلاحيات على `factory_os`.
- **إنشاء المحرك المستقل والتحقق الصارم في `tests/conftest.py`:**
  - إنشاء `test_engine` و `TestSessionLocal` مستقلين وتمريرهما عبر `app.dependency_overrides[get_db]`.
  - فحص أمان إلزامي قبل أي اختبار تكامل:
    1. التأكد من وجود `TEST_DATABASE_URL`.
    2. التأكد من أن `url.database == "factory_os_test"` (ورفض `factory_os` فوراً بـ `RuntimeError`).
    3. التحقق من الخادم/البيئة (`localhost`/`127.0.0.1` أو `CI=true`).
  - استخدام مجلد عمل مؤقت (`tmp_path`) لا يمس `./workspaces`، وتطبيق `alembic upgrade head` على `factory_os_test`، وتنظيف الجداول بعد كل اختبار.

---

## 4. خطة النسخ الاحتياطي والتحقق من الاستعادة والتراجع (`Backup & Restore Verification`)
`pg_restore --list` وحده غير كافٍ لإثبات القابلية للاستعادة؛ لذا يُعتمد البروتوكول التالي قبل ترحيل `0008` (دون تنفيذه في Gate 1):
1. **إنشاء نسخة احتياطية:** `pg_dump -Fc -d factory_os -f backup_pre_0008.dump`.
2. **التحقق من قابلية القراءة:** `pg_restore --list backup_pre_0008.dump`.
3. **الاستعادة في قاعدة مؤقتة معزولة:** إنشاء `factory_os_restore_verify` واستعادة الأرشيف إليها عبر `pg_restore -d factory_os_restore_verify backup_pre_0008.dump`.
4. **التحقق من المخطط والصفوف:** مقارنة عدد الجداول (41 جدولاً) وعدد الصفوف في الجداول الحرجة (`agents`, `tasks`, `audit_events`, `memories`) مع القاعدة الأصلية.
5. **اختبار توافق التطبيق:** تشغيل استعلام `/health` للقراءة فقط ضد القاعدة المستعادة، ثم حذف `factory_os_restore_verify` بعد التوثيق.
6. **اختبار الترحيل:** تشغيل `alembic upgrade head` و `downgrade` على `factory_os_test` أولاً.
7. **استعادة التطوير والتراجع من الترحيل الجزئي:** إيقاف `uvicorn` و `worker`، إسقاط/استعادة `factory_os` من `backup_pre_0008.dump`، وإرجاع الشيفرة إلى commit `aec7c15`، ثم التحقق من `/health` قبل إعادة التشغيل.
