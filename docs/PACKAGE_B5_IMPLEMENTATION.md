# B5 — Digital Workforce Management & Coordination

## Scope and ERD

The FastAPI router apps/api/routers/coordination.py uses SQLAlchemy models in core/coordination.py and PostgreSQL. The factory-hq page mounts Coordination.tsx for the selected unit. All writes are administrative. Existing B2 organization controls create actual units. A Team snapshot describes proposed seats and optional nominations within one unit. A Plan describes stages, goals and resource estimates. A Workflow describes an ordered design. They share the same version and review protocol. No plan calls a workflow.

~~~mermaid
erDiagram
 FactoryUnit ||--o{ CoordinationRevision : scopes
 User ||--o{ CoordinationRevision : authors
 CoordinationRevision o|--o| CoordinationRevision : supersedes
 CoordinationRevision ||--o{ CoordinationEvent : records
 User ||--o{ CoordinationEvent : decides
 CoordinationRevision ||--|{ EmbeddedStep : contains
 EmbeddedStep }o--o| EmployeeRevision : nominates
 EmployeeRevision ||--o{ AcademyEnrollment : assessed
 AcademyEnrollment ||--o| AcademyCertificate : certified
~~~

EmbeddedStep is part of a JSONB snapshot. Nomination scope is trigger-checked. Neither a task nor a company assignment is created. Manufacturing stays Draft and employment stays NotAuthorized.

## Permission matrix

Every new template includes coord.read. Existing grant ancestry and explicit owner grant management apply. No existing grant receives an extra capability.

| Template | Additional rights |
|---|---|
| coord_author | coord.plan and coord.workflow authoring |
| coord_manager | coord.team, coord.kpi, foundry.read and academy.read |
| coord_reviewer | coord.review for teams, plans and review gates, coord.design_review for workflows, foundry.read and academy.read |
| coord_approver | coord.approve, foundry.read and academy.read |
| coordinator | coord.coordinate for administrative events |
| coord_observer | coord.kpi |
| coord_auditor | audit.read for actor attribution, including the existing B2 audit capability |

Only personal-data readers with both Foundry and Academy read rights see nomination identifiers and qualification projections. KPI access by itself does not confer these rights. Review templates include existing scoped passport access. Do not grant them solely to view a dashboard. Audit readers see actor IDs. Ordinary readers see scoped decisions and notes.

## HTTP contract and transitions

Base path /api/v2/factory/coordination/{unit}. Authenticated session cookie and existing trusted-origin policy apply. Select an internal department or team. Send JSON without user or company fields.

| Method and suffix | Request and response |
|---|---|
| GET on base | as_of, records with body, state, version, effective flag live, actions and event history, authorized kinds, personal flag, notifications and optional metrics |
| POST /drafts | UUID request_id also identifies the revision. kind Team/Plan/Workflow, title, objective, reason, optional previous UUID, optional nonnegative estimate_tokens and 1–50 steps. Returns 201 with id. |
| POST /{identity}/events | UUID request_id, next integer seq, 1-based step, action and note. Returns 200 with id. Exact replay returns existing event. |

Step fields are title, role, responsibility, competencies (1–20 unique codes), optional candidate revision UUID for Team only, deliverable, validation text, gate Review or Approval, optional ISO due date and integer after. Zero means independent. Otherwise after must be a smaller positive step number. A single predecessor per step permits branching without cycles. Validation text is reviewed by humans, never evaluated as code.

Draft → Submit by author → Review by another account → Approve by a third account. Reject is available at either review stage. State values identify the last lifecycle action. Changes create successor drafts with reasons and no inherited approval. A revision lock, unique successor and unique event sequence serialize concurrent edits. Creation retries should retain request_id. An identical committed request returns the same ID. A competing insertion can return conflict.

After approval a coordinator records Progress, Handoff, Escalate, Decision, Change, Cancel, Block/Resolve, Risk/CloseRisk and RequestReview. A different reviewer or approver according to the step gate records Accept, excluding the author and requester. Complete requires an accepted output, completed predecessor and no open risk or blocker for that step. Completion records human acknowledgment only. The board derives unit notifications for pending decisions, open blockers, risks and outstanding reviews on refresh. No external delivery occurs.

401 indicates missing authentication, 403 denied scope or action, 409 stale state or integrity conflict, 422 invalid input. No execute, run or delegate route exists. Actions are computed by the server and revalidated on POST.

## KPI dictionary

All indicators are projected at GET time (as_of UTC) for exactly the selected unit. Source tables are coordination_revisions and coordination_events unless noted. The most recent approved revision per series is effective until a newer approval or cancellation. No lifetime totals or operational performance scores. Numeric counts of an empty set are zero. Undefined ratios, unavailable estimates and unmatched actuals are null. No KPI permission returns null for the entire metrics object.

| Field | Definition, source and formula |
|---|---|
| progress | completed / milestones for effective Plans, null with no milestones |
| completed, milestones | Count of Plan steps with Complete, and all effective Plan steps respectively |
| readiness | Team seats with all required codes covered / all effective seats. Includes vacant seats in denominator. |
| coverage | Sum of matched required codes per seat / all seat requirements. Match exact codes with passed competency evidence on currently Qualified Academy records for the nominated revision. |
| validity | Nominations with at least one currently Qualified certificate / nominations. No nomination means null. All three Team ratios are null without both passport permissions. |
| estimate_tokens | Sum of effective Plan estimates in tokens, null for no plans or any missing estimate |
| actual_tokens | Always null. No approved plan-to-execution linkage exists. Never attribute unrelated ledger consumption. |
| pending | Latest revisions submitted or reviewed and awaiting the next human decision |
| reviews | Effective steps with RequestReview and no Accept |
| risks, blockers | Effective steps whose last risk or blocker transition respectively is Risk or Block |
| reviewed | Effective steps with an independent Accept record |

## Migration and operations

0013_coordination follows 0012_workforce_academy. Install only on an independently initialized laboratory cluster. No earlier migration changes, grant backfill, task dispatch, budget write or legacy data adoption. A populated downgrade refuses. Quiesce lab writers, take a consistent custom format dump and restore to a separate empty database. Compare row multiplicities, constraints, functions and triggers before any cutover decision. Preserve the failed instance and newer history. An empty downgrade removes only the two new relations and guard. Never apply this procedure to production under B5 authorization.

The browser regression in tests/ui/coordination_browser.py expects a harness with an isolated synthetic API session, local server, fresh account names, in-memory bootstrap credential, SQLAlchemy lab engine and local screenshot directory. It is separate from pytest collection. No secret, browser profile or database artifact belongs in Git.
