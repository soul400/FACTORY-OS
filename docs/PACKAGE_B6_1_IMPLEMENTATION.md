# B6.1 — Implementation

The FastAPI router uses existing session, factory, workforce, Academy and governance services. SQL projections keep draft publication independent of the operational agent. The Next.js component lives under the existing Factory HQ unit selector. Bilingual navigation combines dashboard and directory, profile and evidence, publication review and version history. Loading, empty, denied and conflict states are distinct. Mutating forms require confirmation. The directory does not create personnel.

## Schema

```mermaid
erDiagram
    manufactured_employees ||--o{ employee_revisions : versions
    employee_revisions ||--o{ talent_profiles : pins
    talent_profiles ||--o{ talent_events : receives
    employee_revisions ||--o{ academy_enrollments : trains
    academy_enrollments ||--o| academy_certificates : proves
    job_revisions ||--o| talent_descriptions : describes
```

0015_digital_talent_bank follows 0014_competency_governance. The migration is additive, with no legacy backfill. Employee and company composite references, a unit scope trigger, current revision checks and unique employee/version protect the profile. A JSONB array holds at most eight reviewed specialty snapshots. Its Academy and registry references are checked by the service at creation, review and read, not by relational foreign keys inside the array. SQL guards reject updates and deletes, invalid event order and self-publication. The unit/employee/version and cursor indexes support current profile selection. The cursor uses a deterministic sort key only, never an access credential. Event order is local to a profile.

Rollback requires empty professional history. If populated, disable writes, retain evidence and restore the earlier snapshot into a separate target for reconciliation. Never discard decisions to force downgrade. No production migration is authorized.

## Contracts

All routes follow /api/v2/factory/talent/{unit}. Session actor and factory identity are server-derived.

Method | Path | Contract
---|---|---
GET | /profiles | q, family, title, specialty, competency UUID, level, qualification, certificate, technical, availability, publication, after and limit 1–50. Returns items, after and rights
GET | /profiles/{id} | Current visible revision, summary, training phases, certificate history and optional audit history
POST | /profiles | revision_id, previous when revising, display_name, headline, summary and optional certificates. Returns 201 and new ID
POST | /profiles/{id}/decisions | seq, state and reason. Returns 200 with profile ID
GET | /jobs | Optional after, up to 25 job revisions, descriptions and mapped requirements
POST | /jobs/{revision} | description_ar and description_en, one insertion per job revision, 201

403 denotes missing authority, 404 an unavailable scoped resource, 409 a conflict or stale review and 422 an invalid payload. Exact employee revisions and certificate IDs are entered by an authorized author. The UI does not assume general access to the source systems. Detail currently caps training at 50 phase records and audit at 100 joined rows. Older records remain stored. No automatic refresh or active availability integration.

## File inventory

- apps/api/main.py
- apps/api/routers/governance.py
- apps/api/routers/talent.py
- apps/web/src/app/factory-hq/page.tsx
- apps/web/src/components/Talent.tsx
- core/factory/service.py
- infrastructure/database/migrations/versions/0015_digital_talent_bank.py
- tests/integration/test_company_migration.py
- tests/integration/test_coordination.py
- tests/integration/test_governance_registry.py
- tests/integration/test_workforce_academy.py
- tests/integration/test_talent.py
- tests/ui/talent_browser.py

Historical migration assertions now compare the original schema only, with head detection updated to 0015. The new migration test separately compares the full 0014 snapshot before and after interruption and successful upgrade. Browser acceptance runs inside a disposable local harness with synthetic credentials supplied in memory. No database archive, workstation harness or secret is distributed.
