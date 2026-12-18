# FACTORY OS — Package B1: managed companies and employee isolation

**Engineering decision (18 December 2026): B1 ENGINEERING PASS — OPERATIONAL ACCEPTANCE PENDING.**

This is the first independently testable slice of Package B, not closure of the entire package. It was developed on `codex/multi-company-isolation` from the exact Package A tree at upstream commit `1007cda3272dbef1be71263225589adc65147527`. The user authorized isolated development, **not production migration**. Package A's independent Windows recovery evidence remains BLOCKED; neither the deferred A upgrade nor any B upgrade is authorized by this report.

## 1. Engineering audit of the baseline

The existing platform already had reusable agents, immutable agent version snapshots, organizations, virtual companies, memory, permissions, approvals, a durable task queue and model usage. Those are retained.

| Baseline gap | B1 decision |
| --- | --- |
| A reusable agent identity was used to aggregate company execution statistics; the same identity could be used elsewhere. | An employment assignment links the agent and a pinned version to one managed company; usage follows the task's authoritative company context. |
| Company identity in an arbitrary task payload is not an authorization boundary. | Explicit relational company and assignment IDs are written by the scoped API. Legacy tasks remain unscoped; company and assignment context cannot be changed after task creation. |
| Agent-level memory and workspace paths are unsuitable when an employee serves two companies. | Separate company and assignment memories and per-assignment work directories. No automatic use of the old memory or skill context in managed execution. |
| Group-level operator access and legacy organization routes did not prove company membership. | Group owner retains administrative authority; operators require active membership of each managed company. Managers receive scoped administration. Old group-wide endpoints are owner-only and legacy views exclude managed tasks. |
| An unscoped parent/dependency or approval can defeat separation. | Database context constraints and scoped orchestration/approval routes. Approval digests include managed task context; action permissions are checked at runtime. |

## 2. Implementation

- Additive Alembic revision `0009_company_scope` after `0008_runtime_hardening`: managed company flag (false for all pre-existing companies), company memberships, employee assignments, company memories, task and audit company context. Foreign keys, unique active assignment and consistency constraints, and triggers reject cross-company task relationships and context mutation. A downgrade is refused while managed companies exist.
- Assignment: role, company-specific instructions, pinned reusable agent version, manager assignment in the same company, allowed tools/permissions and token/tool/duration task caps. A live global revocation can narrow the pinned grant. Employment may coexist in multiple companies; ending an assignment revokes its ongoing authority when checked. Atomic transfer ends the source assignment and creates a new destination assignment, without copying tasks or memory. The source history remains visible to its company.
- Runtime: managed task memory reads only that company and its own assignment. Workspace path is `companies/<company-id>/<assignment-id>` under the configured root with redirection checks; existing legacy paths remain unchanged. Current assignment authority is revalidated at execution checkpoints. Task limits take the smaller of system and assignment limits. Shared reusable templates and global system configuration are controlled by the trusted group owner.
- Governance: scoped task, cancellation, retry, dependencies, manager plans and human approval decisions; scoped audit events and task/model usage statistics. Estimated USD cost reflects recorded usage only, not an independent billing calculation.
- Human roles: FACTORY OS owner and organization-scoped operator/manager memberships; these are application accounts, not Windows accounts. Operator provisioning is owner-controlled, and request validation errors omit input values to avoid returning submitted secrets.
- Frontend: bilingual `/company-workspace` with real API company selection, creation (owner), hiring, tasks, knowledge, approval and analytics views. An operator is directed to the scoped workspace rather than group-wide navigation. Membership provisioning, transfer, manager plans and advanced assignment terms are currently API operations, not complete GUI flows.

### API namespace

The new routes live under `/api/v2/companies` (see the generated API schema and `apps/api/routers/managed_companies_v2.py`). Owner creates companies and provisions operators. Company subresources expose `memberships`, `assignments` (including end/transfer), `tasks` (including dependencies/cancel/retry), `plans`, `memories`, `approvals`, `analytics` and `audit`. Access to a resource in another company is denied even when its ID is known. A new scoped task is submitted with an assignment ID in the URL's company; an agent ID alone is insufficient. Ordinary operators cannot use the old owner-only group routes. A legacy owner can continue to use pre-existing functionality after migration in an approved test environment.

