# FACTORY OS — B6.6 Architecture: Controlled Employee Transfer & Secondment

- **Branch:** `antigravity/b6-6-employee-mobility`
- **Baseline:** `origin/master @ 30507c9b120cbf27c408021f11b59dbfc37dd851`
- **Alembic Head:** `0024_b6_6_employee_mobility`

## 1. Domain Model
- `EmployeeMobilityRequest` (`employee_mobility_requests`): Tracks `PermanentTransfer` and `TemporarySecondment` requests, source/destination companies, unit, role, cost center, `reserved_amount`, `start_at`, `end_at`, and lifecycle `status`.
- `EmployeeMobilityApproval` (`employee_mobility_approvals`): Immutable `Source` and `Destination` human decisions (`Approved` / `Rejected`), enforced by DB trigger `trg_mobility_approvals_immutable`.
- `EmployeeMobilityAgreement` (`employee_mobility_agreements`): Active/Extended/Returned/Completed mobility record.
- `EmployeeMobilityEvent` (`employee_mobility_events`): Append-only audit trail enforced by DB trigger `trg_mobility_events_immutable`.

## 2. State Transitions & Execution
- `PendingSourceApproval -> PendingDestinationApproval -> Approved -> Completed` (`PermanentTransfer`) or `InProgress -> Returned` (`TemporarySecondment`).
- Historical `CompanyAssignment` rows are never mutated to change `company_id`; transfers close the source assignment (`ended_at = now()`) and create a fresh destination `CompanyAssignment` with `runtime_activation_authorized = False` and `Agent.lifecycle_status == 'Draft'`.
