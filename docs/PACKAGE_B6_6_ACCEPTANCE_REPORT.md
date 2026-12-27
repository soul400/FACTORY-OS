# FACTORY OS — B6.6 Acceptance Report

- **Branch:** `antigravity/b6-6-employee-mobility`
- **Baseline:** `origin/master @ 30507c9b120cbf27c408021f11b59dbfc37dd851`
- **Alembic Head:** `0025_b6_6_extension_gov`
- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab (`127.0.0.1:55432`, `factory_os_test`).

## 1. Requirement-to-Evidence Matrix
| Requirement | Implementation | Automated Test | Result |
| :--- | :--- | :--- | :--- |
| Permanent Transfer & Fresh Activation | `core/mobility/service.py` (`execute_mobility`) | `test_b66_permanent_transfer_e2e_isolation_and_fresh_activation` | **PASS** |
| Temporary Secondment, Extend & Return | `core/mobility/service.py` (`extend_secondment`, `return_secondment`) | `test_b66_temporary_secondment_extend_return_and_immutability` | **PASS** |
| Financial Reconciliation & Auto-Expiration | `core/mobility/service.py` (`_release_holds_and_reconcile_budget`, `process_expired_secondments`) | `test_b66_financial_reconciliation_and_automatic_expiration` | **PASS** |
| Authenticated HTTP RBAC & Isolation | `apps/api/routers/mobility_v1.py`, `apps/api/main.py` | `test_b66_authenticated_http_rbac_and_cross_company_isolation` | **PASS** |
| Worker Auto-Expiration & Runtime Temporal Guard | `apps/worker/runner.py` (`run_once`), `core/agents/runtime.py` (`_check_policy`) | `test_b66_worker_run_once_auto_expires_secondment_and_denies_runtime` | **PASS** |
| Runtime Active, Future & Expired Secondment Denial | `core/agents/runtime.py` (`_check_policy`) | `test_b66_runtime_active_future_and_expired_secondment_denial` | **PASS** |
| Cross-Company `/options` Isolation (3 Companies) | `apps/api/routers/mobility_v1.py` (`mobility_options`) | `test_b66_options_cross_company_isolation_three_companies` | **PASS** |
| Controlled Extension & Missing Certificate Denial | `core/mobility/service.py` (`request_extension`, `decide_extension_source`, `decide_extension_destination`, `evaluate_qualification_gaps`), `0025_b6_6_extension_gov` | `test_b66_controlled_extension_and_missing_certificate_denial` | **PASS** |
| Qualification & Certificate Check | `core/mobility/service.py` (`evaluate_qualification_gaps`) | Covered in all B6.6 request flows | **PASS** |
| Destination Units & Certificate `valid_until` | `apps/api/routers/mobility_v1.py` (`factory_units`), `core/mobility/service.py` (`valid_until`) | `test_b66_certificate_valid_until_expired_and_extension_rejection` | **PASS** |
| Interactive Bilingual UI (AR/EN) | `apps/web/src/app/mobility/page.tsx`, `apps/web/src/lib/api.ts`, `apps/web/next.config.mjs`, `apps/api/routers/mobility_v1.py` (`/options`, `/extensions`) | `npx tsc --noEmit`, `npm run build`, Playwright authenticated E2E (`docs/evidence/b6-6/mobility_ar_rtl.png`, `docs/evidence/b6-6/mobility_en_ltr.png`) | **PASS** |

## 2. Verification Results
- **Focused B6.6 Suite (`pytest tests/integration/test_mobility_b66.py -q`):** **10 passed, 0 failed, 0 skipped** in `119.41s (0:01:59)`.
- **Full Unified Pytest Suite (`pytest -q`):** **217 passed, 0 failed, 0 skipped, 30 warnings** in `1126.79s (0:18:46)`.
- **Frontend (`apps/web`):** `npx tsc --noEmit` and `npm run build` **PASS** (20 static routes including `/mobility`).
- **Production Blocker:** Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains **OPEN**.

## 3. GO / NO-GO Classification
- **READY FOR CONTROLLED DEVELOPMENT MERGE**
- **PRODUCTION DEPLOYMENT:** Remains **BLOCKED** pending Package A independent recovery.
