# B6.2 — Recruitment governance

## Transitions

Command | Source | Destination | Authority
---|---|---|---
Create | new series or cancelled or expired predecessor | Draft | request author
Submit | Draft | PendingReview | author
Approve | PendingReview | ApprovedForMatching | independent reviewer
Match | ApprovedForMatching or CandidatesReady | CandidatesReady | author with match capability
Add or Remove | CandidatesReady | CandidatesReady | author with shortlist capability
Review | CandidatesReady with current nonempty list | UnderReview | author with shortlist capability
Recommend or Reject | UnderReview | Recommend or Reject | independent recommender
Return | UnderReview | ApprovedForMatching | independent recommender
Close | Recommend or Reject | Closed | author
Cancel | open pre-decision state | Cancelled | author

Expiry is derived from the UTC deadline. A scan is synchronous and externally invisible until commit. Rematching clears the working list. Returning for reassessment clears its live run reference. History remains linked through request sequence and explicit run references. Any edit requires a new revision after cancellation or expiry. A closed request cannot be silently reopened.

Only the request author may manage its working shortlist. An owner cannot review their own request. Approval of the opening and final review can be performed by the same independent reviewer. Sequence checks and a unique operation key protect retries and conflicting writes. The server checks scope, request, actor, current approval and exact evidence before positive recommendations. Revocation of a sponsor or approval grant prevents continued use. Removal, cancellation, rejection and return do not require stale proof to become valid again.

A recommendation is an administrative record. It creates no agreement, assignment, task, financial hold or activation. The B6.3 decision must separately address capacity governance, isolated payer accounting, conflicting windows and operational authorization while preserving the manufactured Draft constraint. No such component is authorized here.
