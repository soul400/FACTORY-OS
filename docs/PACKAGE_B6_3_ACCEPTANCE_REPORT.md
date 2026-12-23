# FACTORY OS — B6.3 Windows Acceptance Report

- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab cluster (`127.0.0.1:55432`, `factory_os_test`, role `factory_os_tester` with `NOCREATEDB`).
- **Test Results:**
  - Baseline B6.1 + B6.2 + B6.2.1 suite: **193 passed, 0 failed, 0 skipped**.
  - New B6.3 integration suite (`tests/integration/test_placement.py`): **3 passed, 0 failed, 0 skipped** (covering independent approval, `Draft` preservation, `Recommend` prerequisite, cross-company scheduling conflict detection, cancellation, revocation, hold/capacity release, and `PlacementHistory`).
