# Package B4 — Digital Workforce Academy

Base: `e0f93d9491aa2030b9b054262117a46aeb5cb01e`; branch `codex/digital-workforce-academy`. This is an isolated development implementation. The acceptance report records the final tested implementation commit and actual Windows evidence.

## Architecture and boundaries

The Academy reuses the existing Agent/AgentVersion/EmployeeRevision identities, B3 technical admission, B1 immutable company assignment/workspace binding, A queue/worker/leases/effect journal and B2 resource reservations/ledger. It adds professional contracts and evidence evaluation, not another execution or model-budget engine. No endpoint calls Gateway directly and no Academy path uses legacy test_agent_safe or legacy aggregate Evaluation scores for certification.

An employee must be the current, unsuspended, unarchived, TechnicallyValidated B3 revision with live pinned blueprint/reference/model policy. Qualification is separate from technical state and employment readiness. The persisted Agent remains Draft even when an Academy certificate is Qualified. Ordinary employment, client projects and activation remain unavailable until a separately authorized B6. B5/B6, paid inference, publishing and fine-tuning are not implemented.

## Additive records

| Table | Responsibility |
|---|---|
| academy_revisions | Numbered Framework, Program and Assessment contracts with exact blueprint/job/parent pins, content digest and independent review. |
| academy_enrollments | One exact employee revision, agent/company/unit, program revision and final assessment revision. No adoption of old agents or evaluation history. |
| academy_activities | Immutable case/phase/attempt/task ticket and conservative admitted token ceiling. |
| academy_evidence | Original terminal Task output, canonical PostgreSQL JSON SHA-256 fingerprint, actual checks, measured score or null, source Automated. One sealed result per activity. |
| academy_ratings | Immutable Human or Self observations attached to an existing evaluated output. Self is advisory and never satisfies certificate eligibility. |
| academy_certificates | Immutable exact evidence manifest, independent reviewer, issuance time, optional validity end and reason. |
| academy_certificate_events | Append-only suspension/revocation decisions; historical issued evidence is not rewritten. |

Migration `0012_workforce_academy` follows 0011, freezes the DDL/functions and adds nullable `tasks.academy_activity_id`. A deferred relation proves the exact ticket/task/enrollment/employee/assignment and synthetic payload at commit. B3's original task guard is preserved, with only a separate Academy branch delegated to the new guard. Empty downgrade restores the frozen B3 guard; populated Academy history refuses downgrade. Nothing is seeded or reclassified automatically.

## Professional contracts

Framework competencies have a measurable criterion, required level, weight, linked test codes, required evidence type Text/Tool/Reference, passing threshold, mandatory flag and critical-failure condition. A Tool competency must point to a tool case; Reference requires explicit reference-use evidence. Missing observations produce no fabricated score.

A Program pins its Framework and Blueprint, baseline, versioned modules/exercises/objectives, approved reference subset, authored feedback, completion conditions, admitted token ceiling, task ceiling and per-case attempt limit. Training consists of actual synthetic tasks, recorded checks and bounded feedback/retries. It does not update model weights or silently mutate employee configuration. A material employee change uses a new B3 revision and must pass B3 and B4 again.

An Assessment separately pins that Program/Framework/Blueprint and its final cases. Duplicate training/final IDs and normalized prompts are rejected. Expected terms, forbidden terms, structured-output keys, tool/resource conditions and human-review requirements are fixed before execution. The candidate receives the case prompt only, never the grading specification or expected-answer bank. Final-task prompts and synthetic tool input are relationally bound to that case. Final content/output is redacted from unauthorized training/read accounts, list/search responses and ordinary factory task/approval lists.

## Governed execution and accounting

Baseline/Training require academy.train; Final requires academy.assess and an administrator different from the trainer/enroller. The subject's existing technical assignment/version is reused. Only a ticket-bound in-memory Active view enters the existing runtime; stored origin and Agent status do not change. The runtime rechecks current employee/version/policy/reference/grant authority before actions and publication.

Only approved system_analyze, workspace_read and workspace_write can be selected. Paths are server-generated under the existing company/assignment root at `academy/<activity-id>/<bounded-filename>`. Removing a redundant enrollment UUID makes the tested Windows paths usable while preserving globally unique activity isolation and exact enrollment binding. A workspace write requires the existing action-digest approval, decided by another synthetic application account. Existing tool policies, one-use consumption, completed-effect replay and unknown-effect reconciliation remain authoritative.

