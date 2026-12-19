# Package B2 — Operational acceptance

## Decision

**APPROVED WITH CONDITIONS** for Package B2 in the isolated Windows environment. Validated on 19–20 December 2026. The final code passed 99 tests, actual Windows crash recovery, real Ollama inference, database backup/restore and bilingual interactive acceptance. This decision does not authorize production migration or starting B3. Package A independent Windows-profile recovery remains open; the remaining conditions are listed below.

Base: `e8d25cc91fc2a452bc5279ea340e3f0999806c04`; development branch: `codex/factory-core-operations`.

Final product code commit: `97c7cb2bdd1e32d0952d9fcadf1b5c8f5828d3d0`. This report is a subsequent documentation-only commit; the documentation publication SHA is recorded in Git/PR history.

## Scope and environment

The supplied engineering specification and execution prompt were implemented in a separate worktree. Tests use new loopback PostgreSQL clusters with verified data directories and ephemeral nonproduction ports, a nonadministrative `factory_os_tester` role, and `factory_os_test`. Restore comparisons use a second synthetic database in the same isolated cluster. The launcher verifies the cluster identity and absence of an original `factory_os` database before running application code. Test credentials are generated in memory; initialization password files are removed and no credentials are included here.

Installed versions observed: Windows PowerShell host, Python 3.14.11, PostgreSQL 18.3, Node.js 26.13.0, pnpm 10.33.0, Next.js 15.5.29 and Ollama client 0.40.24. The operational worker uses the actual local `qwen2.5:3b` Ollama model. Sandbox loopback visibility differs from the host; native service/browser experiments run with host-local connectivity and `trust_env=False`, without changing Windows firewall or system proxy/security settings.

No original database/workspaces/15 approvals were changed. No production A/B migration or deployment occurred. No real business/project, cloud inference call, paid model or external business-content publishing tool was activated. Original tests retaining historical business labels are disposable regression fixtures, not newly started projects.

## Automated and build evidence

| Run | Actual result | Meaning |
|---|---|---|
| Untouched reference baseline | 51 passed, 6 warnings, 88.27 s | Executed before implementation |
| Final code full suite | **99 passed, 9 warnings, 684.37 s; zero errors/failures/skips in JUnit XML** | Final 97c7cb2 code, including assignment-private prompts, explicit approval/retry and direct-SQL identity-alias guards |
| Final Next production build | Passed; compilation, type checking and all 18 static routes including `/factory-hq` | Build is separate from interactive acceptance |
| Python compile and git diff checks | Passed | Static checks, separate from runtime evidence |

Integration tests normally substitute only the model adapter for deterministic failure/race assertions. Real PostgreSQL, API, authentication and worker paths remain active. Windows process killing and Ollama evidence below are separate native experiments. Deprecation warnings involve Starlette/httpx, Python asyncio policy and Alembic path-separator configuration; they are not hidden or interpreted as skipped tests.

The month-boundary regression substitutes the resource service's clock locally. It does not change the Windows clock or native recovery lease timestamps; the actual crash experiment waits for natural expiry.

## Gate evidence

| Gate | Executed assertions / evidence |
|---|---|
| INIT | No implicit internal scope; owner-only explicit initialization; concurrent/idempotent singleton; existing organization conflict preserved; internal scope excluded/rejected on client API paths |
| ORG | Reused typed backing IDs, compound scope relations, placement history, archival/reactivation, concurrent parent-change rejection; transfer creates new explicit terms without private source instructions/grants |
| ACCESS | Scoped direct-ID/list denials, role matrix, owner-only grants/accounts, no implicit account access, live grant revoke, legacy API bypass denial; API and worker checks |
| KNOWLEDGE | Distinct neutral unit markers; authorized prompt insertion only, excluding sibling and legacy/unreviewed content; digest and live review revocation; denied public output cleared with usage retained |
| SKILLS | Text-only quarantine, digest-pinned review, version pinning, live grant/reference revoke, SQL scope denial and prevention of tool expansion; insertion logs do not claim mastery |
| BUDGET | Two concurrent contenders, no partial/multiple admission, all policy levels, cap lowering, original UTC month at settlement, retained execution slot, once-only settlement, cancellation, stale-worker fence and conservative crash charges |
| RUNTIME | Two real Windows worker processes killed after committed reservations/effect checkpoints; natural 180-second lease expiry; replacement generation 2 and actual Ollama; see native experiment |
| DB | Fresh migration through 0010, legacy 0008 preservation and destructive downgrade refusal; explicit managed 0009 preservation added; synthetic pg_dump/restore comparison below |
| UI | Native Playwright completed AR/EN workflows, nine authenticated roles and actual management forms, with no page errors or unexpected console errors |
| SAFETY | Protected remote heads verified unchanged before publication; all 32 initialized B2 clusters cleanly stopped; local API/web listeners absent and original worktree clean |

## Native Windows crash and Ollama experiment

