# Package B2 — Core Factory Organization and Resource Management

Base: `e8d25cc91fc2a452bc5279ea340e3f0999806c04`. Branch: `codex/factory-core-operations`. The acceptance report records the tested code commit and final evidence.

Product code revision: `97c7cb2bdd1e32d0952d9fcadf1b5c8f5828d3d0`. Documentation is published in a subsequent documentation-only commit so this immutable code reference remains unambiguous.

This package establishes internal administration. It does not create a business project, produce qualified employees automatically, train models, deploy employees to clients or install a desktop application.

## Data model

```mermaid
erDiagram
  VirtualCompany ||--o{ CompanyAssignment : contains
  VirtualCompany ||--o{ FactoryUnit : scopes
  Organization ||--o{ Department : contains
  Department ||--o{ Team : contains
  Department ||--o{ Position : defines
  FactoryUnit ||--o{ FactoryUnit : immutable_parent
  FactoryUnit ||--o{ FactoryGrant : authorizes
  User ||--o{ FactoryGrant : receives
  CompanyAssignment ||--|| FactoryPlacement : places
  FactoryUnit ||--o{ FactoryPlacement : hosts
  CompanyAssignment ||--o{ Task : executes
  Task ||--|| FactoryTaskAuthority : requester
  FactoryUnit ||--o{ FactoryReference : reviews
  CompanyMemory ||--o| FactoryReference : knowledge_revision
  SkillVersion ||--o| FactoryReference : skill_revision
  FactoryReference ||--o{ FactorySkillGrant : pins
  CompanyAssignment ||--o{ FactorySkillGrant : receives
  FactoryReference ||--o{ FactorySkillUse : inserted_reference
  AgentExecution ||--o{ FactorySkillUse : uses
  FactoryUnit ||--o| FactoryBudget : limits
  FactoryBudget ||--o{ FactoryPeriod : accounts
  AgentExecution ||--o{ FactoryReservation : reserves
  FactoryReservation ||--o{ FactoryLedger : journals
  FactoryPrice ||--o{ FactoryReservation : optional_price
  ModelConfiguration ||--o{ FactoryModelPolicy : selects
```

The internal scope ID is its root FactoryUnit ID. Department/team/position metadata reuse existing backing IDs; assignment metadata reuse CompanyAssignment IDs. Placements are immutable. A move creates new terms/placement and leaves tasks, memory, workspaces and consumption on the original assignment. B1's one active assignment per agent/company contract remains intact.

References store immutable digest/source/version, review state Pending/Approved/Rejected/Revoked, author/reviewer and timestamps. Content remains in CompanyMemory or SkillVersion. FactorySkillUse logs both knowledge and skill insertion (distinguished by reference kind); it is not proof of professional mastery. Imported manifests are bounded text, never executable dependencies.

Trust is the explicit human-review state of a pinned revision, not an automatically invented confidence score; even reviewed text remains untrusted reference input to the model. Knowledge/skill revisions, scopes and tool grants remain separate controls.

## Scoped authority

All capabilities apply only to the granted unit and descendants. Only the trusted installation owner initializes the factory and manages application accounts/grants.

| Role | Capabilities |
|---|---|
| owner | All factory operations and explicit initialization/account/grant administration |
| factory_admin | All declared capabilities except resource writes and reference review; internal scope only |
| hr_manager | Organization read, workforce read/write |
| department_manager | Organization/workforce read, task read/execute/manage, knowledge read/write; department scope |
| team_supervisor | Same operational capabilities as department manager; team scope |
| reviewer | Skill/knowledge read and reference review; ordinary authors cannot approve their own revisions |
| resource_manager | Resource read/write, without knowledge access |
| operator | Task read/execute and knowledge read |
| auditor | Organization and audit read |

Role grants expand into capability rows that are individually revocable and checked live. No role inherits client memberships or installation-owner powers. Assignment tools are intersected with pinned/live agent permissions; skills cannot add tools or bypass approval. Broad legacy APIs remain owner-only for ordinary users.

Task and workforce action authority is evaluated at the employee's department/team placement. Give the corresponding operational capability at that placement or an ancestor; a grant on a position/assignment node does not authorize operations on its parent. Assignment nodes also provide dedicated reference and resource-policy scope.

## API contract

All routes are under `/api/v2/factory` and derive the singleton server-side. Existing session authentication applies. Factory payloads reject extra input; OpenAPI provides schemas. Denial uses 403/404, lifecycle/relational conflicts 409, validation 422 without reflecting sensitive input.

| Group | Operations |
|---|---|
| status/initialize | GET status; owner POST initialize with positive root token/concurrency caps; idempotent under repeated/concurrent requests |
| organization | GET chart/units; POST typed unit; PATCH names/purpose/archive; immutable parent/kind/identity |
| access | Owner GET/POST accounts and grants; POST revoke; passwords hashed and omitted from responses |
| workforce | GET assignments/templates; POST hire/move/end with reason and explicit new transfer terms |
| knowledge/skills | GET references; POST knowledge/text import; GET reference detail; digest-pinned review; explicit version grants/revoke |
| models | GET/PUT verified local Ollama policy backed by ModelProvider/ModelConfiguration |
| resources | GET/PUT budgets; GET usage/reservations/ledger/reconciliation; GET/POST optional documented prices |
| operations | GET scoped audit/tasks/approvals; POST task/cancel/retry and digest-bound approval decision |

