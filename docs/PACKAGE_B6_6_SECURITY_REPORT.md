# FACTORY OS — B6.6 Security Report

## 1. Company Isolation & Governance
- **No Private Context Transfer:** Source company memories, workspaces, credentials, and internal instructions are never copied or inherited by destination assignments.
- **Dual Independent Approval:** Separate `Source` and `Destination` approvals are required; `reviewer_id == requested_by` is rejected (`PermissionError`).
- **Immutability:** `employee_mobility_approvals` and `employee_mobility_events` are protected by `mobility_immutable_guard()` (`BEFORE UPDATE OR DELETE`).
- **Concurrency:** Employee-scoped PostgreSQL advisory lock (`pg_advisory_xact_lock(hashtext('mobility:' || employee_id))`) prevents concurrent conflicting transfers.
- **RBAC:** All `/api/v1/mobility/*` endpoints require authenticated session identity and `CompanyMembership` role verification.
