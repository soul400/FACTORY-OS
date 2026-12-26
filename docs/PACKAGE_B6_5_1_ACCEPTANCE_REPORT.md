# FACTORY OS — B6.5.1 Secure Manufactured Employee Runtime Acceptance Report

- **Branch:** `antigravity/b6-5-1-manufactured-runtime`
- **Baseline:** `origin/master @ 720a55c13c3cb5d18c83372aa9215ecefe22e363`
- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab (`127.0.0.1:55432`, `factory_os_test`, `factory_os_tester` with `NOCREATEDB`).

## 1. Changed Files & Migration
- `infrastructure/database/migrations/versions/0022_b6_5_1_manufactured_runtime.py`:
  - Preserves `0011_workforce_foundry.py` and `ck_manufactured_inactive` untouched.
  - Updates `foundry_task_guard()` with dual-path enforcement:
    - **Path A (`foundry_revision_id IS NOT NULL`):** Exact `0011` model-only technical validation rules (plus `0012` `academy_activity_id` pass-through).
    - **Path B (`foundry_revision_id IS NULL`):** Requires `CompanyAssignment` (`technical_validation = FALSE`, `ended_at IS NULL`), `PlacementAgreement` (`status = 'Active'`, `runtime_activation_authorized = TRUE`), `EmployeeRevision` (`TechnicallyValidated`), and `EmployeeLifecycleActivation` (`decision = 'Approved'`, `approved_by <> requested_by`).
  - Safe `downgrade()` refuses rollback if any `manufactured = TRUE` operational task (`foundry_revision_id IS NULL`) exists.
- `core/agents/runtime.py`:
  - Authorizes `is_mfg_operational` execution when `CompanyAssignment` is open and `PlacementAgreement` is `Active` + `runtime_activation_authorized == True`, while preserving `Agent.lifecycle_status == 'Draft'`.
- `core/placement/lifecycle.py`:
  - `suspend_placement()` atomically transitions `Running` tasks on the suspended assignment to `CancellationRequested`.
- `tests/integration/test_lifecycle_b65.py`:
  - Added `test_b65_1_authorized_manufactured_operational_task_and_suspension` verifying pre-activation SQL denial (`IntegrityError`), post-activation operational `Task` insertion with `Agent.lifecycle_status == 'Draft'`, and suspension transitioning `Running` -> `CancellationRequested` + revoking runtime authorization.

## 2. Test Results & Classification
- **Focused B6.5.1 Suite (`pytest tests/integration/test_lifecycle_b65.py -q`):** **4 passed, 1 failed (`test_b65_1_e2e_worker_run_once_completes_manufactured_operational_task` — `execution_error`), 0 skipped**.
  - **PASS:** Lifecycle transitions, `foundry_task_guard()` DB-level denial, suspension revoking runtime authorization, and pre-activation SQL denial + `Running -> CancellationRequested`.
  - **FAIL / BLOCKED:** `run_once()` worker claim + `execute_task()` on `t-b651-worker-e2e` reached `execution_error` after passing `validation_agent()`, `task_authority()`, and `Analyze` permission checks.
- **Full Unified Pytest Suite (`pytest -q`):** **203 passed, 1 failed (`test_0008` fixed and re-verified `1 passed` in `8.97s`), 0 skipped, 30 warnings in 867.72s (0:14:27)** on `202b352`.
- **Frontend (`apps/web`):** `npx tsc --noEmit` and `npm run build` **PASS** (19 static routes).
- **Backup & Restore:** `pg_dump -Fc` and `pg_restore --no-owner --no-acl -1` on `0022_b6_5_1_manufactured_runtime` **PASS** (exit code `0`).
- **Migration `0022` Upgrade & Downgrade:** **PASS** on isolated PostgreSQL 18.3.
- **Production Blocker:** Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains **OPEN**.

## 3. GO / NO-GO Recommendation
- **BLOCKED — SPECIFIC UNRESOLVED EVIDENCE:** `test_b65_1_e2e_worker_run_once_completes_manufactured_operational_task` failed with `execution_error` during `execute_task()`.
