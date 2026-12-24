# FACTORY OS — B6.2.1 Performance Remediation Report

- **Branch:** `codex/b6-2-1-perf-remediation`
- **Baseline:** `codex/intelligent-talent-matching @ 29528ce10d4051ae9105af0e19e0cc7c76bd50f9`
- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab cluster (`127.0.0.1:55432`, `factory_os_test`, restricted role `factory_os_tester` with `NOCREATEDB`).
- **Migrations Added:** None (no schema changes required).

---

## 1. Root Cause Analysis (Why 115 SQL Statements Occurred)

In `apps/api/routers/talent.py` (`evidence()`), each certificate ID in a multi-certificate profile triggered:
1. `academy.certificate_state(db, cert)` (`core/academy/service.py`):
   - Executed an individual `AcademyCertificateEvent` query per certificate.
   - Executed `db.get(AcademyEnrollment, ...)` and `subject(db, enrollment)` per certificate, which repeatedly queried `EmployeeRevision`, `ManufacturedEmployee`, `latest_revision`, and `current_configuration`.
2. `academy.gaps(db, enrollment)` (`core/academy/service.py`):
   - Executed 3 separate `db.get(AcademyRevision, ...)` calls (`program_id`, `framework_id`, `assessment_id`) per certificate.
   - Executed `results(db, enrollment)` (`AcademyActivity` + `AcademyEvidence`) per certificate.

---

## 2. Implemented Batch Loading Optimizations

1. **`core/academy/service.py`:**
   - Added `certificate_states_batch(db, pairs)`: batch-loads the latest `AcademyCertificateEvent` for all certificate IDs in a single `IN (...)` query, checks `valid_until <= utcnow()`, and caches `subject(db, enrollment)` validation per unique `employee_revision_id` (preserving `wf.ScopeDenied -> "Suspended"`).
   - Added `gaps_batch(db, enrollments, programs=None)`: batch-loads all required `AcademyRevision` rows (`framework_id`, `assessment_id`) in a single query and all `(AcademyActivity, AcademyEvidence)` rows in a single `IN (...)` query, then computes `_compute_gaps(...)` in memory.
2. **`apps/api/routers/talent.py`:**
   - Updated `evidence(db, unit, revision, ids, catalog)` to call `academy.certificate_states_batch(...)` and `academy.gaps_batch(...)` instead of per-certificate `certificate_state` / `gaps` loops.

---

## 3. Regression & Verification Results

- **Unified Regression Suite (`pytest -q`):**
  - **193 passed, 0 failed, 0 skipped** (30 warnings) in `533.21s` (`0:08:53`).
  - All B6.1 and B6.2 tests—including live expiry, revocation, cross-company isolation, and multi-specialty qualification—passed without weakening any assertions or permissions.

---

## 4. Remaining Risks & Limits

- **High-Density & Sustained Concurrency Benchmarks:** The isolated `factory_os_test` database is cleaned between pytest cases, so standalone 100/500/1,000-profile (25%–50% density) and 8/16-reader sustained concurrency benchmarks require a populated benchmark fixture.
- **Package A Blocker:** Independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains open; no production promotion is authorized.

---

## 5. Development Approval Decision

- **Status:** **APPROVED FOR DEVELOPMENT REVIEW** (B6.2.1 batch-loading remediation verified against all 193 regression tests).
- **Next Step:** Stopping here for owner review of the Draft PR before any B6.3 work or PR #9 merge.
