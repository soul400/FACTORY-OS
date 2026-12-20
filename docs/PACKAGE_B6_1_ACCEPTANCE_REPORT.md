# B6.1 — Isolated Windows acceptance

**APPROVED WITH CONDITIONS** for development review only. No merge or live migration. B6.2 requires new authorization. Package A independent Windows-profile recovery remains open and blocks promotion.

Base 0edea0ffcc670247f8b21c054335e995562fb112. Initial implementation 99f23b3e0626cef2e0f28101e5b6838c409811aa. Final implementation e0ca6ef4d60a52953b57b8dfc753052c1bbd7a91. The delivery commit is its direct child adding the eight reports on codex/digital-talent-bank. Resolve with `git log -1 --diff-filter=A --format=%H -- docs/PACKAGE_B6_1_ACCEPTANCE_REPORT.md`.

## Test record

Tests used fresh local PostgreSQL 18 clusters with separate loopback ports, a restricted factory_os_tester role, synthetic factory_os_test databases and dedicated workspace roots. The launcher checked for absence of the original database. Previous labs were retained. A missing parent directory stopped the first launcher before initialization. It was created in the isolated worktree.

Run | Outcome
---|---
Baseline | 160 passed, 22 warnings in 272.20 seconds. Exact match to the union of prior 158 and 14 JUnit identities with 12 overlapping
Focused | Initial eight passed. Expanded ten passed in 56.33 seconds
First full | 169 passed, one failure in test_coordination.test_upgrade_and_rollback. The old 0012 comparison included three new empty talent tables only. Limited that historical comparison to the pre-existing tables. Separate 0015 coverage retained
Second full | 169 passed, one failure in the strengthened expiration assertion. The certificate timeline showed Stale while the Academy clock reported Expired. Removed the second clock comparison and reused the live status for both views
Final full | 170 passed, 0 failed, 0 skipped, 26 warnings in 957.17 seconds. JUnit contains all 160 baseline identities plus 10 distinct talent tests

Warnings include TestClient transport, asyncio policy and Alembic path separator deprecations. Do not add focused, operational or repeated results to the distinct pytest total. Historical package tests cover the runtime, isolation, resource controls, manufactured Draft state, Academy evidence, non-dispatching coordination and explicit registry equivalence.

## Behavior exercised

- tests/integration/test_talent.py covers no automatic publication, independent review, self-approval denial, rejection and revision, immutable history, simultaneous conflicting decisions and withdrawal of a reviewer grant during the request.
- Searches include Arabic and English, direct identifiers, empty scopes, paging bounds, approved exact competency and level, missing or withdrawn coverage, unrelated unit and reader denial, no raw configuration fields, no invented score, and unchanged operational counts. Two distinct programs on one employee were certified separately. Duplicate program evidence was rejected. Tests include expiration with an injected Academy clock, real synthetic revocation, technical suspension and supersession of a pending employee revision.
- Empty downgrade to 0014, interruption during DDL, unchanged full 0014 row snapshots, successful upgrade with no legacy adoption and rejection of populated downgrade passed. The historical B5.1 mapping tests still check explicit directed equivalence. B6.1 never infers portfolio equivalence.
- Offline frozen dependency installation, TypeScript no-emit check and Next production build (18 static pages) passed. Final Playwright run on trusted loopback 3016/8016 exercised EN LTR and AR RTL. Four sessions per language covered author, independent reviewer, reader and user without talent rights. Job library, creation, submission, rejection, revised draft, resubmission, publication, search and read-only detail were exercised. The unauthorized account had no talent tab. The last operations run also checked the issued certificate ID and Qualified state on the English profile. No page errors. Task, agent, company assignment, reservation and model-use counts were unchanged by these flows. Screenshots retained locally. Catalog description mutation and linked certification changes were exercised by API, not through every browser control.
- Windows operations runs used the existing local Ollama qwen2.5:3b path. Two runs with nine actual calls each. Per run there were eight evidence records, one certificate, one Qualified candidate and one AssessmentFailed candidate. Only Draft manufactured agents. Ledger reconciled. A live worker was killed at generation 2 after a completed file effect and reservation of 1289 tokens, before inference. After 32 seconds /live returned 200 and /health 503. Natural 180-second lease expiry allowed generation 3 recovery. Recorded active duration 11.9517 seconds in the initial operations run and 13.6408 seconds on repeat, one evidence record and unchanged file. No in-flight inference kill was attempted.
- Three consistent exported snapshots were dumped in custom format and restored with pg_restore in single transactions into separate empty databases. Sorted SHA-256 row fingerprints, normalized constraints, triggers and functions matched. Both operations labs had 84 tables and 366 rows each. The separate UI lab had 84 tables and 212 rows. All three had 1,068 constraints, 48 noninternal triggers and 32 functions. No owner or ACL restore, Windows profile recovery or disaster resilience is certified.

## Conditions

The profile repeat with other laboratories active exceeded the 150 ms test goal at 500 employees (p95 195.93 ms). The standalone repeat also missed it (p95 314.23 ms). See [performance](PACKAGE_B6_1_PERFORMANCE_REPORT.md) for 100, 500 and 1,000 synthetic employee measurements. Directory statements fell from 43 to 7. Repeat with dense certified portfolios before considering capacity guarantees. Live checks may leave sparse pages. Human input requires privacy review. Profile text remains unverified. Retention policy, cross-unit inherited records, external sharing and future eligibility require independent decisions. No employment, transfer, cloning or ranking is authorized.

## Shutdown and local evidence

All 13 lab clusters including the baseline showed shut down in pg_controldata. The second suite's pg_ctl wait timed out, then PostgreSQL completed its checkpoint and logged clean shutdown without forced termination. No matching lab process, initialization secret file or listener on 3016 or 8016 remained at inspection. The lab directories total 1,355,855,067 logical bytes excluding source, dependencies and Next build. Logs, archives, synthetic clusters and screenshots remain locally under the ignored lab root. No earlier lab was removed.