Every model/tool action uses A limits and B2 atomic reservation/settlement. The course lifetime authorization conservatively bounds the sum of admitted task ceilings, including cancelled attempts, with no implicit refund. It is an admission policy, not a second usage ledger. Real/estimated/uncertain/reserved consumption is still recorded by the existing resource system, including recovery. Actual monetary cost is not invented when no documented price exists.

## Evidence, scoring and independence

The deterministic SQL evaluator reads the actual terminal task, metered ModelUsage, pinned case, completed ToolEffect, reference-use records, resource counters and live configuration. It checks output length/required terms/forbidden terms/JSON keys and required tool/reference evidence. A completed metered case receives 100 only when every required check passes, otherwise 0. Cancelled/uncompleted/unmetered output retains diagnostics with score null. Weighted competency scores remain null until all linked observations are present; critical measured failures cannot be hidden by later attempts.

Evidence insertion independently validates the output/digest/checks/score against the actual task in PostgreSQL. Finalization is transactional and idempotent. A naturally recovered task remains the same activity; a unique evidence relation prevents duplicate assessment results. Completed Academy tasks, versions, evidence, ratings and issued certificates are sealed against rewriting. The existing fencing/effect journal governs duplicate/unknown physical actions.

The interface explicitly distinguishes Automated, Human, Self and IndependentModel. IndependentModel is **not enabled**: the existing factory policy pins one local model, and there is no unmetered or invented independent judge. No model judgment alone can issue a certificate. Human ratings require observed output and an independent authorized account. Certification separately requires a fresh authorized decision and exact complete evidence manifest. There is no self-certification exception for owner.

## Certificates and passport

Issuance checks all mandatory competencies/tests, critical failures, required independent Human ratings, exact employee/version/blueprint/program/framework/assessment bindings, live pins and reviewer independence. Authors/configuration creators, trainer/enroller and activity administrators cannot certify their own work. SQL repeats the eligibility/manifests/authority checks rather than trusting a client-supplied Qualified flag.

Current qualification is NotQualified/InTraining/AssessmentPending/AssessmentFailed/Qualified/Suspended/Revoked/Expired as applicable. Issued certificates remain historical records. Explicit append-only events, natural expiry, changed model/reference/program review, suspended employee or a newer employee revision affect current validity without editing past evidence. Qualification does not transfer to a new version. Employment readiness always remains NotAuthorized.

The B3 passport's historical technical evidence is preserved. A separately authorized Academy projection adds enrollment/certificate/result histories for that exact revision. Factory Foundry and Academy passport views distinguish technical validation, professional qualification and employment restrictions. The projection does not expose final answer banks or reference content. Raw assessment output requires scoped authority and current reference-read rights.

## API, roles and bilingual interface

Routes are under `/api/v2/factory/academy`: context; paginated definitions/enrollments/activities/certificates; approved ancestor choices; exact definition review; enroll/progress; governed case start/cancel; original evidence; Human/Self ratings; certify and certificate decisions; integrated passport; scoped digest-bound tool approvals.

New explicitly granted templates are academy_designer, academy_reviewer, academy_trainer, academy_examiner and academy_certifier. Capability rows are read/design/review/train/assess/evaluate/certify at factory/department/team scope. Existing grants are not backfilled. A trusted owner may administer scope but cannot bypass Academy conflict-of-interest or evidence rules. No Windows accounts are created.

Factory HQ includes Program library, Training designer, Assessment library, Training sessions, Evaluation dashboard, Competency gaps, Certificate register, Certification/revocation and Employee passport. Authenticated live API data drives every panel. Arabic RTL and English LTR labels, reasons, authority-aware actions and qualification warnings are provided. Unit/session changes clear prior data; in-progress forms use stable component identities. Technical IDs/contracts and user-authored text remain untranslated, LTR where appropriate.

See the audit and acceptance reports for executed checks, local evidence, limitations and final delivery revision. The inherited A independent Windows-profile recovery condition is still open; no production database access or upgrade is authorized by this package.


Final source revision: `942c543178ff262ee9b8b85ca8934d604fab5ccb`; backend/schema regression revision: `871940e0ccf3e0f837e3c9eb4f1ca12d3570859e`. The final core suite passed 133 tests; actual native recovery, restore and bilingual evidence is recorded in the acceptance report.
