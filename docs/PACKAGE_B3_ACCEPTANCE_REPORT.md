# Package B3 — Operational acceptance

## Identification and boundary

Validation date: 2026-12-19 UTC / 2026-12-20 Windows local time.

- Repository: `soul400/FACTORY-OS`.
- Base: `codex/factory-core-operations`, `1f09c46a09180f630e94de6c4a76a043ab332ce0`.
- Delivery branch: `codex/digital-workforce-foundry`.
- Final implementation/test commit: `20e9e412add1566ff51cc45fb55693c249a7ac99`.
- Documentation is delivered by the subsequent commit containing this report; the Draft PR records that delivery head. A document cannot embed the hash of the commit that contains itself.
- Final decision: **APPROVED WITH CONDITIONS** for the B3 development deliverable. This does not authorize production promotion, professional qualification or B4.

Only synthetic, neutral internal-factory data was used. No connection to, backup of, migration of, or mutation of the original `factory_os` database was performed. No protected branch was edited, no original approvals or user files changed, no Windows account created, and no B4–B6 or commercial project started.

## Environment and isolation

Windows local execution; PostgreSQL 18.3, Python 3.14.11, Node.js v26.13.0, pnpm 10.33.0 and Next.js 15.5.29. Test databases were created in new local clusters on randomized ports with SCRAM credentials generated in memory. The application used a restricted database role; cluster data-directory identity and absence of `factory_os` were checked before proceeding. Workspaces and backups were confined to ignored lab directories in the isolated B3 worktree.

The frontend was built with `NEXT_PUBLIC_API_URL=http://127.0.0.1:8011`. Next.js listened on loopback 3011, FastAPI on loopback 8011, and trusted origins were restricted to `http://127.0.0.1:3011`. Independent IPv4 HTTP probes succeeded before Playwright. Browser contexts used no proxy and no existing user profile. Firewall, host security controls, existing services and system proxy configuration were not changed.

## Executed automated tests

| Run | Actual result | Meaning |
|---|---|---|
| Unmodified B2 baseline | **99 passed**, 9 warnings, 80.31 s | Executed before B3 source modifications. |
| First B3 full run | **101 passed, 7 failed** | New employee inserts exposed PostgreSQL JSON operator precedence; previous 99 remained passing. |
| Focused regression after SQL correction | **9 passed**, 4 warnings, 12.18 s | Covered manufacture, worker validation, legacy denials, limits, cancellation, history, scope and downgrade refusal. |
| First repaired full run | **108 passed**, 10 warnings, 363.05 s | Previous 99 plus the first nine B3 tests. |
| Expanded full suite | **112 passed**, 12 warnings, 256.32 s | Added concurrent blueprint versioning, pinned knowledge, independent review and 0010 preservation. |
| Expanded skill/passport regression | **112 passed**, 12 warnings, 273.44 s | Added approved skill pinning and permission-based passport redaction to the existing cases. |
| Final full regression at implementation commit | **112 passed**, 12 warnings, 202.58 s | Includes all previous 99 and 13 B3 tests, with immutable passport ancestry and restore history checks. |
| Final Next.js production build | **Passed**, all 18 routes generated | Compilation, lint/type checks and build succeeded after the accessible-select correction. Interactive evidence is recorded separately below. |

The normal automated adapter is deterministic; those calls are not represented as actual Ollama evidence. The separate native labs below made genuine local Ollama requests. Warnings concern Starlette/httpx compatibility, the upcoming Python event-loop-policy deprecation, and Alembic path_separator configuration; no warning was suppressed to make the suite pass.

New regression coverage includes:

- No automatic catalog or employee creation; manufactured Agent remains Draft before/after a technical pass.
- A technical pass requires a normal completed worker task and metered usage; output-contract failure remains ValidationFailed/NotQualified.
- Legacy activation, safe testing, updates, rollback and ordinary task creation cannot activate/run manufactured employees. Raw SQL attempts to clear origin, mark Active, invent Qualified or claim a technical pass without evidence are rejected.
- Exact approved blueprint digests, tools/permission ceilings and inherited resource ceilings; concurrent revision numbering without repinning employees.
- Explicit pinned knowledge and approved skill only; another approved but unpinned reference does not enter the prompt. Revocation prevents revalidation. A reader without knowledge/skill rights gets redacted reference metadata in the passport.
- A non-owner configuration author cannot self-review even with both design and technical-review grants. Technical reviewer has no ordinary tasks.execute authority.
- Cross-department catalog/employee/passport denials, cancellation, suspension, append-only comparison/restore, immutable AgentVersion snapshots and populated downgrade refusal.

