# FACTORY OS — B6.4 Option A Development Acceptance Report

- **Branch:** `antigravity/b6-4-controlled-assignment`
- **Baseline:** `cd9bfab46199f40b671c235d7dd06aa25becce90`
- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab (`127.0.0.1:55432`, `factory_os_test`, `factory_os_tester` with `NOCREATEDB`).

## 1. Changed Files & Migration
- `infrastructure/database/models.py`: Added `CompanyAssignment.placement_agreement_id`.
- `infrastructure/database/migrations/versions/0019_b6_4_controlled_assignment.py`:
  - Preserves `0011_workforce_foundry.py` and `foundry_task_guard()` untouched.
  - Adds `placement_agreement_id` + unique partial index `uq_company_assignment_agreement`.
  - Updates `foundry_assignment_guard()` to permit `technical_validation=False` **only** when backed by an `Active` `PlacementAgreement`, `Approved` `PlacementRequest`, independent `PlacementAuthorization`, and `TechnicallyValidated` `EmployeeRevision`.
  - Adds `placement_authorization_guard()` and `placement_agreement_guard()` immutability triggers.
  - Safe `downgrade()` refuses if populated B6.4 placement assignments exist.
- `infrastructure/database/migrations/versions/0020_b6_4_1_agreement_hardening.py`:
  - Hardens `placement_agreement_guard()` to enforce `revoked_at IS NOT NULL` on `Revoked` agreements and `revoked_at IS NULL` on `Active` agreements.
- `core/placement/service.py`:
  - WP1: `authorize_placement(..., decision="Approved")` resolves `EmployeeRevision` -> `(agent_id, agent_version_id)`, creates `PlacementAgreement` and `CompanyAssignment` (`technical_validation=False`, `Draft` preserved), and binds `assignment_id`.
  - WP2: `revoke_placement()` atomically verifies `assignment.placement_agreement_id == agreement.id` and sets `CompanyAssignment.ended_at = utcnow()`.
- `tests/integration/test_placement.py`:
  - WP3: Verified B6.2 -> B6.4 `CompanyAssignment` creation, `technical_validation=False`, `Draft` preservation, SQL immutability (`UPDATE company_assignments SET role = 'Admin'` -> `IntegrityError`), and atomic revocation (`ended_at IS NOT NULL`).

## 2. Test Results
- **Full Placement Suite (`pytest tests/integration/test_placement.py -q`):** **6 passed, 0 failed, 0 skipped, 3 warnings in 9.91s**.
- **Full Unified Pytest Suite (`pytest -q`):** **195 passed, 4 failed, 0 skipped, 29 warnings in 633.39s (0:10:33)**.
  - **4 Known Migration Snapshot Failures:** `test_0009_upgrade_preserves_managed_assignment_task_and_memory` (new `company_assignments.placement_agreement_id` column), `test_0008_upgrade_preserves_legacy_rows_and_refuses_destructive_downgrade` (expects `0018` instead of `0020`), `test_0016_rollback_and_history`, and `test_talent_migration_and_interrupted_upgrade`.
- **Frontend (`apps/web`):** `npx tsc --noEmit` and `npm run build` **PASSED** (19 static routes built in 45s).
- **Production Blocker:** Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains **OPEN**.

## 3. Acceptance Recommendation
- **APPROVED FOR DEVELOPMENT REVIEW** (Stop here; no merge, production deployment, or B6.5/B6.6 work).
