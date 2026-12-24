# FACTORY OS — Package B5 readiness report

**Draft for scope review only · Implementation on hold · Production blocked**

[Accepted B4 snapshot](https://github.com/soul400/FACTORY-OS/tree/5f921ae4b3ab477b3fa83f47d6e6a981c88c4aeb) on codex/digital-workforce-academy. Local HEAD matched the accepted SHA. GitHub returned [PR #5](https://github.com/soul400/FACTORY-OS/pull/5) open, draft and unmerged. All source references below are relative to that snapshot.

This is a static review of source and historical evidence. No database connection, test run, worker start, migration, repository write or PR operation changing state was part of this review. Prior results describe their original test revisions. They do not establish B5 acceptance.

## 1. What the project actually specifies

The user-supplied B2 planning documents provide the scope boundary. Both are external to the accepted Git tree.

- FACTORY_OS_B2_ENGINEERING_SPEC.md, line 185, states “B5: إدارة الفرق وخطط وسير العمل والتنسيق ومؤشرات الأداء.” This covers teams, plans, workflows, coordination and performance indicators. Lines 48–59 already assign organizational structure to B2. The same roadmap reserves employment and knowledge delivery for B6. File SHA-256 4A9143ED3431BC7E709CC175816FD36EB2F6BFB864D21A17298067223C9F5F28.
- FACTORY_OS_B2_CODEX_PROMPT.md, line 62, calls B5 “سير العمل والإدارة التنفيذية”. It supplies no execution contract. File SHA-256 5EF802D01FF88300FE7D417C51095032194AA1CEF610F8DA8C0B05863BC986AF.
- The B2 spec describes itself as proposed. The supplied B4 request and docs/PACKAGE_B4_IMPLEMENTATION.md §Architecture and boundaries exclude B5/B6. The tracked B4 documents mention B5 as a future boundary. No approved standalone B5 specification, role matrix, KPI dictionary or acceptance thresholds were found in the reviewed sources. Earlier phase numbers and legacy features cannot fill that gap.

**Proposed decision** — approve the five roadmap subjects for internal factory planning only. Model team responsibilities against existing units, version plans and their ordered steps, record human coordination decisions, and show authorized indicators derived from recorded facts. Keep every step non-executable. A completed coordination step would mean a recorded human decision only. It could never attest to task execution, employee competence or delivery. All design choices below require approval.

| Decision still needed | Proposed starting point | Consequence of expanding it |
|---|---|---|
| Organizational perimeter | One internal team per plan within B2, with authorized ancestor oversight | Cross-team work needs explicit rights on both sides, redaction and revocation rules |
| Responsibility | A unit and an authenticated human actor, no employee assignment | Naming manufactured staff as executors violates the employment boundary |
| Flow semantics | Ordered, finite steps with a single predecessor, no timers or automatic dispatch | Parallel joins, loops, escalation and scheduling need separate failure and concurrency contracts |
| Authority | Separate author, reviewer and coordinator rights. Independent approval even for owner | Delegation and emergency overrides need express policy |
| Metrics | Team-level planning counts and ratios only, no individual ranking | Resource attribution requires a verified link to eligible work and a defined accounting window |
| Visibility and retention | Scoped bilingual HQ view, append-only history, no export | Decide retention period, maximum plan size, page size, latency budget and archive visibility before coding |

## 2. Evidence inherited from A through B4

The review used docs/PACKAGE_A_{IMPLEMENTATION,OPERATIONAL_ACCEPTANCE,FINAL_CLOSURE,RECOVERY_VALIDATION}.md, PACKAGE_B_IMPLEMENTATION.md, PACKAGE_B1_{OPERATIONAL_ACCEPTANCE,FINAL_CLOSURE}.md and the ENGINEERING_AUDIT, IMPLEMENTATION and ACCEPTANCE_REPORT files for B2, B3 and B4.

| Package | Recorded evidence and limits | B5 dependency |
|---|---|---|
| A / 0008 | Conditional local acceptance. Recovery validation BLOCKED. Same-profile file and database checks do not prove independent access, NTFS identity recovery or recovery after device loss. | Retain session identity, server-side tool decisions, audit, leases and effect reconciliation. Leave the 15 original approvals untouched. |
| B1 / 0009 | Initial BLOCKED report recorded 51 tests. Final closure resolved browser and native recovery checks with translation caveats. Isolation is application and relational, without an RLS or administrator guarantee. | Enforce company scope before looking up, listing or counting resources. Never infer a managed tenant from legacy IDs. |
| B2 / 0010 | 99 tests, HQ browser, resource and native recovery evidence. Model prices and installation budgets need separate operational review. | Reuse internal factory units, grants, references and accounting. No default grant expansion or paid provider. |
| B3 / 0011 | 112 tests. Technical validation applies to a pinned employee revision. | Preserve manufactured Draft agents, immutable ancestry, technical-only assignment restrictions and scoped passport reads. |
| B4 / 0012 | 133 backend tests at 871940e, final UI build and bilingual checks after 942c543. Native Ollama, real worker interruption and synthetic restore documented. | Keep qualification separate from employment. Prior recovery interrupted before generation, not mid-inference. Synthetic assessment does not establish general professional ability. |

B4 restore compared 77 tables, 320 rows, 939 constraints, 41 noninternal triggers and 29 functions for one fixture. Future comparisons must use the fresh source snapshot, not hard-code those counts. Preserve the original reports and ignored lab evidence in place.

## 3. Source audit and design risks

| Source and observation | Risk and required protection |
|---|---|
| infrastructure/database/models.py:349,572–586 contains legacy Team, CompanyKPI and CompanyWorkflow. core/factory/models.py:30–45 already binds a team to the unit hierarchy. | Duplicate identities or joins on names can cross boundaries. Use FactoryUnit identity and company together. Preserve ancestry and historical references on archive. No automatic import. |
| apps/api/main.py:97–119 authenticates requests and permits non-owner access to scoped route families. core/factory/service.py:123 onward checks active user, internal company, unit and ancestors, and has an owner shortcut. | A route prefix conveys no object permission. Authorize each list, count, detail, transition and audit read. Apply separation of duties after owner authorization. Read permission on archived units must never permit mutation. |
| apps/api/routers/companies_v1.py:108–153 permits legacy KPI updates and workflow calls under global middleware. factories/virtual_company/service.py:120–164 creates workflows for unmanaged companies and passes company metadata in task input. | A payload field cannot replace scoped task authority. Keep legacy routes unchanged. Never treat a mutable KPI value as proof of governed performance. |
| core/orchestration/service.py:339 rejects managed executive plans and delegates via active agents. Lines 169–210 use a global advisory lock, compare companies and scan all task dependencies for cycles. | Removing that rejection or reusing the dependency graph directly would miss plan, team and revision boundaries. Keep planning independent of Task. Serialize edits per plan and reject invalid ordering in one transaction. |
| core/factory/service.py:290–303 binds task authority to placement and activity purpose. core/agents/runtime.py:72–115 and core/orchestration/lifecycle.py:124,207 route special executions and finalization. | B5 must issue no validation or Academy ticket, create no worker job and confer no tasks.execute right. Preserve all existing cancellation, lease and finalization paths. |
| core/factory/resources.py:43,146–223 locks reservations and periods, settles once, and charges proposed usage as UNCERTAIN when actual usage is missing. | Ancestor periods can duplicate measured consumption if summed. No B5 write to budgets or ledger. If separately authorized, report one accounting grain, split actual, uncertain and reserved amounts, preserve unknown prices and reconcile to the ledger. |
| core/academy/service.py:597–754,796 onward and apps/api/routers/academy_v4.py:208–231 enforce conflicts, evidence access and live status. factory_v2.py:1167–1292 separates Academy operations. | Never copy answers, raw evidence, skill text, model prompts or private final results into coordination records, search, metrics or logs. Filtering after aggregation can leak hidden units. Apply scope first. |
| infrastructure/database/migrations/versions/0012_workforce_academy.py:172–214 combines the Foundry guard with Academy triggers and a deferred check. Populated downgrade refuses. | Preserve all guards together. Compare function definitions and enabled triggers after migration and restore. Include transaction-commit negative tests. |

### Qualification invariant

A plan may exist without a person or an Academy record. The proposed scope needs no passport data. If a later approved view displays qualification, require current Foundry and Academy read authority and the exact employee revision, enrollment, program and assessment. Use the Academy service projection on every authorized read. Never rely on a historical B3 field, a cached Qualified flag or possession of a certificate ID.

Respect event decisions, natural expiry, subject suspension and superseded revisions. Deny access when authorization disappears. Preserve null grades for missing observations, mandatory automated checks, independent Human decisions, advisory Self ratings and immutable evidence manifests. Independent Model Evaluation stays disabled. Every state, including Qualified, must leave the stored Agent Draft and employment_readiness equal to NotAuthorized. No B5 API may issue, renew, revoke, reactivate or reinterpret certificates.

## 4. Proposed implementation sequence after explicit approval

1. Freeze the scope decisions above in a reviewed contract. Record a new isolated worktree from the approved SHA, compare source and migration heads, and reproduce the unchanged suite before edits. Resolve any baseline drift first.
2. Define minimal records for plan identity, immutable revisions, ordered steps and decision history. Pin the unit, revision and actor. Permit draft submission, independent approval or rejection, then explicit human progress or cancellation. Preserve closed history. Edits after submission produce a new draft with no inherited approval. Agree on rejection, reopening and cancellation semantics before building.
3. Define scoped capabilities for read, author, review and coordinate with no implicit role migration. Reviewers cannot approve their own revisions. Coordinators cannot edit approved content. A viewer cannot mutate anything. Recheck current scope under lock and record actor from the session, exact revision, reason, outcome and time. Keep free text out of audit metadata.
4. Review a proposed contract under /api/v2/factory/plans for paged list/detail, draft creation, revision submission and explicit decisions. Use an expected revision and a unique request key per actor and operation. Replay identical requests once, reject changed payloads under the same key. Return 401 for missing session, 403 for denied action, consistent 404 for inaccessible IDs, 409 for stale state and 422 for invalid structure. No caller-supplied role, agent, task purpose or executable payload. Verify OpenAPI and UI against the same rules.
5. Agree on metric definitions before implementing queries. Example for review only — for plans approved in a UTC interval [start,end), count each original approved step once at a fixed observation time. Show human-confirmed steps divided by approved steps, show cancellations separately and retain them in the denominator. Return null with zero denominator. Disclose cohort, cutoff, units and numerator. No Academy scores, token costs or inferred productivity. Test reruns against an independently counted fixture.
6. Build the bilingual HQ view only after API isolation tests pass. Clear stale records on account, language or unit changes, discard delayed responses, preserve drafts only within their authorized scope and show the distinction between coordination and execution. Complete the gates below and stop for review.

## 5. Migration and rollback proposal

- Start with a new local PostgreSQL cluster and synthetic identities. Assert loopback address, dedicated port, expected data directory, database allowlist, role and migration head before any writes. Abort on missing test configuration or any production fallback. Never use factory_os or clone real records.
- Confirm 0012 is the sole head. If persistence is approved and numbering remains free, add a single additive successor 0013. Pin DDL independently of mutable ORM imports. Use composite scope keys, unique revision numbers and step ordinals, foreign keys preventing cross-plan references, immutable approved rows and unique decision keys. Index scoped pagination. Do not rewrite 0008–0012, backfill grants, adopt legacy plans or seed employees.
- Compare a clean install with upgrade of populated synthetic 0012, including expired and revoked certificates, failed assessments, open synthetic approvals and settled/uncertain reservations. Check counts and canonical row digests of unchanged relations, privileges, indexes, constraints, sequences, triggers and functions. Exercise failed migration rollback and concurrent conflicting decisions.
- Quiesce laboratory writers and workers. Take a local custom-format snapshot and record schema and role metadata separately. Restore into another empty test database with fail-fast transactional restore. Verify row hashes with duplicates, role access, application reads and denial cases. Preserve encrypted evidence outside Git. A no-owner/no-acl restore alone cannot prove grants.
- Rehearse empty rollback only where safe. Refuse destructive downgrade after data exists. Preserve the failed instance and post-upgrade records, restore the pre-change snapshot to a fresh isolated target, verify the previous application there and document the recovery point and any newer records requiring reconciliation. Never overwrite the source. No production rollback or promotion is authorized.

## 6. Test matrix for future acceptance

All entries are planned. None was executed during this audit.

| Area | Scenario and required evidence |
|---|---|
| Baseline and legacy | Run full pytest before and after, including phase 1, gates 2–5, virtual company, Product Foundry and SDK. Compare collected IDs with B4, preserve all prior coverage and require zero failures, errors or unexplained skips. Archive JUnit, warning review and exact SHAs. |
| A | test_runtime_hardening plus real isolated Windows worker kill during an eligible existing synthetic task. Verify /live and /health per contract, natural lease expiry, generation advance, stale owner denial, no duplicate completed effect or automatic replay of unknown effects. Check login, expiry, cancellation, human approval digest and audit. |
| B1 | test_company_scope and test_company_migration. Use two synthetic companies and a shared template. Deny swapped company, assignment, memory and file IDs. Check rapid browser switching, logout, refresh and direct API reads. |
| B2 | test_factory_operations. Exercise sibling team denial, ancestor grants, archive and revocation during an edit. Reconcile actual and uncertain resource charges after real local Ollama use on existing authorized fixtures. Planning alone must produce zero reservations, model calls, tasks and tool effects. |
| B3 | test_workforce_foundry. Preserve immutable version chains, technical validation and Draft lifecycle. Reject manufactured employment through legacy, managed and proposed plan paths. Check deferred database constraints at commit. |
| B4 | test_workforce_academy and tests/ui/workforce_academy_regression.py. Repeat positive and mandatory-failure cases, missing score, independent reviewer conflicts, revocation, expiry and revision change. Verify no evidence leakage or change in certificate, employment or model policy after planning actions. |
| B5 transitions | Parallel submit/approve/cancel, stale revision, same-key replay and conflicting replay, archive during review, self-approval by owner, invalid predecessor, out-of-order progress. Expect one valid transition and one durable decision per successful operation, no orphan step. |
| B5 confidentiality | Two teams, restricted viewer, author, reviewer and coordinator. Test forged IDs, pagination, counts, unauthorized history, revoked sessions and delayed UI responses. Hidden rows must not affect visible totals. Inspect sanitized logs. |
| B5 indicators | Zero cohort, equal timestamps, UTC boundaries, cancellations, resubmissions and duplicate requests. Compare API and rendered totals with hand-counted records, including null and denominator handling. |
| Windows UI | Frozen local dependencies, production Next build, isolated Chromium against loopback API with exact trusted origin. Exercise real controls in Arabic RTL and English LTR, role visibility, invalid actions and restart. Capture redacted screenshots and page errors. Check long Windows paths. |
| Preservation | Clean install, populated upgrade, interrupted upgrade, rollback refusal and independent test database restore. Compare manifests and rehearse startup with restricted roles. Verify shutdown of only the new lab processes and clusters. |

## 7. Acceptance gates and stop point

- **G0 — OPEN.** Obtain explicit approval of perimeter, non-execution, role conflicts, lifecycle, metric definitions, retention and limits. No B5 implementation until authorized.
- **G1 — Pending.** Reproduce B4 on an isolated Windows baseline and record versions, source SHA, test inventory and isolation checks. Prior environment included PostgreSQL 18.3, Python 3.14.11, Node 26.13.0, pnpm 10.33.0 and local Ollama. Verify availability afresh. No cloud fallback.
- **G2 — Pending.** Approve contracts and migration rehearsal. Require zero unexplained changes to previous records, access grants, guards or application behavior.
- **G3 — Pending.** Pass the full regression and negative matrix. Any cross-scope disclosure, unauthorized decision, duplicated effect, qualification mutation or activation blocks acceptance.
- **G4 — Pending.** Demonstrate bilingual UI, real local runtime regression and restored-data verification. Keep logs, dumps and screenshots local. Record evidence by revision, disclose omissions, scan deliverables for sensitive content and verify lab shutdown.
- **Production — BLOCKED independently.** Package A requires an authorized independent Windows profile, separately held recovery material and proven restoration of data, files, Git, permissions and access. Same-device backup risk remains. No account creation or recovery exercise is authorized here.

**Review requested** — confirm or revise the five-subject planning scope and decide whether any execution is intended. If execution is requested, return for a separate authority, accounting, failure and recovery design before implementation. B6 employment, commercial projects, merging and production changes remain excluded.
