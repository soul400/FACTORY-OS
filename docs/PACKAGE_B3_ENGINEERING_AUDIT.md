# Package B3 — Engineering audit

## Scope and baseline

The supplied Digital Workforce Foundry request authorizes B3 only. The starting point is `codex/factory-core-operations` at `1f09c46a09180f630e94de6c4a76a043ab332ce0`. Implementation is isolated in `codex/digital-workforce-foundry`; no operational migration or deployment is authorized.

The A implementation/closure/recovery documents, B1 implementation/acceptance/final closure, and B2 engineering audit/implementation/acceptance were consulted alongside the actual models, routers, orchestration, permission engine, runtime, references and resource ledger. The unchanged B2 baseline was executed before B3 source edits: **99 passed**, 9 warnings, 80.31 seconds, using a new PostgreSQL cluster and synthetic data. This establishes compatibility evidence, not production readiness.

## Findings and design decisions

| Existing component / risk | B3 treatment |
|---|---|
| Agent and AgentVersion already define executable identity and revisions. A second employee execution engine would diverge from governance. | ManufacturedEmployee and EmployeeRevision reference those existing records. Ordinary Agent rows remain compatible. |
| Legacy activation, safe testing, update and rollback can change an agent outside a new manufacturing lifecycle. | Manufactured origin is immutable. API/service checks reject those paths; PostgreSQL also prohibits operational activation and mutation of manufactured AgentVersion history. |
| B1 assignment snapshots and company workspace paths presume an Active agent. | A marked, model-only technical assignment and an exact validation ticket provide a narrow runtime exception. Persisted Agent status remains Draft. Ordinary assignments/tasks exclude the technical records. |
| B2 INTERNAL_FACTORY organization, grants and reviewed reference hierarchy already provide scope. | Reuse FactoryUnit/FactoryPlacement and FactoryGrant. Root/department/team visibility requires explicit foundry capability; employee placement is department/team only. No client company adoption. |
| Approved knowledge or skill content is not safe to reuse merely because it is in the same department. | Blueprint pins exact portable, approved FactoryReference revisions and content digests. Runtime filters to those pins and rechecks live approval, grants and model policy. Assignment-private references cannot enter portable blueprints. |
| A technical result can be misrepresented as professional qualification. | B3 has only seven technical lifecycle states. Passports always say NotQualified and B4 required. A successful terminal task and metered model usage are required before a technical pass is recorded. No Qualified, Certified or Active transition exists. |
| Mutable policy/configuration could invalidate an earlier result. | Changes append immutable AgentVersion/EmployeeRevision records. Restore creates a new Draft; it never copies a previous technical pass. Revoked references, archived catalogs or changed model policy prevent a fresh validation. Historical passports remain historical evidence. |
| Concurrent authors and worker finalization can corrupt numbering or cross-bind history. | Transactional parent locks, version uniqueness, composite scope foreign keys, state/history triggers, one open technical run per agent and a deferred task-ticket constraint. Finalization persists terminal task/usage and run evidence before changing revision state. |
| Model calls need the same execution accounting and crash semantics as normal work. | Existing queue/worker/leases, A limits, B1 assignment binding and B2 reserve/settle ledger are reused. No direct Gateway call from a B3 endpoint and no bypass through test_agent_safe. |
| Existing reference/organization grants must not silently acquire new authorities. | New role templates and foundry capabilities apply to explicitly created grants. Technical reviewer has no ordinary tasks.execute capability. Configuration authors cannot self-review unless the existing trusted owner role authorizes the explicit action. |

## Migration and operational boundaries

Additive Alembic `0011_workforce_foundry` follows the actual `0010_factory_operations` head. Ten new tables and three explicit origin/context markers are added; no catalog, employees, qualifications or historical reclassification are seeded. Populated downgrade refuses removal of manufactured history. Migration tests compare the pre-existing row projection while allowing the three new default markers.

All tests use disposable local PostgreSQL clusters with randomized ports, a restricted application role, synthetic application accounts and dedicated workspace roots. Cluster identity and absence of a database named `factory_os` are checked before test execution. No Windows accounts, original user files, old approvals or production data are modified.

The unresolved A recovery condition remains independent of this implementation: encrypted local backup was not proven restorable from another Windows profile because the user declined creation of a recovery account. B3 cannot close that condition or authorize production promotion. Same-machine backups remain vulnerable to machine loss.

## Verification record

The companion `PACKAGE_B3_ACCEPTANCE_REPORT.md` is the authoritative final record of executed tests, native worker interruption, Ollama calls, backup/restore and bilingual browser evidence. Intermediate failures are retained there; build success and HTTP availability alone are not treated as interactive UI acceptance.
