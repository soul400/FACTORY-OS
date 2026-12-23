# FACTORY OS — B6.3.1 Security Remediation Report

- **Branch:** `codex/b6-3-1-placement-hardening`
- **API Authentication:** Removed client-supplied `requested_by`, `reviewer_id`, `actor_id`, and `recruitment_status`. `apps/api/routers/placement_v1.py` now derives `actor` from `request.state.operator_id` via `_require_actor(request)` (returns `401` if unauthenticated).
- **Recruitment Integrity:** `core/placement/service.py` (`verify_recruitment`) queries `talent_requests` joined with `talent_actions` in PostgreSQL to verify `unit_id` and latest `kind == 'Recommend'`.
- **Independent Approval:** Enforces `req.requested_by != reviewer_id` server-side (`403 Forbidden`).
