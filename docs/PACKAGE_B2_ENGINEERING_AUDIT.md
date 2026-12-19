# Package B2 — Engineering audit

Product code revision: `97c7cb2bdd1e32d0952d9fcadf1b5c8f5828d3d0`.

This audit describes the B2 implementation. Actual evidence and the acceptance decision are recorded separately in PACKAGE_B2_ACCEPTANCE_REPORT.md.

The approved base is e8d25cc91fc2a452bc5279ea340e3f0999806c04. Development uses a separate worktree and codex/factory-core-operations. Baseline verification uses a newly initialized PostgreSQL cluster with a dedicated nonadministrative factory_os_tester role and factory_os_test database. Production connections and original workspaces are excluded.

The reviewed baseline provides company memberships, immutable assignments, pinned agent versions, fenced task leases, approval digests, bounded per-task budgets, isolated workspaces, and CompanyMemory. Organization, Department, Team, Position, Skill, SkillVersion, ModelProvider and ModelConfiguration remain reusable records. Legacy AgentSkill and agent-level reporting cannot establish internal unit authority.

B2 distinguishes INTERNAL_FACTORY from existing CLIENT_COMPANY scopes. Only an explicit owner transaction initializes the singleton. Client API paths reject the internal discriminator. Unit metadata and placements refer to existing organizational records and company assignments. Capabilities are scoped and checked by the server and runtime. Version review and scoped grants precede knowledge or skill prompt insertion.

Resource reservations must lock all applicable policy and period rows in a consistent order. Each action is identified by task, execution, lease generation and action kind. Settlement preserves the original UTC period, uses fencing, and retains conservative consumption after an unknown outcome. Token accounting and concurrency are separate from unknown monetary estimates. No default price or paid provider is authorized.

The required evidence includes INIT, ORG, ACCESS, KNOWLEDGE, SKILLS, BUDGET, RUNTIME, DB, UI and SAFETY. The acceptance report identifies completed and missing checks individually. The independent Windows recovery condition from Package A remains open and does not authorize a production upgrade.

## Baseline and reuse decisions

The two supplied B2 specifications and the required A/B1 implementation, recovery, acceptance and closure documents were reviewed. The pre-change baseline passed **51 tests, 6 warnings in 88.27 seconds** on a fresh isolated PostgreSQL cluster. Ordinary integration tests substitute model responses only; real Windows/Ollama evidence is separate.

| Reviewed baseline | B2 decision |
|---|---|
| Managed company service and migration 0009 | Reuse B1 context, memberships, pinned assignments and workspace isolation; add a discriminator, not another tenant engine |
| Organization/Department/Team/Position and organization v1 | Reuse backing IDs with scoped metadata and database guards; keep broad legacy APIs owner-only |
| Factory/FactoryVersion | Preserve their technical SDK meaning; they do not confer internal organization authority |
| Task/queue/lifecycle/worker | Reuse leases, approval digests, fencing, cancellation and effect journal; add hooks at existing checkpoints |
| ResourceBudget and task budget | Preserve A/B1 task caps; add cumulative accounting without replacing them |
| CompanyMemory, Skill/SkillVersion and skill service | Reuse content storage; require scoped review and explicit version grants; exclude legacy Memory/AgentSkill |
| ModelProvider/ModelConfiguration/ModelGateway | Reuse discovery/generation with an explicit local Ollama policy and no paid fallback |
| AuthGate/AppShell/company workspace | Preserve sessions and client contract; add shared AR/EN controls and a separate Factory HQ |

## Findings and corrections

1. No internal singleton existed. 0010 adds an immutable type and a partial unique index. Initialization is owner-only, transactional and serialized; no migration/startup seeding occurs. A colliding historical organization is rejected, never repurposed.
2. Agent-level organizational history cannot authorize scoped assignments. Compound keys and typed immutable parents guard factory placement. Transfers end the old assignment and require new terms; no private source instructions, grants, memory or budgets are copied.
3. Owner/operator alone cannot express departmental authority. Explicit scoped capability grants now protect list and direct-ID reads, changes, audit, approvals and runtime. Grant administration remains owner-only; factory grants never confer client membership.
4. Reviewed references need both pinned content and live revocation. Scope/digest/grant checks precede insertion and subsequent runtime checkpoints. Revocation during generation prevents publishing the public task result while retaining usage. Knowledge-read permission is also revalidated.
5. A factory reservation ownership reload under `autoflush=False` discarded pending A token/iteration counters. The real crash experiment exposed a ledger/ModelUsage difference. Flushing under the already-held fenced task lock before the reload fixes it; a dedicated recovery regression protects the counters.
6. Settling a tool must not free the execution slot between actions. Live execution ownership now retains concurrency until finish/lease loss; outstanding action reservations and active execution counts are separate projections.
7. Separate foreign keys cannot prove that a reference use or reservation belongs to the supplied execution. Database guards now bind execution/task/assignment/reference ancestry, validate reservation period scope and prevent reservation context rebinding. These complement runtime fencing.
8. Windows port 3000 was occupied by an unrelated application's Next.js process. It was left untouched. One loopback-only origin setting now drives CORS and write-origin checks, preserves existing defaults and permits isolated port 3008. Tests reject wildcard/external/ambiguous origins.
9. PostgreSQL 18 reformats seven enum-array CHECK cast expressions on restore. The local comparator narrowly canonicalizes that observed ASCII enum cast form while comparing full row fingerprints, all other definitions and trigger definitions. Constraints were not weakened.
10. Actual browser testing exposed a nested React Form component whose identity changed during background loads and erased in-progress fields. A stable top-level component now retains drafts across ordinary refreshes and clears them on unit changes. A committed Playwright regression verifies retention, real submission and cancellation.
11. Assignment-private references were rejected because SQL/API ancestry omitted the assignment unit itself. The correction admits that exact assignment and retains sibling-assignment denial, including within the same department. Placement and unit guards also serialize and reject cross-kind ID aliases in both insertion orders, and require assignment-unit parents to match immutable placements. The regression exercises the actual prompts and direct SQL writes.

## Accounting and database design review

Admission locks the fenced task, the policy advisory lock, budget rows in stable order, then UTC period rows. Every applicable limit must pass in one transaction: `consumed + reserved + proposed <= token_limit`, plus enabled tool and concurrency caps. No lock spans a model call. Larger actual usage is retained in full and prevents later admissions.

Reservation identity is task/execution/generation/kind. Settlement is idempotent and fenced, preserves original periods and retains conservative unknown charges. Completed effects are reused without repeat charges; an unknown effect fails for reconciliation. Root aggregation must be counted once, not added again to child totals. Optional immutable prices use Decimal, currency, units, source and validity; missing prices remain unknown. There is no fabricated invoice or hard monthly elapsed-time limit.

Migration 0010 contains fixed DDL after unchanged 0009, adds 13 tables and no operational seed data. Historical companies gain CLIENT_COMPANY without changing their prior fields. A populated downgrade refuses rather than destroying history. Explicit initialization creates seven editable departments with no employees.

All test connections target verified isolated clusters and restricted factory_os_tester/factory_os_test credentials on nonproduction loopback ports. No original factory_os connection/migration is authorized. Isolation is application-level plus relational constraints, not RLS or protection from trusted database/Windows administrators. Same-device storage and the open A independent-Windows recovery condition remain production limitations. B3 and subsequent packages are outside scope.