## Additive migration evidence

Fresh upgrade reached `0011_workforce_foundry`. A dedicated test downgraded an empty B3 extension to 0010 after creating a synthetic B2 factory, model policy and legacy agent. It captured every pre-existing public-table row, upgraded to 0011, and compared those rows excluding only the three newly added default markers. Rows matched; the legacy agent was not manufactured and no family/employee was adopted or seeded.

Earlier 0008/0009 preservation tests still run in the full suite. Their historical projection now omits the additive B3 marker columns so that the old schema comparison remains meaningful. No historical-data assertion was removed.

## Actual Ollama and native Windows worker recovery

Evidence directory: `.venv/b3-ops/` in the local B3 worktree. `pytest.log`, `paused-worker.log`, `replacement.log` and `native-evidence.json` contain the synthetic evidence. The operational scenario ultimately returned nonzero because its later browser harness assertion failed; the preceding recovery and backup stages succeeded independently and are not described as a whole-scenario pass.

1. A real manufactured employee was created in a synthetic internal department, configured and explicitly submitted for technical review. A marked technical assignment and ordinary managed task bound the exact company, employee revision and AgentVersion.
2. A separate Windows worker process claimed it at lease generation 1. The task was verified Running with a positive reservation. A deterministic trace barrier immediately before the existing Gateway call paused execution after resource reservation; inference was not replaced by a fake response.
3. The worker process was actually killed and waited for. No lease timestamp, clock or database date was changed. After heartbeat staleness, `/live` returned 200 and `/health` returned 503 according to the existing contract.
4. The actual lease expiry was awaited naturally. A separate ordinary replacement worker claimed the same task at generation 2 and made a genuine `qwen2.5:3b` Ollama request.
5. The task Completed, the technical run Passed, the employee revision became TechnicallyValidated and the persisted Agent stayed Draft. Passport qualification remained NotQualified with B4 required. Two execution records and the `task.lease_recovered` audit event were verified in the restored dump evidence.

| Native recovery measurement | Observed result |
|---|---|
| Lease generation | 1 → 2 |
| Final task elapsed execution | 64.0491816 seconds; below the asserted 170-second bound, excluding the natural lease wait |
| First reservation | 1,124 tokens; generation 1, UNCERTAIN after recovery |
| Replacement reservation | 1,124 tokens; generation 2, SETTLED |
| Actual replacement model usage | 83 prompt + 37 completion = 120 tokens, provider Ollama |
| Conservative total accounting | 1,124 uncertain + 120 actual = 1,244 tokens; task counters 1,207 prompt + 37 completion |
| Final outstanding A reservation | 0 |
| Factory reconciliation | Every reported difference 0 |
| Tool effects | No tools requested or performed: B3 checks are deliberately model-only |

This proves recovery of a real Windows process interruption before model inference; it does not claim a crash during an in-flight provider call or a new tool-effect replay experiment. Existing A/B1/B2 fencing and effect-journal regressions remain in the automated suite.

An additional clean native UI lab made a genuine governed Ollama check: 83 prompt + 36 completion = 119 actual tokens, with no estimated tokens, and Passed. Technical checks did not issue ordinary execution permission or professional qualification.

## Backup and restore

The operational cluster was exported with `pg_dump -Fc` using a read-only repeatable snapshot, then restored into a separate synthetic database with `pg_restore --single-transaction --exit-on-error --no-owner --no-acl`. Every public table's row count and sorted SHA-256 row fingerprints matched. Constraint definitions and noninternal triggers matched; only PostgreSQL 18's equivalent enum-array display casts were normalized for comparison.

| Snapshot | Tables | Rows | Constraints | Noninternal triggers | Result |
|---|---:|---:|---:|---:|---|
| Native crash-recovery lab | 70 | 79 | 803 | 32 | Matching |
| Final full UI lab, before browser mutations | 70 | 72 | 803 | 32 | Matching |

These are synthetic database restore checks, not a claim of disaster recovery for all original files or restoration from a separate Windows profile. Dumps, SQL evidence extracts and lab data remain local and excluded from Git.

## Interactive bilingual acceptance

Local Playwright Chromium used an isolated context against the actual production-build frontend and actual FastAPI/PostgreSQL API. The successful full UI run is `.venv/b3-ui3/pytest.log`, ending `b3_ui_complete` with **four accounts, Arabic and English, zero page errors**. Seventeen screenshots are retained locally and excluded from Git.

