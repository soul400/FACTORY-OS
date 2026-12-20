# B5 engineering audit — Digital Workforce Management & Coordination

The exact source baseline is B4 5f921ae4b3ab477b3fa83f47d6e6a981c88c4aeb. The adjacent readiness report is an unchanged historical draft. The subsequent authorization resolves its scope questions in favor of administrative planning with nominations, explicit resource estimates and human decisions. No agent dispatch is authorized. The earlier A and B1–B4 acceptance conditions remain in force.

## Reuse and isolation decisions

| Inspected boundary | Decision and residual exposure |
|---|---|
| infrastructure/database/models.py Team, CompanyWorkflow, CompanyKPI and Task | No adoption. Legacy workflows are executable, legacy KPI values are mutable and a queued Task is consumable by a worker. None can represent an administrative approval safely. |
| core/orchestration/service.py and factories/virtual_company/service.py | Keep managed executive-plan rejection, legacy workflow lookup, and dependency machinery unchanged. B5 does not call these services. The legacy owner still has unrelated legacy capabilities. |
| apps/api/main.py and core/factory/service.py | Scoped route middleware authenticates the session. Every operation authorizes a real internal unit. Extend the existing registry after legacy role templates are constructed to avoid implicit grants. Explicit author, reviewer and approver separation applies to the owner. |
| B2 FactoryUnit, FactoryGrant, resources and audit | Reuse hierarchy and existing grant ancestry. One administrative team definition is a set of seats in the selected department or team. No new organization, placement, task authority, resource reservation or model configuration. |
| B3 EmployeeRevision and B4 passport | Nomination references a same-unit exact revision. Require latest active technical validation at nomination and pre-approval checks. Read current qualification via the Academy service. Return no evidence, final prompts, answers or assessment outputs. A nominee need not be professionally qualified. |
| 0012 Academy migration and runtime | Preserve all ticket, deferred trigger, lease, accounting and cancellation paths. No new execution purpose or worker process in B5. No independent model judge. |

## Why two new relations

An immutable revision captures the whole ordered administrative document with its version, actor and scoped parent. A typed, bounded JSON snapshot keeps steps and predecessor numbers local to that revision. There are no global step IDs to join across tenants. A second append-only event stream separates progress from document content and provides serialized decisions, handoffs and review requests. Status, notifications and indicators are projections, so no writable score or parallel approval engine for tools exists.

## Security review and limitations

- Session actor and factory company are server-derived. Strict input models reject extra fields. Database scope keys, predecessor validation and immutable-history triggers supplement service checks. Direct database administrators remain trusted. Trigger checks do not implement the entire application role policy or replace RLS.
- Human free text is visible to readers of the unit. No attachment, memory export, external notification transport or credential field is implemented. Operators must not paste private material into shared notes. Handoffs and escalations are recorded messages, never privilege changes.
- A successor freezes updates to the predecessor immediately. An earlier approved version remains in the effective KPI cohort until replacement approval. A rejected successor can be revised again. Changing content requires a new version and new independent decisions.
- The board reads complete history for one unit. Lists, event history and repeated passport queries need pagination and load measurements before large deployments. No production latency claim. Role revocation during concurrent long reads and multi-window session replacement need further stress testing.
- B4 qualification is specific to a program and revision. Code matching across valid programs is an administrative indicator only. Namespaced competency equivalence and minimum-level comparisons would need a reviewed taxonomy. No professional recertification or employment decision follows from a percentage.
- Package A independent Windows-profile recovery remains OPEN. Same-machine synthetic restore cannot close it. No real migration, production promotion, merge, B6 or commercial work is authorized.
