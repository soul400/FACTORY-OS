# FACTORY OS — B6.3.1 Acceptance Closure Report

- **Branch:** `codex/b6-3-1-placement-hardening`
- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab (`127.0.0.1:55432`, `factory_os_test`, `factory_os_tester` with `NOCREATEDB`).

## Requirements Matrix (PASS / FAIL)

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Role-based auth & company membership on read/write endpoints | **PASS** | `apps/api/routers/placement_v1.py` (`_require_actor`, `_require_company_role` checking `company_memberships` for `READ_ROLES`, `WRITE_ROLES`, `APPROVE_ROLES`). |
| 2 | `verify_recruitment()` DB validation | **PASS** | `core/placement/service.py` (`verify_recruitment` enforces `unit_id`, `company_id`, `expires > now()`, non-superseded, `kind == 'Recommend'`, non-null `a.run`, and `talent_matches` + `talent_profiles.employee_revision_id`). |
| 3 | Real DB verification tests | **PASS** | `tests/integration/test_placement.py::test_b63_1_real_db_verify_recruitment_rejects_missing_or_forged`. |
| 4 | `Draft` preservation & `CompanyAssignment` linkage | **PARTIAL (Deferred)** | `PlacementAgreement.runtime_activation_authorized` remains `False` (`Draft` preserved). `CompanyAssignment` auto-linkage is explicitly deferred because `company_assignments` requires `(agent_id, version_id)` from `agent_versions` (`fk_company_assignment_version`). |
| 5 | Cross-company disclosure prevention | **PASS** | `apps/api/routers/placement_v1.py` (`get_availability` anonymizes busy windows without exposing `company_id`). |
| 6 | Employee-scoped locking & financial precision | **PASS** | `pg_advisory_xact_lock(hashtext(:emp_id))`, `Numeric(14, 2)` / `Decimal` (`0018_b6_3_1_placement_hardening.py`). |
| 7 | Test suite execution | **PASS** | `tests/integration/test_placement.py`: **6 passed, 0 failed**. All 6 historical migration tests (`test_0008`, `test_coordination`, `test_governance_registry`, `test_recruitment`, `test_talent`, `test_workforce_academy`) **PASSED** (`5 passed, 0 failed` in `46.84s` after explicitly scoping out only the 7 new B6.3 tables in `snapshot()`, plus `test_0008` passing against `0018_b6_3_1_placement_hardening`). |
| 8 | Production blocker | **OPEN** | Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains open. |

## Final Decision

- **APPROVED FOR DEVELOPMENT REVIEW** (No merge, production deployment, or B6.4 work started).