| Actual browser action | Result |
|---|---|
| Owner login/logout and all seven Foundry panels in Arabic RTL / English LTR | Passed |
| Create bilingual family and professional job through forms | Passed |
| Create blueprint revision, submit and approve exact revision | Passed |
| Inference-free preview, then create employee Draft through builder | Passed |
| Configure, request review, start governed queued validation and cancel through UI | Passed |
| Select existing employee and create a new revision; typed mission survives refresh | Passed using committed Playwright regression helper |
| Compare revisions and restore as a new Draft | Passed |
| Open passport of actual technically validated employee; explicit B4/NotQualified warning | Passed |
| Rapid department switching and reload; old employee/passport data discarded | Passed |
| Designer versus technical reviewer action visibility; reviewer cannot design, designer cannot approve/start technical checks | Passed |
| Another department's account and account switching; no prior employee records appear | Passed |
| Final immutable passport ancestry [3,2,1], restored Draft, AR/EN | Passed in `.venv/b3-passport4/`, zero page errors, two additional screenshots |

Operator labels, actions, lifecycle messages and qualification warnings are bilingual. User-authored content, machine JSON field names, identifiers, digests and technical policy tokens remain untranslated and displayed LTR intentionally. This report does not claim a full translation audit of unrelated legacy pages or all assistive-technology platforms.

## Defects and corrections

| Finding | Correction and evidence |
|---|---|
| PostgreSQL JSON containment combined with arrow operators was parsed as an invalid boolean-arrow expression. | Parenthesized both JSON operands in the SQL ceiling guard; focused and full regressions passed afterward. |
| Technical finalization must satisfy SQL evidence checks in transaction order. | Terminal task/usage flushed first, terminal run next, employee technical state last. Recovered and normal real-worker runs passed. |
| The legacy AgentVersion trigger must return NEW on update for nonmanufactured records. | Legacy behavior preserved; full prior-99 suite remains passing. |
| First browser harness counted Next.js's empty route-announcer alert as a product error. | Harness now rejects nonempty alerts, preserving actual error detection. This was a test issue, not an HTTP-access blocker. |
| Target employee selector had no exact accessible name once options were present. | Added explicit bilingual aria-label. The committed Playwright helper now selects it and verifies typed mission survives refresh before saving a new revision. |
| A passport needed stable version ancestry without future changes rewriting older passports. | Added current-to-ancestor version IDs/digests and restore pointers; three-version API/UI checks and unchanged old-passport assertions cover it. |
| Two diagnostic lab stop commands exceeded pg_ctl's default wait during Windows I/O/checkpointing. | Both clusters later verified cleanly shut down. Subsequent launchers use a bounded 300-second shutdown wait. No server process was force-killed for cleanup. |

## Remaining conditions and handoff

The inherited A independent recovery condition is still **OPEN / BLOCKED for production promotion**. The user previously declined creation of another Windows recovery account. B3 does not claim restoration independently of the original Windows profile, and same-machine encrypted backups remain vulnerable to device loss. Separate authorization and successful independent recovery proof are required before any operational promotion.

B3 results establish technical manufacturing only. Professional qualification, certification, employment readiness and operational activation remain outside scope until a separately authorized B4. No B4 work is authorized by this report. Existing grants require explicit assignment of B3 capabilities; no automatic grant migration is performed.

Final shutdown was verified with `pg_controldata`: **all 11 initialized B3 clusters cleanly shut down**, including diagnostic runs. Host loopback probes found no listeners on 3011/8011. Remaining initialization-password files: **zero**. No cluster or original file was deleted. Local `shutdown-evidence.json` records the checks. The original checkout and the B2 worktree have no tracked changes.

Protected remote heads were checked before publication and remain:

| Protected reference | Unchanged commit |
|---|---|
| master | `71ec86ceea115e7a849017252c7657a6ea639c32` |
| codex/runtime-hardening | `1007cda3272dbef1be71263225589adc65147527` |
| codex/multi-company-isolation | `e8d25cc91fc2a452bc5279ea340e3f0999806c04` |
| codex/factory-core-operations | `1f09c46a09180f630e94de6c4a76a043ab332ce0` |

Only the B3 source/test commit and the three formal reports are delivered. A staged-file scope check excluded lab artifacts and a sensitive-marker scan found no credential material in the added source/test lines. No backups, screenshots, credentials or synthetic records are included. The requested PR is Draft, targets B2, and is not to be merged.

**Final assessment: APPROVED WITH CONDITIONS.** Await the user's B3 review and approval; production promotion remains blocked by the independent A recovery condition. Stop before B4.
