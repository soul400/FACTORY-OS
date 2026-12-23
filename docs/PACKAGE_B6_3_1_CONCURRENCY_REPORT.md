# FACTORY OS — B6.3.1 Concurrency Test Report

- **Mechanism:** Added transaction-scoped `pg_advisory_xact_lock(hashtext(:emp_id))` in `core/placement/service.py` before checking `EmployeeCapacityWindow` overlaps, combined with `with_for_update()` on `CompanyCostCenter` and `EmployeeCapacityWindow`.
- **Verification:** `test_b63_1_parallel_placement_race_prevented` in `tests/integration/test_placement.py` executed two concurrent `ThreadPoolExecutor` sessions targeting the same employee and overlapping window; exactly 1 succeeded (`ok`) and 1 was rejected (`conflict`).
