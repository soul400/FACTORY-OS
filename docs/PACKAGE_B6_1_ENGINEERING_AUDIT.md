# B6.1 — Engineering audit

Scope is an internal Windows-first directory, from 0edea0ffcc670247f8b21c054335e995562fb112 (0014). Preflight matched the local and remote head, the prior branch tips and the approved Draft PR. The fifteen external readiness reports, Strategic V2 traceability FR-03 through FR-05 and prior package evidence informed this increment. The owner's implementation authorization supersedes the audit's earlier read-only stop. No B6.2 work is included.

| Source | Reuse and boundary |
|---|---|
| infrastructure/database/models.py, apps/api/routers/managed_companies_v2.py | Existing employee assignment remains restricted to Active agents. No assignment ID is minted here. |
| core/factory/service.py | Existing session actor, internal company, ancestry checks, opt-in grants and factory audit. No new role on existing users. |
| core/workforce/models.py, service.py | Identity and exact version, job family, job revision, blueprint and configuration pins. The manufactured Draft constraint from 0011 stays intact. |
| core/academy/service.py | Re-evaluate certificate_state and gaps against the pinned enrollment. No new certificate assessor or inference. |
| apps/api/routers/coordination.py | Administrative coverage remains independent of publication. No dispatch. |
| core/governance/service.py | Catalog.mapping requires a single approved active link. No text-code inference. |
| apps/api/routers/governance.py | Share the existing unit and actor lock protocol with an explicit capability gate. Default remains registry.read. |

## Design decisions

A new person table would split identity from Foundry. A separate mutable status on Agent would couple publication to execution. Instead add an append-only profile series and decision stream. Independent specialties are separate certified Academy programs on one employee revision. Professional text is unverified. A title or course name cannot create a verified skill. No capacity source exists, so even a published profile reports Unknown.

The first measurement exposed repeated grant checks. Read hints now batch through the existing SQL grant predicate. Mutation checks still revalidate authority on the server. The initial role design was narrowed to avoid granting general Academy, Foundry or registry access with directory access.

## Unresolved

An administrative directory offers no execution authority. Future matching needs reviewed criteria, policy versions and reproducible evidence snapshots. External disclosure, retention policy, capacity guarantees and the Package A independent profile recovery condition remain separate decisions. Production promotion is blocked.