Two neutral assignments in different departments use distinct reusable agent identities, as B1 prohibits two active assignments of the same identity in one company. Root token budget is explicitly 50,000; the task budget is 30,000 tokens/600 seconds and the lease is 180 seconds. No artificial clock or lease timestamp updates are used.

The first worker is paused by a local tracing checkpoint immediately before its real gateway call, after the completed workspace-write effect and committed model reservation. The checkpoint asserts authorized unit-A knowledge, absence of private unit-B knowledge, the approved pinned skill, and that assignment’s private knowledge/skill markers in the actual assembled prompt. The separate same-department regression rejects sharing those private markers with another assignment. The second worker is paused before the actual local tool call with a Pending effect. Each is confirmed Running with ownership/generation 1 before its Windows process is forcibly terminated. This pause coordinates the kill; it does not replace inference with a simulated response.

After heartbeat expiry, `/live` returns 200 and `/health` 503. The harness waits until the real lease deadline passes, then starts the ordinary replacement worker. The safe task completes at generation 2 using local Ollama. The unknown-effect task fails with `needs_reconciliation`; its file is absent and no unknown effect is automatically repeated. Exactly one recovery audit event and one completed tool effect remain. Completed file bytes and nanosecond modification time remain unchanged.

Final-schema operational run: **17.430568099953234 accounted execution seconds**, excluding the natural lease waiting period; ledger reconciliation differences all zero, unknown consumption retained and no outstanding RESERVED records. `/health` returns 200 after recovery. This measured run is evidence of correctness for this scenario, not a throughput or availability benchmark.

## Backup and restore

The final-code `b2-ops9` native fixture was exported with `pg_dump -Fc` using an exported read-only repeatable-read snapshot and restored with `pg_restore --no-owner --no-acl --single-transaction --exit-on-error` into the separate synthetic restore database. Comparison passed for **60 tables, 110 rows, 629 constraints and 17 noninternal triggers**, including sorted per-row SHA-256 fingerprints with UTC timestamp/float serialization settings.

PostgreSQL 18 rewrites seven semantically equivalent enum-array CHECK cast forms on restore. The comparator canonicalizes only this observed ASCII enum cast syntax and otherwise compares complete definitions; no constraints are dropped or altered. The dump, database files and row hashes remain local and are not committed. This database-lab exercise does not establish independent Windows-profile recovery or off-device disaster protection.

## Interactive HQ evidence

The `b2-ui8` native Playwright run exited successfully. Actual sessions exercised the owner plus department_manager, resource_manager, reviewer, auditor, operator, factory_admin, hr_manager and team_supervisor. Each role was checked in AR and EN, with logout/login in the same browser context, reload, accessible unit options, exclusion of the other department except for the root administrator, and absence of unauthorized access/resource/knowledge controls. No page errors or unexpected console errors occurred; expected unauthenticated startup 401 console messages were excluded explicitly.

The final-build `b2-ui9` run also exited successfully and repeated these checks. It additionally operated real management forms: create a position, archive/reactivate it; hire a neutral employee, transfer to a team and end the new assignment; import/review/grant/revoke a text-only skill; save a scoped resource budget; create a disposable application account, grant a scoped role and revoke a capability; and disable/re-enable the local model policy. No Windows account was created. The documented-price form was deliberately left unused because no verified monetary tariff was supplied. The final `b2-ops9` run repeated all these workflows and all nine AR/EN role sessions on commit 97c7cb2 after the native crash and database restore checks, with zero page errors or unexpected console errors.

The separate `b2-ui11` run passed real GUI approval/rejection of a local workspace write and explicit Retry of an eligible failed internal task. The approved task and successful retry completed through ordinary Windows workers and real Ollama; the rejected action had no tool effect. A deterministic non-timeout gateway error created the retry fixture; it is not claimed as a real provider outage. Both language views were checked, there were zero page errors, and ledger reconciliation differences remained zero. Local screenshots are `hq-human-decisions-en.png`, `hq-retry-completed-en.png` and `hq-human-decisions-retry-ar.png`.

Owner interactions created and approved a knowledge revision, preserved a partially entered task during a real background refresh, submitted and cancelled it, rapidly switched between units and confirmed sibling-marker exclusion, inspected empty skill records, and checked browser-side numeric validation. A genuine ordinary Windows worker produced a budget-exceeded failure under a temporarily lowered **synthetic** root limit; its English and Arabic UI states were asserted and photographed. The limit was restored afterward. Shared B1 UI controls were exercised against two neutral disposable client scopes, with translated Cancelled status, company switching isolation, and exclusion of the internal factory from client options.

Local screenshots include `hq-owner-ar.png`, `hq-owner-en.png`, `hq-task-cancel-en.png`, `hq-unit-isolation-en.png`, `hq-empty-skills-en.png`, `hq-budget-refusal-ar.png`, `hq-budget-refusal-en.png`, `b1-compat-ar.png`, `b1-compat-en.png`, and both language views for each role. The Arabic budget refusal screenshot was visually inspected for RTL layout, Arabic labels and preservation of user-provided content/technical IDs.

