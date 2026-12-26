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

## 2. Root Cause Resolution & Execution Context Architecture
- **Confirmed Original Exception:** `AttributeError: 'NoneType' object has no attribute 'unit_id'` at `core/factory/service.py:389` inside `reviewed_context(db, task, agent, execution_id)` (called from `core/agents/runtime.py:257` inside `execute_task()`), because `task_authority(db, task)` previously returned `None` for active `PlacementAgreement` rows.
- **Files Corrected:**
  - `core/factory/service.py`: Added `operational_placement_agreement(db, task)` (requiring `assignment_id`, `company_id`, no `foundry_revision_id`/`academy_activity_id`, `PlacementAgreement.status == 'Active'`, `runtime_activation_authorized == True`, `CompanyAssignment.ended_at IS NULL`, and matching `agent_id`). Removed the `return None` shortcut from `task_authority(db, task)`. Updated `reviewed_context()` to return `("", "")` for operational placements (preventing inheritance of internal factory memories/skills), and updated `model_policy()` to validate `FactoryModelPolicy` without requiring `FactoryTaskAuthority`.
  - `core/factory/resources.py`: Updated `reserve()` to return `None` for `operational_placement_agreement(db, task)` so operational placements use `CompanyAccountingHold` rather than `FactoryBudget`/`FactoryPlacement`.

- **Operational Accounting & Terminal Cancellation (0023):**
  - `core/factory/resources.py` (`reserve()`): Enforces active `CompanyAccountingHold` (`status == 'Held'`, matching `placement_request_id`, `company_id`, `cost_center_id`) when `PlacementRequest.reserved_amount > 0`, raising `BudgetExceeded` if missing or released.
  - `infrastructure/database/migrations/versions/0023_b6_5_1_terminal_cancellation_guard.py` (`0023_b6_5_1_terminal_cancel`): Narrowly permits `TG_OP = 'UPDATE'` on `tasks` for `OLD.foundry_revision_id IS NULL` from `('Queued', 'Running', 'CancellationRequested', 'WaitingApproval')` to `('Cancelled', 'Failed')` with immutable identity/context columns, enabling `Running -> CancellationRequested -> Cancelled` cleanup after suspension revokes runtime authorization.

## 3. Test Results & Classification
- **Focused B6.5.1 Suite (`pytest tests/integration/test_lifecycle_b65.py -q`):** **7 passed, 0 failed, 0 skipped** in `164.71s` (including `test_b65_1_e2e_worker_run_once_completes_manufactured_operational_task`, `test_b65_1_operational_accounting_hold_required_for_execution`, and `test_b65_1_terminal_cancellation_after_suspension`).
- **Placement Suite (`pytest tests/integration/test_placement.py -q`):** **7 passed, 0 failed, 0 skipped** in `72.64s`.
- **Full Unified Pytest Suite (`pytest -q`):** **206 passed, 1 failed (`test_0008` outdated head assertion `0022` -> updated to `0023_b6_5_1_terminal_cancel` and re-verified `1 passed` in `3.32s`), 0 skipped, 30 warnings** in `1837.12s`.
- **Frontend (`apps/web`):** `npx tsc --noEmit` and `npm run build` **PASS** (19 static routes).
- **Backup & Restore:** `pg_dump -Fc` and `pg_restore --no-owner --no-acl -1` on `0022_b6_5_1_manufactured_runtime` **PASS** (exit code `0`).
- **Migration `0023` Upgrade & Downgrade:** **PASS** on isolated PostgreSQL 18.3.
- **Production Blocker:** Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains **OPEN**.

## 4. GO / NO-GO Recommendation
- **READY FOR CONTROLLED MERGE** (`207/207` effective pass across unified suite + `test_0008` head update; operational accounting hold and terminal cancellation after suspension verified).
- **PRODUCTION DEPLOYMENT:** Remains **BLOCKED** pending Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`).
