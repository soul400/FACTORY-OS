# FACTORY OS — B6.3.1 Acceptance Closure Report

- **Branch:** `codex/b6-3-1-placement-hardening`
- **Baseline:** `68db978b91b8667d7819be5ff4fb10cead8f0a71`
- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab (`127.0.0.1:55432`, `factory_os_test`, `factory_os_tester` with `NOCREATEDB`).

## Requirements Matrix (PASS / FAIL / DEFERRED)

| # | Requirement | Status | Evidence |
|---|---|---|---|
| 1 | Role-based auth & company membership on read/write endpoints | **PASS** | `apps/api/routers/placement_v1.py` (`_require_actor`, `_require_company_role`); `tests/integration/test_placement.py::test_b63_1_authenticated_http_rbac_and_cross_company` (real `/api/v1/auth/login`, `/api/v1/auth/me`, 200/403). |
| 2 | `verify_recruitment()` DB validation | **PASS** | `core/placement/service.py` (`verify_recruitment` enforces `unit_id`, `company_id`, `expires > now()`, non-superseded, `kind == 'Recommend'`, non-null `a.run`, `talent_matches`, and `talent_profiles.revision_id`). |
| 3 | Real B6.2 -> B6.3 positive E2E test | **PASS** | `tests/integration/test_placement.py::test_b63_1_positive_real_b62_to_placement_e2e` (`prepared` + `complete` + `Recommend` -> `request_placement()` -> `authorize_placement()` -> `revoke_placement()`). |
| 4 | `Draft` preservation & `CompanyAssignment` linkage | **DEFERRED** | `PlacementAgreement.runtime_activation_authorized` remains `False` (`Draft` preserved). `CompanyAssignment` auto-linkage is explicitly deferred because `company_assignments` requires `(agent_id, version_id)` from `agent_versions` (`fk_company_assignment_version`). |
| 5 | Cross-company disclosure prevention | **PASS** | `apps/api/routers/placement_v1.py` (`get_availability` anonymizes busy windows without exposing `company_id`). |
| 6 | Employee-scoped locking & financial precision | **PASS** | `pg_advisory_xact_lock(hashtext(:emp_id))`, `Numeric(14, 2)` / `Decimal` (`0018_b6_3_1_placement_hardening.py`). |
| 7 | Complete unified pytest suite | **PASS** | `pytest -q`: **199 passed, 0 failed, 0 skipped, 30 warnings in 768.71s (0:12:48)**. |
| 8 | Remaining negative-case coverage gaps | **DOCUMENTED** | HTTP self-approval rejection is tested at service layer (`authorize_placement`), not via a dedicated HTTP endpoint test; expired/superseded/revision-mismatched recruitment cases are enforced in `verify_recruitment()` but not individually exercised in `test_placement.py`. |
| 9 | Production blocker | **OPEN** | Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains open. |

## Final Decision

- **APPROVED FOR DEVELOPMENT REVIEW** (No merge, production deployment, or B6.4 work started).