## 3. Executed engineering verification

All tests below ran in an isolated Linux development environment, Python 3.12 and real PostgreSQL 16.2 on localhost port 55491 in a disposable cluster, with an explicit `factory_os_test` database and dedicated role `factory_os_tester`. Model calls used the deterministic test adapter, not Ollama. No connection to the Windows operating database was used.

| Verification | Observed result |
| --- | --- |
| Package A regression before B1 | 41 passed |
| Full regression after B1 | **51 passed**, 0 failed, 0 skipped (24.18 s) |
| New B1 integration and migration tests | **10 passed** as part of the 51 |
| Python dependency consistency | `pip check` passed |
| Next.js production build | Passed; 17 static pages generated, includes `/company-workspace` |
| Fresh migrations | 0001 through 0009 succeeded on the test database |
| Upgrade from 0008 | Legacy records preserved; destructive downgrade with managed data refused; empty managed scope round-trip verified |
| Synthetic database backup and restore | `pg_dump` / `pg_restore` into independent `factory_b_restore`; matching row hashes in all **47 tables**, **14 synthetic rows**, matching **3 custom triggers** |
| Test services | Isolated PostgreSQL stopped at completion |

The B1 tests cover explicit membership and revocation, legacy bypass denial, shared agent with separate pinned context/memory/files/usage, cross-scope relationships and mutation via SQL, scoped manager plans, approval decision isolation, caps and live permission revocation, workspace redirect refusal, independent concurrent workers, validation secret handling, atomic transfer and migration compatibility. The existing Package A operator test was deliberately updated: an ordinary operator can no longer use the global agent listing; the scoped API remains accessible. The regression suite emitted five dependency/configuration deprecation warnings. No Windows-specific or real-model results are claimed.

## 4. Safe handoff / next engineering gate

Use only a separate development clone/worktree and an explicitly isolated test database. Keep the test role unable to access the actual `factory_os` database. Confirm the exact hostname, port, database, user and data directory before migrations or tests. Do not run a generic `alembic upgrade head` against an existing installation. With the isolated test database and explicit test connection configured using the Package A test contract:

- Run the complete pytest suite and production frontend build.
- Repeat on the user's Windows environment with a distinct local PostgreSQL cluster and synthetic fixtures, testing real Ollama through the API and worker.
- Create a synthetic sports editorial company and a second unrelated company; provision distinct test operators and assign one reusable agent to both. Verify both successful operation and cross-company access denials, budgets, approvals, file and memory separation, transfer and restart recovery. No live publication/sending tools should be enabled.
- Test isolated 0008-to-0009 upgrade, backup/restore, and the bilingual workspace in a real browser. Keep test archives local, never in Git. Report actual evidence, not predicted outcomes.

## 5. Explicit limitations / remaining Package B

B1 is an application-level company boundary backed by relational constraints; it is not a claim of database row-level security, physical database separation, or isolation from a trusted group owner, OS administrator or arbitrary direct SQL access. It shares the service process and reusable agent templates. No legacy company or task is assigned to a managed tenant automatically; such mapping needs an explicit, reviewed migration plan. Company-wide cumulative budgets and a verified model-pricing catalog remain separate work; B1 caps each managed assignment's task and attributes consumption. Department/team-level roles and knowledge controls, scoped skill import and usage policies, and company-specific workflows/KPIs/evaluations require further engineering (B2/B3). Managed execution deliberately excludes legacy skill and memory context until those controls are available. End-to-end GUI flows for remaining API-only operations, desktop packaging, Windows acceptance, real Ollama and sports-company pilot acceptance are not established here.

The exact Package A recovery blocker and production upgrade restrictions remain as documented in [PACKAGE_A_RECOVERY_VALIDATION.md](PACKAGE_A_RECOVERY_VALIDATION.md) and [PACKAGE_A_FINAL_CLOSURE.md](PACKAGE_A_FINAL_CLOSURE.md). Neither the real database, its legacy approvals, its user files, nor its archived backup was modified. Keep this branch separate and unmerged until review and further approval.
