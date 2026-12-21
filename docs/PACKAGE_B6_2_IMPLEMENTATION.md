# B6.2 — Implementation and integration

## Data and boundaries

Migration 0016_talent_matching_recruitment follows 0015. The three additive tables use the talent namespace. No historical adoption, modification or publication is required.

```mermaid
erDiagram
  blueprint_revisions ||--o{ talent_requests : pins
  job_revisions ||--o{ talent_requests : describes
  talent_requests o|--o| talent_requests : revises
  talent_requests ||--|{ talent_actions : records
  talent_actions ||--o{ talent_matches : seals
  talent_profiles ||--o{ talent_matches : evaluates
```

The request has an author, series, positive version, unique predecessor, exact unit/company and approved blueprint/job. Immutable JSONB stores professional terms and a policy version. Events use a unique operation UUID and request sequence. Each scan has one match per profile and employee. The run points to the sealing Match event through a deferred composite reference, permitting result writes before final approval of the scan transaction. Trigger guards reject cross-scope pins, invalid transitions, late inserts into a sealed run and rewrites. Result evidence IDs inside JSON are validated by the service. Indexes support request pages, action sequence and score ordering.

## HTTP contracts

Under /api/v2/factory/recruitment/{unit}, through existing authenticated factory sessions. Scope and actor come from the server.

Method | Suffix | Contract
---|---|---
POST | root | UUID key, blueprint, count 1–20, reason, timezone-aware expires, optional previous, criteria, programs, specialization, excluded. Returns 201 with id, seq and state
GET | root | q for bilingual title or ID, after UUID. Up to 25 scoped revisions, controls, input pins, shortlist and current run
POST | /{id}/actions | UUID key, expected seq, kind, reason and only for Add or Remove a profile UUID. Returns the committed revision, sequence and state
GET | /{id}/results | offset pages of 20 or repeated profiles for a comparison of up to 20. Historical run requires audit. Includes full-scan rank, current flag, item outcomes, gaps and proof references
GET | /{id}/history | audit only. after is the last sequence. Up to 100 events per page

Validation errors use 422. Unavailable authority uses 403. Hidden scoped resources use 404. Conflicting versions, decisions or stale evidence use 409. A matching exception aborts the transaction. There is no asynchronous dispatch. Clients must retain their operation UUID for a protocol-level retry. A fresh human submission creates a new key and must pass the sequence check.

## Interface

Factory HQ uses the selected unit and a dedicated Recruitment tab. Request editing requires approved IDs from an authorized source. Staff without source access need those references supplied by authorized colleagues. Arabic RTL and English LTR expose request search, required and optional criteria, weights, comparison, recorded ranking and live warnings. Result filtering is page-local. History shows the initial event page in the browser. The API supports further pages. No hiring controls exist.

## Rollback

Compare the synthetic 0015 snapshot after transactional interruption and upgrade. Empty downgrade is allowed. Once history exists the downgrade fails closed. Freeze new writes and restore the prior snapshot separately for reconciliation instead of dropping evidence. Only disposable test clusters are in scope.

## Changed source and tests

- apps/api/main.py
- apps/api/routers/talent.py
- apps/api/routers/recruitment.py
- apps/web/src/app/factory-hq/page.tsx
- apps/web/src/components/Recruitment.tsx
- core/factory/service.py
- core/governance/matching.py
- infrastructure/database/migrations/versions/0016_talent_matching_recruitment.py
- tests/integration/test_company_migration.py
- tests/integration/test_recruitment.py
- tests/unit/test_matching.py
- tests/ui/recruitment_browser.py
