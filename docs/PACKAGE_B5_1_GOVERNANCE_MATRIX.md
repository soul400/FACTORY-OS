# Package B5.1 — Governance and authorization matrix

All catalog paths are under /api/v2/factory/governance. The server obtains the session actor and internal company. Unit scope is checked against B2 grants and hierarchy. Existing roles are not automatically extended. Organization ancestry still follows existing explicit B2 grant semantics. There is no grant inferred from nomination, certification, skill, role name in a plan or a client-supplied user ID.

| Operation | Required authority | Denial or boundary |
|---|---|---|
| List definitions, inspect scale or compare revisions | registry.read (catalog_reader) | Unit filtering, no equivalence through missing endpoints. No execution permission. |
| Create and revise | registry.read and registry.author (catalog_owner) | No replacement of an approved row. Only author submits. |
| Approve or reject | registry.read and registry.review (catalog_reviewer) | Different user from author, exact digest, valid pins and time. Owner cannot self-approve. |
| Deprecate, revoke, archive | registry.review and read | Allowed only on explicit state edges. No restoration of revoked decisions. |
| Legacy mapping | corresponding catalog right plus foundry.read, academy.read or coord.read | Source revision and unit verified. Reviewer needs the same source read right. |
| Classify | corresponding catalog right plus knowledge.read | FactoryReference must be reviewed, same-unit, digest-valid knowledge. No raw source body included. |
| Decision detail | audit.read plus visibility of the definition | Actor and rationale withheld from other readers. |
| Period diagnostics | resources.read plus registry.read | Only selected unit period count and reservation sum. No GPU capacity assertion. |
| Lifecycle | registry.read, foundry.read, academy.read, coord.read | Exact employee revision. Nomination history is not an assignment. |
| B5 coordination | existing coord.* and scoped personal read requirements | Approval never creates a task. Live evidence is projected only for authorized readers. |
| Managed tasks and tool approvals | existing company membership, assignment, lease and action digest | No governance record serves as a task, grant, credential or tool decision. |
| Legacy V1 | existing owner boundary and B3 manufactured-agent guards | No new legacy route or Active transition. |

Registry writes lock the target unit, renew identity state, acquire shared user and applicable grant locks, then recheck scope. SQL enforces revision ancestry, scoped relationships, body digest, independent decisions, decision sequence and append-only history. Mutations record the resource type, revision ID and digest with the existing audit service. The worker claim log no longer emits task titles. Read projections are request-local. A completed response cannot be recalled after later revocation. No universal transaction boundary across all pre-existing APIs or guarantee against an administrator rewriting the database is claimed.

## Knowledge policy

| Class | Policy for any future transfer review |
|---|---|
| GLOBAL_PROFESSIONAL | Requires approved digest-bound source, license, explicit review request and effective approval. At most ReviewOnly. |
| FACTORY_INTERNAL | Internal, no implicit release. |
| DEPARTMENT | No transfer beyond authorized scope. |
| COMPANY | No implied portability across tenants. |
| TEAM | No implicit promotion to broader scope. |
| ASSIGNMENT_PRIVATE | Not clonable. Assignment-bound sources cannot be relabeled public. |
| RESTRICTED | No portability or model export through governance. |

Missing or mixed source rights deny portability. A restricted source dominates. Revocation and expiry invalidate the classification projection. Every returned portable flag is false. No transfer, redaction-based downgrade, new model connector or copying of knowledge is implemented. Existing authorized internal uses retain their original B2 controls. Classification is a governance overlay, not retroactive rewriting of legacy knowledge. Do not put secrets in free text, justifications or audit reasons.

## Lifecycle contract

Identity, configuration revision, technical state, qualification list and nomination history are separate. Employment eligibility and execution authorization explicitly return NotAuthorized. Agreement, operational assignment, execution and performance are absent. The original Academy training ticket and Foundry validation ticket remain restricted to their existing purposes. Assignment in another subsystem does not by itself grant task authority. In particular no B6 employment state is fabricated.
