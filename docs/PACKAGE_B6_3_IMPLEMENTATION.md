# FACTORY OS — B6.3 Engineering Implementation Report

- **Branch:** `codex/b6-3-operational-placement`
- **Baseline:** `codex/b6-2-1-perf-remediation @ 126dd5620eac9f09f21aacdbfdbfb7c3463889ef`

## Implemented Components
- **Database Models (`infrastructure/database/models.py`) & Migration (`0017_b6_3_operational_placement.py`):**
  - `CompanyCostCenter`, `PlacementRequest`, `PlacementAuthorization`, `PlacementAgreement`, `EmployeeCapacityWindow`, `CompanyAccountingHold`, `PlacementHistory`.
- **Domain Service (`core/placement/service.py`):**
  - `create_cost_center`, `request_placement` (with `SELECT ... FOR UPDATE` on cost center and capacity windows), `authorize_placement` (independent human approval, `runtime_activation_authorized=False`), `cancel_placement`, `revoke_placement`.
- **API & UI:**
  - `apps/api/routers/placement_v1.py` registered in `apps/api/main.py`.
  - `apps/web/src/app/placement/page.tsx` (Arabic RTL / English LTR).