A blank Next.js route announcer with role=alert is not a visible application error; the harness checks nonempty alerts instead. Port 3000 was positively identified as another application's Next.js listener and left untouched. The isolated HQ uses IPv4 port 3008 and API 8010, with only `http://127.0.0.1:3008` trusted for this lab. Build and HTTP reachability were prerequisites, not substitutes for this interactive run.

## Defects and diagnostic failures

| Observation | Resolution |
|---|---|
| Internal memory retrieval local variable was uninitialized | Corrected; authorized prompt regression |
| Pending A reservations/counters lost on authoritative reload | Flush under the existing fenced lock; dedicated regression and successful native reconciliation |
| Tool settlement released the execution slot prematurely | Retain slot from live task/generation across action boundaries; regression |
| Transfer copied private source instructions/grants | New explicit destination terms and no implicit carryover; regression |
| Reference revocation could leave a generated public result | Live checks plus output suppression; actual usage preserved; regression |
| Relational use/reservation context could be rebound via direct SQL | Added database scope/context guards and SQL regression |
| Unrelated application occupied port 3000 | Isolated port 3008 with exact validated origin; unrelated service left running |
| Empty framework route announcer failed the first UI assertion | Check nonempty visible error content; rerun interactive validation |
| Nested React Form remounted during background loads and erased draft fields before submission | Hoisted a stable component with explicit unit reset; committed Playwright refresh/submit/cancel regression passed against the rebuilt UI |
| New migration test omitted required synthetic memory author | Corrected fixture; no production data or schema relaxation |
| Initial manual-retry fixture assumed a timeout remains Failed | A correctly auto-retried it to Queued. Use a non-timeout provider error for an explicitly eligible human retry; no change to the existing automatic-retry contract |
| Reference ancestry omitted the assignment node itself | A focused pre-fix regression actually failed with 409 when creating assignment-private knowledge. Correct API/SQL ancestry to include only that assignment, retain cross-assignment denial, and rerun full/native evidence |
| Direct SQL could confuse cross-kind IDs or assignment-unit parent metadata | Serialize unit/placement identity checks in both insertion orders and bind assignment-unit metadata to its existing placement; regression attempts rejected aliases |
| Restore comparison differed on PostgreSQL enum-cast serialization | Narrow semantic normalization plus full row/constraint/trigger comparison |

Earlier failed/aborted attempts are retained locally and are not counted as successful whole runs. In particular the diagnostic counter-loss run and first UI attempt failed; later individual successful evidence is identified above.

## Local evidence and limitations

Ignored local evidence is under the B2 worktree `.venv`: `b2-baseline/pytest.log`, suite `results.xml`/`pytest.log`, `b2-ops7/pytest.log`, `b2-ui8/pytest.log`, `b2-ui9/pytest.log`, API/web/worker logs, checkpoint assertions, screenshots and synthetic dump. No laboratory artifacts or secrets belong in Git. Published evidence is this redacted report and the regression tests. Final primary artifacts are `b2-release-acceptance/results.xml`, `b2-ops9/pytest.log`, `b2-ui11/pytest.log` and `b2-shutdown-evidence.json`; these files themselves remain ignored and local.

No production upgrade, paid-provider/billing integration, desktop installer, B3 employee production/qualification or independent Windows-account recovery is claimed. Unknown prices remain null; local inference does not imply zero operating cost. Isolation is application-level with relational defenses, not RLS or protection against the trusted owner/administrator. Same-device backups are not disaster recovery. The open Package A independent recovery condition continues to block original-environment promotion regardless of B2's isolated acceptance decision.

Remaining operational conditions to review are the open A recovery requirement; explicit owner selection of real-installation budgets/model configuration before any separately approved promotion; conservative retention of unresolved unknown usage with no silent refund; and documented monetary prices/billing validation before any separately authorized paid-provider use. No paid provider is enabled by this package. HQ management forms use stable IDs, and audit/ledger screens show bounded API pages; deeper historical inspection uses the documented API cursors. This is an internal foundation with those usability limits, not a desktop installer or a certified workforce product.

## Shutdown and protected references

`pg_controldata` verified **32 initialized B2 clusters in the clean shut-down state**, including earlier diagnostic fixtures; no cluster was deleted. Host-local probes confirmed no lab listeners on 3008/8010. Generated initialization-secret files remaining: zero. The original working tree has no tracked changes. Existing user services, original database/accounts/files and prior backups were left untouched.

Protected remote heads were verified before publication:

| Reference | Unchanged SHA |
|---|---|
| master | `71ec86ceea115e7a849017252c7657a6ea639c32` |
| codex/runtime-hardening | `1007cda3272dbef1be71263225589adc65147527` |
| codex/multi-company-isolation | `e8d25cc91fc2a452bc5279ea340e3f0999806c04` |

Delivery is limited to the two code commits and these three reports on `codex/factory-core-operations`, with a Draft PR targeting B1. No merge or promotion is authorized. Stop for user review and acceptance before B3.

**Final assessment: APPROVED WITH CONDITIONS.** The independent A recovery condition remains a production-promotion blocker; no original-environment upgrade has been performed.
