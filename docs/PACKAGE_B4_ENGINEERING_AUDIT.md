# Package B4 — Academy engineering audit

Base: `codex/digital-workforce-foundry`, `e0f93d9491aa2030b9b054262117a46aeb5cb01e`. Development is confined to `codex/digital-workforce-academy` in a separate Windows worktree.

All A/B1/B2/B3 implementation, acceptance, recovery and closure reports were read, including the three B3 reports. The actual ManufacturedEmployee, EmployeeRevision, JobRevision, BlueprintRevision, TechnicalValidation, FactoryReference, FactoryGrant, FactoryReservation, Evaluation, EvaluationRun and EvaluationResult models and their services were reviewed alongside queue/worker/runtime, permission approvals, resource settlement and migration 0011.

The untouched reference passed **112 tests**, 12 warnings in **249.96 seconds**, before B4 product edits. It used a new PostgreSQL cluster, a restricted application role, a verified data directory and no database named `factory_os`.

## Reuse and gaps

| Finding | B4 decision |
|---|---|
| B3 permits only model-only technical validation and always preserves stored Agent Draft. | A separate exact Academy activity marker/ticket authorizes only a pinned synthetic exercise. The B3 exception remains model-only; normal activation/employment remains blocked. |
| Existing Evaluation metrics aggregate unscoped legacy task history and manual evaluator labels do not prove employee-version evidence. | Do not use those results for Academy certification. Add version/scoped contracts and deterministic evaluation of terminal managed Task output, existing ModelUsage, ToolEffect and reference-use rows. No separate execution engine or direct Gateway call. |
| Frameworks, curricula and final answers need independent review and immutable version pins. | AcademyRevision supports three kinds with exact blueprint/job/framework/program links and digest-bound review. A material revision receives a new numbered record. Author and reviewer must differ, including for owner. |
| Training outcomes are not independent final-test evidence. | Program baseline/exercises and Assessment tests are separate contracts. Duplicate case IDs/prompts across phases are rejected. Learners receive the pinned prompt only; private expected terms, JSON keys and grading rules never enter final-task prompts. |
| B2 provides atomic/fenced execution accounting; a parallel reservation service would weaken it. | Reuse A task limits and B2 reserve/settle/ledger. A conservative lifetime course authorization limits the sum of admitted task ceilings and attempts; it is not a second measured-consumption ledger and never invents refunds or actual usage. |
| A skill grant or reference insertion is not tool competence. | Tool competencies require a case specifying an approved local tool and a completed effect. Academy workspace writes additionally require a separate application account's explicit existing digest-bound approval. No external tool exists on this path. |
| Missing/cancelled output is not a zero measurement. | Evidence retains actual terminal state and diagnostics, with score null when no completed metered output exists. Completed output receives deterministic 0/100 case checks; weighted competency scores remain null until all linked observations exist. |
| A reviewer could otherwise certify authored/trained/administered work. | Issuance excludes employee/configuration, curriculum/framework/assessment authors, trainer/enroller and activity administrators. Human ratings are separately authorized; Self is advisory and cannot fulfill certification requirements. |
| Historical certificates must survive revocation and configuration changes. | Certificate records/manifests are immutable. Suspension/revocation is append-only, expiry is computed, and live employee/version/reference/model/program validity can suspend current qualification without rewriting issued evidence. |
| The factory currently pins one local model policy. | Independent Model Evaluation is explicitly distinguished but not enabled. No fabricated model score, unmetered judge or paid/provider fallback is introduced. Automated evidence plus an independent authorized human decision is the implemented certification path. |

## Windows defect reproduced

The actual local tool test initially left a Pending effect and failed safely for reconciliation. Instrumenting the unchanged tool call captured **FileNotFoundError / Windows error 3 at a 278-character path**. The Academy namespace repeated enrollment and activity UUIDs below an already company/assignment-isolated root. Removing the redundant enrollment directory retained exact activity-ID isolation and relational enrollment binding. The actual tool/approval/idempotence regression then passed; no Windows long-path setting or security control was changed and no original file was moved.

## SQL and operational review

Migration 0012 is additive after unchanged 0011. It freezes table/function DDL, adds only the Academy task marker to an old table and seeds no records. Composite scope relations, immutable versions/evidence, exact deferred task-ticket binding, pinned prompts/tool payloads, admission serialization, independent review and certificate evidence checks complement API authority. Populated downgrade refuses deletion of Academy history; a verified backup/forward fix is the rollback basis.

Initial migration diagnostics exposed SQL expression parentheses and PL/pgSQL variable/column ambiguity. Those were corrected and the first ten Academy regressions passed; the expanded focused run passed **15 tests** after the Windows path correction. Final full-suite/native/browser evidence and any remaining conditions are recorded only in `PACKAGE_B4_ACCEPTANCE_REPORT.md`.

Isolation remains application-level with relational defenses, not RLS or protection from an administrator capable of rewriting the entire database/security configuration. Separate synthetic application accounts are used; no Windows recovery account is created. The inherited A independent Windows-profile recovery condition remains open and blocks production promotion. B4 does not authorize original-database access/migration, commercial projects, B5, B6 or merging.


Final source revision: `942c543178ff262ee9b8b85ca8934d604fab5ccb`; backend/schema regression revision: `871940e0ccf3e0f837e3c9eb4f1ca12d3570859e`. The final core suite passed 133 tests; actual native recovery, restore and bilingual evidence is recorded in the acceptance report.
