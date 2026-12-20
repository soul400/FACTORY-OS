# B5.1 — Implementation

The factory now requires reviewed, version-specific evidence before reporting mapped coverage. The change leaves B4 results, B5 plans and worker execution authority separate. The engineering audit explains the alternatives and the performance baseline records the cost of the reads.

## Data model

```mermaid
erDiagram
    Unit ||--o{ governance_revisions : scopes
    governance_revisions o|--o| governance_revisions : predecessor
    governance_revisions ||--o{ governance_decisions : receives
    governance_revisions }o--o{ governance_revisions : pins
    LegacyRevision o|--o{ governance_revisions : mapped_by
```

Unit and LegacyRevision denote existing logical sources. Pins cover framework membership, directed equivalence and source mappings. See [registry](PACKAGE_B5_1_COMPETENCY_REGISTRY.md) for exact resolution. The append-only decision stream separates reviewer action from author content. SQL triggers protect identity, digest and scope. Reads resolve current validity per request to avoid retaining a stale permission or approval across requests.

## HTTP contract

All paths below follow `/api/v2/factory/governance/{unit}`. Session authentication, current unit grants and applicable source rights apply. The [matrix](PACKAGE_B5_1_GOVERNANCE_MATRIX.md) describes separation of duties. Clients must refresh after a conflict and reuse a request ID only for the original operation.

| Method and suffix | Inputs and result |
|---|---|
| GET root | after and limit (default 40, maximum 100) return a scoped page and permitted actions |
| POST /revisions | Framework, Competency, Mapping, Equivalence or Classification payload with request_id and predecessor for revisions. Returns 201 on creation |
| POST /revisions/{identity}/decisions | request_id, state, reason and revision digest bind the decision to reviewed content |
| GET /mapping | origin, identity and step resolve a pinned professional requirement |
| GET /compare | source, value, target and needed give a hypothetical assessment without issuing evidence |
| GET /lifecycle/{identity} | independent lifecycle dimensions without a transition or employment effect |

Factory HQ exposes bilingual governance views. Coordination uses an after cursor and a bounded page (default 50, maximum 100) while keeping scope-wide metrics. Batching reduces history and authorization calls. Internal scoped materialization and per-candidate passport work remain. Missing token observations must remain unknown. Worker claim logging omits task titles.

## Migration and reversal

Use a disposable loopback cluster with a restricted application role and a verified empty synthetic target. Check the current Alembic head before applying 0014 over 0013. The revision adds governance tables, constraints, triggers and scoped task and audit indexes without adopting legacy content. Validate old table fingerprints, triggers and new write paths before opening access. Transaction interruption must leave 0013 intact. Empty governance state permits downgrade. Once records exist, retain them and stop writes. Restore the pre-change snapshot into a separate database, compare fingerprints and obtain a reconciliation decision before any cutover. Never drop populated history to force rollback. No live migration authorized.

## Changed source and tests

- `apps/api/main.py`
- `apps/api/routers/coordination.py`
- `apps/api/routers/factory_v2.py`
- `apps/api/routers/governance.py`
- `apps/web/src/app/factory-hq/page.tsx`
- `apps/web/src/components/Coordination.tsx`
- `apps/web/src/components/Governance.tsx`
- `apps/worker/runner.py`
- `core/factory/service.py`
- `core/governance/__init__.py`
- `core/governance/models.py`
- `core/governance/schemas.py`
- `core/governance/service.py`
- `infrastructure/database/migrations/versions/0014_competency_governance.py`
- `tests/integration/test_company_migration.py`
- `tests/integration/test_coordination.py`
- `tests/integration/test_workforce_academy.py`
- `tests/integration/governance_fixture.py`
- `tests/integration/test_governance_registry.py`
- `tests/integration/test_registry_boundaries.py`
- `tests/ui/governance_browser.py`
- `tests/unit/test_governance_registry_unit.py`

The integration fixtures assert unmapped denial before reviewed coverage and check withdrawal. Historical schema tests account for the new head. The UI harness requires isolated synthetic sessions. See the [acceptance report](PACKAGE_B5_1_ACCEPTANCE_REPORT.md) for run boundaries and the [future contracts](PACKAGE_B5_1_FUTURE_RESOURCE_CONTRACTS.md) for deferred work.
