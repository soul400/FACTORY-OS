# B6.6 controlled employee mobility

Development branch `antigravity/b6-6-employee-mobility` started at fetched commit `5b0058abf0b274ca771ab024a3a5fd61ddda75bc`. The exact tested commit is `c629248a8543be58f9bb60bd37d5469233e014cf`. The report is committed separately.

## Authorization and evidence

- `core/mobility/service.py` implements `bind_position` and `evaluate_qualification_gaps`. A human with factory recruitment recommendation rights and receiving company manager or owner membership binds an organization-scoped department and position to an approved factory blueprint. Team and department relationships must agree. Only the current binding is selectable. Rebinding invalidates previous approvals for future execution. Existing unbound requests cannot execute. Return remains available.
- `apps/api/routers/mobility_v1.py` exposes `POST /api/v1/mobility/bindings` to provision a position. Supply company_id, department_id, position_id, factory unit_id, blueprint and the professional criteria, programs, specialization and exclusions. Company options project the binding ID, department, position title and bilingual job titles. The qualification endpoint checks the source assignment and both memberships.
- `apps/api/routers/recruitment.py` supplies freeze and assess. The latter calls talent.evidence and governance matching.evaluate. They check current published evidence, technical state, mandatory levels, program certificates, specialization and approved equivalences through Catalog. Academy batch checks account for valid_until, suspension, revocation and gaps. The request, approvals, execution and extension re-evaluate evidence.
- `core/placement/service.py` checks recruitment ownership, shortlist, frozen requirements and recruitment.recheck for original hiring. The destination placement instead references the independently approved mobility request. The database enforces a single authority per placement.
- `core/placement/lifecycle.py` and `core/agents/runtime.py` gate activation and execution. Execution keeps the manufactured agent in Draft. `return_secondment` cancels queued work, requests cancellation for running tasks, closes the destination assignment, releases holds and capacity, and leaves the source suspended for independent reactivation. It does not require a valid certificate.
- `apps/web/src/app/mobility/page.tsx`, `AuthGate.tsx` and `AppShell.tsx` provide the bilingual operator workflow. Binding administration uses the protected API. The form lists provisioned positions and jobs.

## Verification

Windows, PostgreSQL 18.3, Python 3.14.11. Separate loopback clusters used only `factory_os_test` and its restricted role. Port 55433 served the final full regression suite. Port 55432 served the final focused suite and browser tests. Test fixtures use the project's deterministic model adapter. These results do not verify production model connectivity.

| Check | Observed result |
| --- | --- |
| `pytest tests/integration/test_mobility_b66.py -q` | 14 passed in 215.03 s |
| `pytest -q` | 221 passed, 0 failed, 0 skipped, 33 warnings in 1265.37 s |
| `npx tsc --noEmit` in apps/web | Exit 0 |
| `npm run build` in apps/web | Exit 0, 20 static pages |
| `pytest tests/integration/browser_mobility.py -q --tb=short --disable-warnings` | 2 passed in 40.09 s |
| Alembic | Single head `0026_position_requirements`. Upgrade, empty-binding downgrade to `0025_b6_6_extension_gov`, re-upgrade, retained organization, immutable binding and refusal to discard populated audit history verified. |

The earlier full run had 215 passes and six failures from the previous migration head and schema assertions. The updated checks require head 0026 and explicitly expect an empty mobility_bindings table alongside every prior snapshot row.

The focused suite uses Foundry, Academy and published talent fixtures. `test_unrelated_program_and_insufficient_level` exercises a different approved program and an L1 competency against L5. `test_stale_evidence_and_duplicate_protection` races concurrent requests, rejects forged scope and recruitment reuse, enforces separate reviewers, then suspends and revokes evidence before execution. `test_expiry_blocks_extension_but_allows_return` advances the Academy clock past a persisted valid_until and verifies activation and extension denial, return and resource release. Worker tests check automatic expiration and task cancellation. `test_binding_migration_preservation_and_refusal` verifies the migration boundary.

The explicit browser gate uses Chromium, a Next production build configured with `NEXT_PUBLIC_API_URL=http://127.0.0.1:58566`, local Uvicorn and three authenticated users. It checks RTL and LTR, qualification, submission, both approvals, execution, extension request and decisions, return and history. Run separately on a disposable guarded test database with ports 3000 and 58566 available.

## Delivery boundary

**READY FOR CONTROLLED DEVELOPMENT MERGE**. No production deployment, recovery sign-off or business acceptance is implied. The original tracked TypeScript cache change is excluded.
