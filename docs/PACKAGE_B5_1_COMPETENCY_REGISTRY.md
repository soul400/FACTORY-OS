# B5.1 — Competency registry contract

The registry is a single internal factory service partitioned by authorized unit. Frameworks and competencies do not grant access to another unit. A stable series ID identifies the concept over time. A distinct UUID identifies every revision. A framework key is namespace and code within its unit. A competency additionally pins an exact framework revision. Reusing a code in another framework never creates an edge. Each record carries the author, creation time, sequence of versions, predecessor, effective time, optional expiry and a SHA-256 digest computed over PostgreSQL JSONB text. The default effective instant comes from the server when omitted. Decisions bind both revision ID and body digest.

## Professional fields

Frameworks require Arabic and English names, domain, description, namespace and code. Default ordered scale is L1 Foundation, L2 Practitioner, L3 Specialist, L4 Expert, L5 Principal. A custom scale has one to twelve distinct nonempty entries. Rank has meaning only inside that exact framework revision. Competencies specify a required scale entry, evidence type, evaluation criteria, mandatory flag and authored critical-failure rules. These are professional requirements, not executable instructions. B4 remains responsible for actual checks and issued evidence. No rule changes old results.

## Decisions

Draft → PendingReview by its author → Approved or Rejected by an independent reviewer. Approved → Deprecated or Revoked. Deprecated → Revoked or Archived. Rejected and Revoked may be Archived. No reactivation of a withdrawn revision. Edit creates a new draft. A pending revision must finish review first. A previously approved revision remains pinned until withdrawn or expired. Identity changes require a separate definition. Reviewer, justification and decision time are in the event stream. Expired and ineffective projections retain history.

## Equivalence

A directed edge pins both competency IDs, therefore their frameworks and revisions, a minimum source level, a target level, justification, supporting evidence reference and explicit expiry. Only a current approved direct edge is examined. No graph traversal, reverse inference or shared-code shortcut. Source attainment must meet the edge minimum under its own scale. The edge's target level must meet the requested target under the target scale. Self-approval is denied even to the owner. Rejection, expiry, deprecation, revocation and inactive endpoint revisions preclude credit.

## Review of existing references

| Origin | Exact pin and required source evidence |
|---|---|
| Job | JobRevision ID and a competency in its immutable specification |
| Blueprint | Approved BlueprintRevision ID and competency in the referenced job revision |
| Academy | Approved framework ID and competency code with matching evidence type. The reviewed source level is recorded. |
| Team | Team revision, one-based seat number and required legacy code |

A reviewer explicitly binds each origin to a target revision and target level. The reviewer must verify the level translation and supporting professional rationale. There is no inferred equivalence from a legacy word such as Foundation. Mapping status is Unmapped, PendingReview, Rejected, Mapped, Ambiguous or Revoked. Multiple live mappings for a legacy pin fail closed until conflicts are resolved. If exactly one live mapping remains it can be used again. No automatic legacy adoption. Archived or ineffective references without usable bindings stay unavailable.

For each nominated seat, check live B3 technical state and B4 passport, then require a Qualified enrollment, passed competency, non-null observed score, a unique Academy source mapping and a unique seat requirement mapping. Only ExactMatch or ApprovedEquivalence counts. Other outcomes include UnknownMapping, InsufficientLevel, IncompatibleFramework, MissingEvidence, SuspendedOrStale, RevokedQualification and ExpiredQualification. The comparison endpoint takes hypothetical levels for explanation only. It cannot update a passport, assign, rank, certify or authorize.

Readiness is an administrative proportion of demonstrably covered seats. A known requirement with no accepted mapping contributes no coverage, accompanied by a reason. This is not a score of zero on missing Academy evidence. Ratios with no denominator and unlinked actual consumption remain null. A manually reviewed mapping is not a statistical validation of cross-domain truth.
