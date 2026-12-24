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

## 2. Test Results (B6.4.2 Migration Regression Closure)
- **4 Previously Failing Migration Tests (`pytest ... -q`):** **4 passed, 0 failed, 0 skipped, 15 warnings in 19.08s** (after updating `test_company_migration.py` `head` to `0020_b6_4_1_agreement_hardening` and excluding only the new nullable `company_assignments.placement_agreement_id` column in `test_0009`, `test_0016`, and `test_talent` `snapshot()` helpers).
- **Full Unified Pytest Suite (`pytest -q`):** **199 passed, 0 failed, 0 skipped, 30 warnings in 897.12s (0:14:57)**.
- **Frontend (`apps/web`):** `npx tsc --noEmit` and `npm run build` **PASSED** (19 static routes built in 45s).
- **Production Blocker:** Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains **OPEN**.

## 3. Final Data Integrity SQL Verification (Isolated PostgreSQL 18.3)
- `SELECT count(*) AS total_assignments, count(placement_agreement_id) AS linked_assignments, count(*) FILTER (WHERE placement_agreement_id IS NULL) AS legacy_null_assignments FROM company_assignments;` -> `0 | 0 | 0` (clean post-test state).
- `SELECT count(*) AS mismatched_or_orphaned FROM company_assignments ca LEFT JOIN placement_agreements pa ON pa.id = ca.placement_agreement_id WHERE ca.placement_agreement_id IS NOT NULL AND (pa.id IS NULL OR pa.assignment_id <> ca.id OR pa.company_id <> ca.company_id);` -> `0`.
- **Tested Invariants (Merge Authorization Gate — `7 passed, 0 failed, 0 skipped` in `41.63s`):**
  - `test_b64_merge_gate_sql_guards_concurrent_approval_and_historical_null`:
    - Historical `CompanyAssignment` without `PlacementAgreement` retains `placement_agreement_id IS NULL`.
    - Concurrent `authorize_placement()` calls via `ThreadPoolExecutor` on the same `PlacementRequest`: 1 succeeds (`ok`), 1 is rejected (`rejected`), zero duplicate agreements/assignments.
    - `placement_authorizations` `UPDATE`/`DELETE` rejected (`IntegrityError`).
    - `placement_agreements` `revoked_at` manipulation (`Active` with `revoked_at`, `Revoked` with `NULL` `revoked_at`, and `Revoked -> Active` reopening) rejected (`IntegrityError`).
    - `company_assignments` `role` mutation rejected (`IntegrityError`), `technical_validation=False`, `Draft` preserved, atomic revocation sets `ended_at IS NOT NULL`.
  - Full unified suite (`pytest -q`): **199 passed, 0 failed, 0 skipped, 30 warnings in 897.12s** (prior to adding the 7th test in `test_placement.py`, which passed `7/7` in `41.63s`).

## 3. Acceptance Recommendation
- **APPROVED FOR DEVELOPMENT REVIEW** (Stop here; no merge, production deployment, or B6.5/B6.6 work).
