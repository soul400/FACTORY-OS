# FACTORY OS — B6.5 Controlled Digital Employee Lifecycle Acceptance Report

- **Branch:** `antigravity/b6-5-employee-lifecycle`
- **Baseline:** `origin/master @ 13632a836ac09909fa0abf36aa18fec23ce4374f`
- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab (`127.0.0.1:55432`, `factory_os_test`, `factory_os_tester` with `NOCREATEDB`).

## 1. Implemented Capabilities (WP1–WP3)
- **WP1 (`infrastructure/database/models.py`, `0021_b6_5_employee_lifecycle.py`):**
  - Added `EmployeeLifecycleActivation`, `EmployeeLifecycleEvent`, and `PlacementAgreement.suspended_at` / `completed_at`.
  - Added immutable triggers on `employee_lifecycle_activations` and `employee_lifecycle_events`.
  - Extended `placement_agreement_guard()` to require an independent `Approved` `employee_lifecycle_activations` row (`approved_by <> requested_by`) before `runtime_activation_authorized` can become `TRUE`, and to block reopening `Completed` or `Revoked` agreements.
  - Preserved `0011_workforce_foundry.py` and `foundry_task_guard()` untouched.
- **WP2 (`core/placement/lifecycle.py`, `core/agents/runtime.py`):**
  - Implemented `activate_placement()`, `suspend_placement()`, `reactivate_placement()`, `complete_placement()` (fails atomically if `CompanyAssignment` or `PlacementRequest` is missing/mismatched), and `check_runtime_authorized()`.
  - Integrated `PlacementAgreement` runtime authorization check into `core/agents/runtime.py` (`execute_task`) to deny execution if `status != "Active"` or `runtime_activation_authorized` is `False`.
- **WP3 (`apps/api/routers/placement_v1.py`, `tests/integration/test_lifecycle_b65.py`):**
  - Removed client-supplied `requested_by` from `LifecycleApprovalIn`; derived `requested_by` from the persisted `PlacementRequest` record.
  - Added authenticated lifecycle endpoints (`/agreements/{id}/activate`, `/suspend`, `/reactivate`, `/complete`).

## 2. Test & Build Results
- **B6.5 + B6.4 Focused Suites (`pytest tests/integration/test_lifecycle_b65.py tests/integration/test_placement.py -q`):** **8 passed, 0 failed, 0 skipped, 3 warnings in 53.25s**.
- **Full Unified Pytest Suite (`pytest -q`):** **195 passed, 6 failed, 0 skipped, 26 warnings in 813.09s (0:13:33)**.
  - **6 Known Migration Snapshot/Head Expectations:** `test_0008` (expects `0020` instead of `0021`), and `test_coordination`, `test_governance_registry`, `test_recruitment`, `test_talent`, `test_workforce_academy` (`snapshot()` helpers do not yet exclude `employee_lifecycle_activations` and `employee_lifecycle_events`).
- **Frontend (`apps/web`):** `npx tsc --noEmit` and `npm run build` **PASSED** (19 static routes built in 33s).
- **Production Blocker:** Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains **OPEN**.

## 3. Acceptance Recommendation
- **APPROVED FOR DEVELOPMENT REVIEW** (Stop here for owner review before any merge, deployment, or B6.6 work).
