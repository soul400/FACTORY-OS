# Package B5.1 — Engineering audit

**Base** codex/workforce-management-coordination at dd88cd264a6788cad75b8c86cfc7d4cbca4cb8ac, Draft PR #6. Alembic reported 0013_coordination. A separate worktree and development branch were created. Reviewed the local Strategic V2 master and twelve sections, the twenty package documents and the corresponding implementation paths. No access to production is needed to audit migration source.

## Baseline before product changes

Unified Windows pytest on the unmodified reference passed 142 cases, 18 warnings, 785.09 seconds. The (classname, name) set exactly matched the union of the prior 140-case run and the two separately executed boundary tests. A local baseline_ids.json and JUnit were saved before edits. Coverage included runtime and unit controls, company isolation and migrations, 40 factory operations cases, 13 Foundry, 21 Academy and nine coordination cases plus legacy gates and configuration. Test counts alone do not prove interaction or production capacity.

## Evidence and decisions

| Site | Finding | B5.1 response |
|---|---|---|
| core/workforce/schemas.py, core/academy/schemas.py, apps/api/routers/coordination.py | Free-text job criteria, framework-local codes and textual seat intersection could equate different frameworks. | Introduce scoped immutable definitions, explicit directional equivalence and two independent legacy bindings. Retain original B3/B4 contents and B5 history. |
| core/workforce/models.py and core/academy/models.py | Job versions and Academy definitions have different owners and purposes. Certificates already have evidence manifests. | Reference existing records, never import their codes or copy a certification. |
| core/factory/models.py FactoryReference | Version pin and review already exist. They carry no general right to transfer. | Reference digest-bound knowledge with separate classification decisions. No exporter. |
| apps/api/routers/factory_v2.py accessible_units | Repeated per-capability queries were measured. | Batch unit grants for the read response only, retain live server authorization on mutation. |
| apps/api/routers/coordination.py board | Per-row history and authority reads. | Batch event reads, paginate returned details, compute metrics on the full unit. Unbounded internal history and passport cost remain. |
| apps/api/routers/managed_companies_v2.py | Task and audit listings already limit to 100. Ordered retrieval for one tenant scanned extra entries. | Add composite indexes without changing tenancy predicates. |
| core/factory/resources.py | Active slot calculation loads reservations and admission uses an advisory lock. | Keep accounting and fencing semantics. No demonstrated safe lock split. |
| core/orchestration/service.py and queue.py | Dependency edits load the graph under a global advisory lock. SKIP LOCKED claim uses global priority and creation time. | Do not infer fairness or modify lock domains. Track tenant queue age during synthetic runs. |
| apps/worker/runner.py | Claim log included free-text title. | Record task ID alone. This does not establish universal redaction of arbitrary free text. |

## Limits

Local synthetic evidence does not establish scalability guarantees, row-level security against administrators, direct proof of production service permissions, or independent Windows-profile recovery. No real companies, client billing, talent ranking, cloning or workflow execution changes. A recovery remains open and prevents promotion. The protected base remains unmerged.
