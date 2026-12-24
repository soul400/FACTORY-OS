# Package B3 — Digital Workforce Foundry

## Architecture

B3 adds professional design and manufacturing within Factory HQ. It uses the existing A/B1/B2 runtime and budget engines. It does not professionally certify employees, activate manufactured employees for ordinary work, create a business project, or implement B4–B6.

`core/workforce/models.py`, `schemas.py` and `service.py` implement the scoped domain. `apps/api/routers/workforce_v3.py` exposes `/api/v2/factory/foundry`. `WorkforceFoundry.tsx` supplies the seven live API-backed panels in `/factory-hq`, with Arabic RTL and English LTR.

## Records and immutable versions

| Record | Responsibility |
|---|---|
| JobFamily | Scoped bilingual catalog grouping with an explicit archive decision. |
| ProfessionalJob / JobRevision | Stable job identity plus numbered immutable professional specifications and digest. |
| JobBlueprint / BlueprintRevision | Stable reusable blueprint plus exact job revision, local model policy, six runtime ceilings, tool permissions, autonomy, input/output contract, human review and future B4 requirements. |
| BlueprintReference | Exact portable skill/knowledge FactoryReference ID and digest, scoped to the blueprint. |
| ManufacturedEmployee / EmployeeRevision | Existing Agent and immutable AgentVersion references, organizational placement, exact blueprint/configuration digest, preceding/restored revision and technical state. |
| TechnicalValidation | Exact revision/agent/company/assignment/task binding, technical contract result and terminal evidence. |
| FoundryDecision | Append-only actor, scope, target, action, reason, digest and time. |

Existing tables gain `agents.manufactured`, `tasks.foundry_revision_id` and `company_assignments.technical_validation`. All default to the legacy behavior. Generated schema DDL is frozen inside migration 0011 rather than importing future application ORM definitions during upgrade.

Blueprint states are Draft → PendingReview → Approved/Rejected, with Approved → Revoked. A new blueprint revision needs a new explicit review. Approved revisions stay pinned; later revisions do not repoint employees.

Employee technical states are Draft, Configured, PendingTechnicalReview, TechnicallyValidated, ValidationFailed, Suspended and Archived. Configuration and review are explicit, reasoned, digest-bound operations. Resume returns to Configured. Material changes and restore append a new Draft and require a new technical check. Suspended/archived records cannot start or complete a new authorized validation. Archived historical evidence is retained.

## Authority and runtime

Capabilities: `foundry.read`, `foundry.design`, `foundry.review`, `foundry.validate`. The new workforce_designer and technical_reviewer role templates are separately granted. Existing grants are not backfilled. A technical reviewer receives no ordinary task execution permission. Existing trusted owners may explicitly review their own synthetic configuration; non-owner authors cannot self-review even if holding both design and review capabilities.

Manufacturing and preview require an approved blueprint in the unit's ancestor chain, read authority over its source, a current local Ollama policy and valid approved reference digests. Configured tools/permission classes and all six limits can only narrow the blueprint. Inherited factory task-token ceilings also apply. Position binding uses the existing organizational position node.

A technical run creates a marked assignment/placement and a normal queue Task, then stores FactoryTaskAuthority and TechnicalValidation in the same transaction. The runtime verifies that exact ticket, latest revision, technical assignment, current authority and pinned policy at checkpoints. A temporary in-memory effective agent lets the existing runtime execute that one model-only check; the stored Agent never becomes Active. No requested tool, parent task, external publication or ordinary execution permission is granted by the check.

The ordinary worker reserves A and B2 resources before model inference. Output checks cover nonempty/bounded text, required terms and optionally JSON object keys. Finalization is idempotent, accounts for task cancellation/failure, and records a technical pass only after terminal task and actual usage evidence are persisted. Unknown/uncertain usage and lease recovery retain the existing conservative resource semantics.

Passports include the exact job/blueprint/AgentVersion IDs and digests, professional identity, limits, technical checks and decision history. Immutable predecessor/restore pointers and an ancestor-only version history let a viewer inspect lineage without future revisions rewriting old passports. They always mark professional qualification NotQualified with B4 required. Reference metadata is permission-checked, provider credentials are never returned, and raw generated output is only available from the scoped validation endpoint with current reference-read authority.

## API and interface

The router provides scoped paginated catalog/blueprint/employee/validation lists; family metadata and archive; job and blueprint revisions; digest-bound blueprint review; approved ancestor blueprint/reference choices; inference-free preview; employee create/revise/restore/compare; digest-bound lifecycle; passport; governed validation start/details/cancel.

The HQ interface exposes job catalog, blueprint designer, employee builder, directory, comparison/restore, technical dashboard and passport. Unit changes remount the foundry, abort prior loads and clear prior detail panels. Forbidden actions are hidden by capability while the API remains authoritative. Forms are stable across background refreshes and use real API mutations.

Technical JSON, IDs, digests and schema field names are intentionally displayed LTR for inspection. These machine field names and user-authored professional text are not translated; operator-facing labels, errors, lifecycle names and qualification warnings support both languages.

## Migration, rollback and acceptance

Run the existing migration workflow only against an authorized isolated database. 0011 does not seed or adopt existing agents. Before any eventual production migration, obtain separate approval and satisfy the earlier recovery gate. A populated downgrade is deliberately blocked; recovery from a verified pre-upgrade backup is the safe rollback route, not deletion of B3 history.

See `PACKAGE_B3_ENGINEERING_AUDIT.md` for design findings and `PACKAGE_B3_ACCEPTANCE_REPORT.md` for the final tested code revision and actual evidence. Local labs, credentials, screenshots and database dumps are excluded from source control.
