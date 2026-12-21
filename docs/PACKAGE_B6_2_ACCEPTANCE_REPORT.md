# B6.2 — Isolated Windows acceptance

**APPROVED WITH CONDITIONS** for development review only. The parent is ace62bb3c5f24637f6b9c8daac3e9c856f97f347 on codex/digital-talent-bank. Implementation 53070c24cf01ad0ebeaedd75864bcd0572b2f9c7. The delivery commit follows in Git history on codex/intelligent-talent-matching and can be resolved with git log -1 --diff-filter=A --format=%H -- docs/PACKAGE_B6_2_ACCEPTANCE_REPORT.md.

## Isolation

Separate worktree and fresh PostgreSQL 18 loopback clusters with dedicated random ports. The launcher checked the absence of the original database before creating factory_os_test with a restricted test role. All workspaces and records were synthetic. No production migration, Windows account, employment agreement, agent activation, external provider, independent evaluator or real business was introduced.

## Regression record

Run | Result
---|---
Unmodified B6.1 | 170 passed, 26 warnings in 1,511.02 s. Exact class/name identity match against the prior B6.1 suite
Initial focused | Six integration cases passed
Expanded focused | 22 passed, one failed. The new direct training suggestion test omitted its required level. Supplied the level rather than weakening validation
Final unified suite | 193 passed, 0 failed, 0 skipped, 30 warnings in 338.01 s. All 170 earlier identities preserved plus 23 new identities

Warnings include TestClient transport, Python asyncio policy and Alembic path-separator deprecations. Counts exclude benchmark iterations, repeated sessions and browser actions. The first benchmark setup stopped because a test helper defaulted to a different session. Corrected the lab session binding and started fresh without relaxing access. Historical 0015 data survived the interrupted and successful upgrade to 0016. Empty downgrade succeeded and populated recruitment history prevented downgrade. See [traceability](PACKAGE_B6_2_TEST_TRACEABILITY.md) and [B6.1 closure](PACKAGE_B6_2_B61_CLOSURE.md).

## Operational observations

Offline frozen frontend dependencies, TypeScript no-emit check and Next production build with 18 static routes passed. The browser used the local production build at 127.0.0.1 ports 3016 and 8016. Browser sessions exercised English LTR and Arabic RTL including profile publication, creation of a recruitment request with an exact required program, independent approval, matching, comparison, evidence gaps, shortlist addition and removal, review, recommendation, closure and audit. A separate unprivileged account could not see the recruitment tab. The initial screenshot captured a loading transition. The final Playwright run waited for the comparison HTTP response and asserted two entries, exactly one eligible, before capturing the settled view in each language. The harness confirmed unchanged task, agent, assignment, reservation and usage counts.

The Windows worker was killed at generation 2 after an approved file effect and a 1,289-token reservation, before inference. The harness checked live 200 and health 503 after 32 seconds, waited for natural lease expiry and recovered with generation 3. Recovery preserved the file and produced one evidence record. No termination inside an inference call was tested. Two operations runs each made nine real local qwen2.5:3b calls through the existing Academy regression, generating eight evidence records and one certificate. One candidate qualified and one failed assessment. The agents stayed Draft and the ledger reconciled. Recorded recovery durations were 12.1145 and 11.9334 seconds.

The backup harness used pg_dump custom format from an exported snapshot and pg_restore into a separate empty lab database in one transaction without owner or ACL restoration. Sorted SHA-256 row fingerprints, normalized constraints, noninternal triggers and functions matched. Both independent laboratory restores matched 87 tables, 436 rows, 1,120 constraints, 51 triggers and 33 functions. This does not validate recovery after loss of the Windows profile.

## Outstanding conditions

- Keep Package A independent Windows-profile recovery open. No production promotion.
- No parallel model matching, external clients or execution path. Professional recommendations have no operational authority. No B6.3 work without explicit approval.
- Profile performance depends strongly on evidence density. The ordinary reference and multi-certificate results must be assessed separately. Further query batching and realistic sustained tests are necessary before any capacity claim.
- Structured intake deliberately refuses legacy free-text skill and qualification prerequisites. Human reviewers must supply compatible approved revisions. Exact internal identifiers are required. The browser covered the core program workflow, not every editor combination or negative branch.
- See [performance](PACKAGE_B6_2_PERFORMANCE_REPORT.md) for the published population, live proof mix and sampling limits. UI result filters are page-local. A long transaction can block same-unit changes.

## Local evidence

All nine disposable clusters reported shut down in pg_controldata. No remaining lab process, initialization secret or listener on 3016 or 8016 was found. Lab directories total 1,028,170,812 logical bytes excluding dependencies, build output and source. Isolated clusters, logs, screenshots and restore archives stayed local in ignored storage for review. No previous lab was deleted.