Ledger/audit use stable-ID pagination (`after`, bounded `limit`), not chronological UUID semantics. Authenticated responses use no-store. HQ resets/aborts stale fetches on unit/session changes; server filtering remains authoritative.

## Accounting invariants

The root budget must exist before internal execution. Descendant policies restrict rather than add allowances. Policies support factory, department, team and assignment scopes, UTC-month tokens, optional monthly tool calls and concurrent executions. A/B1 per-task limits remain active. Lowering a cap preserves all history and blocks further admission where necessary.

Admission atomically locks/checks every applicable scope before any new model/tool action. Reservation identity is task/execution/generation/kind; period IDs are immutable. Settlement is once-only and fenced. The original UTC period survives month changes and recovery. Unknown consumption remains conservative UNCERTAIN; a stale worker cannot settle. Root totals must not be summed again with child totals. Period `active` describes outstanding actions; `active_executions` separately retains execution slots between tool/model actions.

Actual, estimated, reserved and uncertain amounts are distinct. Reconciliation compares ModelUsage against the ledger. Optional documented immutable Decimal prices pin currency/unit/validity/source; no price means null/unknown, including Ollama operating cost. No paid-provider policy or silent refund endpoint is enabled. No hard monthly execution-time cap is claimed.

## Migration and local configuration

0010 follows unchanged 0009, adds 13 tables and an immutable discriminator, and seeds no factory/employees/accounts. Existing records retain prior values and receive CLIENT_COMPANY. Compound keys and PostgreSQL guards enforce typed hierarchy, scope, placement, reference/grant/use ancestry and reservation context. Ledger/placement/price history is append-only. Downgrade refuses populated factory history; real deployment requires separately approved backup/restore/forward-fix planning.

Existing trusted web origins remain defaults. A lab may set `TRUSTED_WEB_ORIGINS` to a JSON list such as `["http://127.0.0.1:3008"]` for FastAPI. Only explicit loopback origins are accepted. Build with the intended `NEXT_PUBLIC_API_URL` (or existing local 8010 default), use matching listeners and verify both services before opening the browser. Do not disable firewall/auth/CORS or reuse an unrelated listener. Keep credentials in protected local configuration.

## Changes by file

| Files | Rationale |
|---|---|
| core/factory/models.py, __init__.py | Scoped metadata, authority, references, budgets, periods, reservations, ledger and prices |
| core/factory/service.py | Singleton, typed organization, scoped capabilities, reviewed context and live checks |
| core/factory/resources.py | Atomic monthly accounting, retained concurrency and conservative recovery |
| infrastructure/database/models.py | Scope discriminator and new metadata registration |
| infrastructure/database/migrations/versions/0010_factory_operations.py | Fixed additive DDL, relational guards and nondestructive downgrade policy |
| apps/api/routers/factory_v2.py | Authenticated factory management, review, resources and task APIs |
| apps/api/routers/managed_companies_v2.py | Exclude internal scope from client lists |
| apps/api/main.py | Register routes, scoped operator access, sanitized conflicts, no-store and shared trusted-origin setting |
| core/config.py | Validate explicit loopback origins, preserve defaults |
| core/companies/service.py | Reject client/internal crossover and revalidate internal task/reference authority |
| core/agents/runtime.py | Existing checkpoint/prompt/reservation/settlement hooks and denied-result suppression |
| core/orchestration/lifecycle.py | Settle unknown reservations in existing lease recovery |
| apps/web/src/app/factory-hq/page.tsx | API-backed HQ tree and workforce/access/reference/model/resource/task/audit forms |
| apps/web/src/lib/factory-i18n.ts | AR/EN fixed labels, states, fields and errors |
| AppShell.tsx, AuthGate.tsx | Shared language/session controls and scoped navigation |
| company-workspace/page.tsx | Affected fixed-state/error translation |
| tests/integration/test_factory_operations.py | Isolation, SQL constraints, review, accounting, fencing and lifecycle regressions |
| tests/integration/test_company_migration.py | Preserve 0008 legacy and explicitly validate 0009 managed data through 0010 |
| tests/unit/test_factory_configuration.py | Default/isolated origins and rejection cases |
| tests/ui/factory_hq_regression.py | Real browser regression for draft preservation, task cancellation and management forms; invoked by a separately authenticated synthetic lab harness, not backend pytest collection |
| Three PACKAGE_B2 reports | Decisions, contracts, actual evidence and limitations |

The historical 0008 test now expects the new head and excludes only the additive scope_kind from its historical comparison. Legacy-preservation and destructive-downgrade assertions remain; a separate test protects managed B1 data. No prior test is removed.
