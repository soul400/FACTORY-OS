# B6.1 — Publication governance

A profile has a unique internal employee and sequential version. A prior revision ID is required when replacing the current head. History is retained. A newer draft removes its predecessor from current discovery immediately. Returning to earlier wording requires a new draft and review.

| From | To | Required authority |
|---|---|---|
| New | Draft | talent.author with exact current technically validated revision |
| Draft | PendingReview | same author, current evidence |
| PendingReview | Published | independent talent.review plus talent.publish, current evidence |
| PendingReview | Rejected | independent talent.review |
| Published | Suspended or Withdrawn | talent.suspend |
| Rejected, Suspended or Withdrawn | Archived | talent.suspend |

There is no automatic republication or direct content replacement. Decisions require the exact profile ID, observed sequence and a human reason. A rejected version can be superseded. The actor and authority come from the current session. Owner status does not waive reviewer independence. Unit serialization, live grant checks, SQL transition guards and a profile/sequence primary key reject competing or replayed decisions. The audit and record commit together. Conflicts require a refresh.

The immutable publication decision describes the historical review. Current verification is calculated independently. An expired or revoked certificate, suspended subject, replaced employee revision or changed mapped competency invalidates the current professional claim. Ordinary readers lose visibility. Authorized management sees status without an active skill portfolio. Historical records remain for audit. Withdrawal of a reviewer's current rights prevents a subsequent decision and does not rewrite an earlier event.

No automatic deletion is scheduled. Retention beyond this package needs separate review. Publication does not change agent state, credentials, tasks, permissions, company assignments or reservations.
