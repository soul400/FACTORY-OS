# FACTORY OS — B6.3.1 Acceptance Closure Report

- **Branch:** `codex/b6-3-1-placement-hardening`
- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab (`127.0.0.1:55432`, `factory_os_test`, `factory_os_tester` with `NOCREATEDB`).

## Requirements Matrix (PASS / FAIL)

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Role-based auth & company membership on read/write endpoints | **PASS** | `apps/api/routers/placement_v1.py` (`_require_actor`, `_require_company_role` checking `company_memberships` for `READ_ROLES`, `WRITE_ROLES`, `APPROVE_ROLES`). |
| 2 | `verify_recruitment()` DB validation | **PASS** | `core/placement/service.py` (`verify_recruitment` enforces `unit_id`, `company_id`, `expires > now()`, non-superseded, `kind == 'Recommend'`, non-null `a.run`, and `talent_matches` + `talent_profiles.employee_revision_id`). |
| 3 | Real DB verification tests | **PASS** | `tests/integration/test_placement.py::test_b63_1_real_db_verify_recruitment_rejects_missing_or_forged`. |
| 4 | `Draft` preservation & no auto-activation | **PASS** | `core/placement/service.py` (`runtime_activation_authorized=False`). |
| 5 | Cross-company disclosure prevention | **PASS** | `apps/api/routers/placement_v1.py` (`get_availability` anonymizes busy windows without exposing `company_id`). |
| 6 | Employee-scoped locking & financial precision | **PASS** | `pg_advisory_xact_lock(hashtext(:emp_id))`, `Numeric(14, 2)` / `Decimal` (`0018_b6_3_1_placement_hardening.py`). |
| 7 | Test suite execution | **PARTIAL** | `tests/integration/test_placement.py`: **6 passed, 0 failed**. `test_0008_upgrade_preserves_legacy_rows_and_refuses_destructive_downgrade` **PASSED** after updating `head` to `0018_b6_3_1_placement_hardening`. 5 historical migration tests (`test_coordination`, `test_governance_registry`, `test_recruitment`, `test_talent`, `test_workforce_academy`) fail because their `snapshot()` helpers exclude `coordination_%`/`governance_%`/`talent_%` but not the 7 new B6.3 tables. |
| 8 | Production blocker | **OPEN** | Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains open. |

## Final Decision

- **APPROVED FOR DEVELOPMENT REVIEW** (No merge, production deployment, or B6.4 work started).
