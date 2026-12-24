# FACTORY OS — B6.3 Performance Report

- **B6.2.1 Baseline Carried Forward:** Batch loading (`certificate_states_batch`, `gaps_batch`) in `core/academy/service.py` and `apps/api/routers/talent.py` is preserved.
- **B6.3 Locking Overhead:** `request_placement` uses targeted `with_for_update()` on the single `CompanyCostCenter` row and overlapping `EmployeeCapacityWindow` rows, avoiding table-wide locks.
- **Limitations:** High-density populated-fixture p95 benchmarks remain a non-blocking follow-up item on a seeded benchmark database.
