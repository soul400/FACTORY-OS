# B5.1 — Operational acceptance of isolated development

**APPROVED WITH CONDITIONS** for review on Windows. No promotion, merge, activation, employment, knowledge export or subsequent package is authorized. Independent Windows-profile recovery remains open under Package A and blocks production.

Base dd88cd264a6788cad75b8c86cfc7d4cbca4cb8ac on codex/workforce-management-coordination. Implementation 285c326db39973b5b0d11d8993ca305a25999b82. The delivery commit is its direct child on codex/engineering-gap-closure containing these seven reports. Resolve its immutable ID with `git log -1 --diff-filter=A --format=%H -- docs/PACKAGE_B5_1_ACCEPTANCE_REPORT.md`.

## Evidence

Each database lab used a separate PostgreSQL 18 cluster on a dedicated loopback port, with synthetic factory_os_test and a restricted test login. The original database and legacy approvals were outside the exercise. No Windows account was created.

| Run | Result |
|---|---|
| base | 142 passed, 18 warnings, 785.09 s. Matched the earlier 140 plus two cases by class and name |
| suite1 | 158 passed, 22 warnings, 864.19 s. All 142 baseline identities retained |
| focus2 | 14 passed, 7 warnings, 35.07 s. Twelve overlap suite1. Two additional cases cover withdrawal of a review grant during a request and exact job and blueprint binding without scope adoption |
| Combined final JUnit identities | 160 distinct passing tests, 18 new. The two last tests were added after suite collection. No single 160-case run |

The initial focused run had 16 passes and three failures. The interruption listener missed the Alembic connection. A class-level SQLAlchemy listener now observes the migration and verifies transactional rollback against the old snapshot. Shared test clients also caused two unauthorized responses. Fixture isolation fixed the contamination and the affected order passed again. The first benchmark attempted a restricted server directory query. The launcher verified the directory separately and matched the port with the postmaster file without elevating the application role.

## Gate observations

- The migration tests cover the synthetic 0013 to 0014 transition, preservation, interruption and downgrade guards. The registry checks cover scope, immutable revisions, review separation, validity, equivalence and exact pins. Legacy evidence alone no longer counts as mapped team coverage. The reviewed fixture gains coverage and withdrawal removes it.
- Existing company and department boundaries, Academy history, budget enforcement, Draft employment restrictions, approval checks and non-dispatching coordination plans remained under regression. Classification gives no transfer capability. See the [governance matrix](PACKAGE_B5_1_GOVERNANCE_MATRIX.md) for boundaries. Independent evaluation stayed disabled.
- Offline frozen dependencies and the production Next build passed with type checks and 18 routes. Playwright used loopback ports 3016 and 8016. In both English LTR and Arabic RTL an author created and submitted a framework, a peer rejected it, the author revised and resubmitted, and the peer approved and revoked. An observer had read-only access. No page errors. Task, agent, assignment, reservation and model-use counts stayed unchanged during these actions. Two screenshots retained locally. Other record types did not receive complete browser walkthroughs.
- Nine actual local qwen2.5:3b calls covered eight Academy evidence operations and one certification operation. Outcomes included Qualified and AssessmentFailed. Manufactured agents remained Draft. Ledger reconciliation passed.
- A real Windows worker was terminated at generation 2 after a completed approved file effect and reservation of 1289, before inference. After 32 seconds /live returned 200 and /health 503. Natural lease expiry allowed generation 3 to recover. Accounted execution was 13.1598427 seconds. File digest and modification time stayed unchanged with one recovery audit, one effect and one evidence record. Termination during active inference remains untested.
- A consistent exported snapshot and custom pg_dump archive were restored with pg_restore into another empty lab database in one transaction without owners or ACLs. Counts and sorted row fingerprints matched for 81 tables and 362 rows. Schema comparisons including normalized enum casts matched 1,029 constraints, 45 noninternal triggers and 31 functions. This does not establish role, NTFS or profile recovery.

## Capacity and conditions

The [baseline](PACKAGE_B5_1_PERFORMANCE_BASELINE.md) records Windows hardware, timings and query plans. Board statements fell from 251 to 11 and unit reads from 579 to 5 in the measured fixture. The largest fixture had 30 companies, 500 synthetic legacy agents with assignments, 10,000 queued tasks and 100,000 extra audit events. Four worker threads with a deterministic adapter completed 100 tasks including warmup per load run, leaving 9,900 queued. No safe sustained production rate or parallel inference capacity was established.

Before capacity approval, agree on service objectives, repeat sustained mixed-tenant measurements, inspect fairness, bound internal history reads and sample device peaks during real inference. Before B6, review the [future contracts](PACKAGE_B5_1_FUTURE_RESOURCE_CONTRACTS.md), retain explicit mapping and default denial, and obtain separate authorization. See [audit](PACKAGE_B5_1_ENGINEERING_AUDIT.md), [implementation](PACKAGE_B5_1_IMPLEMENTATION.md) and [registry](PACKAGE_B5_1_COMPETENCY_REGISTRY.md).

## Shutdown and local cleanup inventory

All eleven cluster control files reported shut down. No matching lab processes, listeners on 3016 or 8016, or initialization secret files remained at inspection. Lab directories total 1,202,355,001 logical bytes excluding dependency stores, web build and source. No automatic deletion.

Candidates for later review only, after evidence retention approval

- Worktree .venv/b51- directories with suffixes base, before1, before2, after1, loadbefore, loadafter, loadplan, focus1, focus2, suite1 and ops1. Preserve the local archive, browser evidence, timing data, logs and XML until review.
- Generated apps/web/.next and isolated dependency folders if no further local retesting is required.
- Parent ignored virtual environment helpers b51base.py, b51bench.py, b51edit.py, b51extra.py, b51lab.py, b51planlab.py and b51plans.py. Keep the registered worktree and earlier labs separate.
