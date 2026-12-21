# B6.2 — Matching engine

The engine evaluates an independently approved opening against all latest published profiles in one authorized factory unit. It is deterministic and has no model adapter. The source query advances by internal employee ID in batches of 25 under the unit write lock. Results are inserted incrementally. The action is sealed only after exhaustion. A failure rolls back the new run. A previously completed run remains historical. Ranking uses a database window over the complete stored population before comparison selection.

## Requirements

An approved B3 blueprint pins the job version. The server checks the current blueprint, job digest and unit. Every legacy job competency must resolve to one active approved Job mapping. Reviewed overrides can increase its minimum or make it mandatory, never relax a mandatory gate. Explicit additional requirements must name live competency revisions with valid framework levels. A mandatory non-negative criterion is required. The same target cannot be submitted twice.

Required certificates are defined by exact B4 program revisions. The specialization is also an exact program. Exclusions are disqualifiers on declared, linked program evidence only. They do not assert absence of private Academy records. Unstructured B3 qualifications or skill prerequisites are blocked at intake pending explicit structured conversion. No language model interprets them.

## Evidence and gaps

For each published head the engine checks current technical state, employee version, suspension, archived catalog and reviewed portfolio. It reuses live Academy subject and certificate checks and resolves Academy competency mappings through B5.1. Only actual passed assessment evidence contributes. Raw B4 materials are never copied. An unrecognized professional item contributes no level. A changed certificate or mapping invalidates its old published claim.

A required program without a live linked certificate is a gap. An expired certificate calls for renewal, a revoked or suspended one for requalification. Absent competency or unsupported equivalence leads to additional assessment unless a live mapped program can be verified. The suggestion lookup checks at most ten program revisions per matching source and validates the exact program. A program reference is advisory. Enrollment and employee-specific admission remain separate. No result can create training, employment or a runtime task.

The same ID and adequate ordered level yield direct success. A different ID requires one qualifying directed edge, never its inverse or a path. Unsupported equivalence and insufficient level are distinct. Ambiguity does not produce points. A current program with no mapped skill can establish only its own program evidence. See [scoring](PACKAGE_B6_2_SCORING_POLICY.md).

## Snapshot versus current status

The run stores policy, request version by reference, profile, employee revision, technical state, linked certificate and program identifiers, mapped sources, target frameworks, edge references where used, reasons and breakdown. No private content or operational score is added. The read path compares live proof to the stored record and marks outdated results. Historical ranking describes the scan, never a promise of future eligibility. Add, review and professional approval repeat the checks. A rematch creates a separate event and new immutable results.
