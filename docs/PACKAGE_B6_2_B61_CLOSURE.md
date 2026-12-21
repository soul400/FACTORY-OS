# B6.1 closure on the B6.2 branch

## Complete search

Directory SQL applies company, unit, latest profile, actor visibility and SQL-safe text/state restrictions first. The server advances the underlying ordered employee cursor even when all live evidence checks in a window fail a filter. It stops at exhaustion or the first extra visible match. The response cursor refers to the last returned match. No hidden counts or suggestions are returned. A sparse filter can require a long scan. The recruitment scan is independent of the public directory page and stores no final state until its entire transaction commits.

## Performance diagnosis

The earlier 314.23 ms p95 was an observed four-reader result, not a trace establishing a single cause. Detail previously repeated the talent.read authorization after resolving the actor and also queried the unit-wide governance catalog and certificate metadata for empty portfolios. Now the server checks the live read grant in the scoped rights set, skips unused catalog and metadata reads, and batches specialty source retrieval. It never caches a certificate validity decision across requests.

In the first 500-profile run, ordinary detail used 9 statements instead of 16, with p95 47.48 ms across 1,002 reads. Two-program detail still used 115 statements and reached p95 202.58 ms across 100 reads. This exceeds 150 ms. Live subject, curriculum, version, mapping and assessment checks remain expensive. The hosts and background loads differ, so the change does not prove the prior outlier's root cause. Next measure query timings per source and batch evidence reads under an equivalent consistency boundary. No production capacity conclusion.

## B6.1 requirements 1–33

Function names below refer to tests/integration/test_talent.py unless qualified. Related assertions are grouped. These are scenarios, not a count of independent test functions.

IDs | Evidence
---|---
1–4 | test_publication_has_no_operational_effect covers create, opt-in publication, owner denial and independent approval
5–7 | test_rejection_replacement_and_immutable_history covers reject, revision, old history and SQL immutability
8,33 | test_concurrent_review checks one decision winner
9 | test_permission_removed_while_waiting uses a real grant withdrawal before the lock
10,11 | test_current_evidence_and_direct_mapping_only checks injected expiry and certificate revocation
12,16 | test_two_specialties_require_independent_programs_and_live_evidence covers two independent programs and suspension
13 | test_new_employee_revision_invalidates_pending_decision
14,19,20 | test_current_evidence_and_direct_mapping_only includes withdrawn mapping and competency and level filters
15 | test_governance_registry.py test_explicit_directed_equivalence and tests/unit/test_matching.py test_only_single_current_direction
17,18,21–25 | test_search_authorized_job_and_private_boundaries and test_discovery_grant_does_not_open_source_or_other_drafts cover Arabic and English search, wrong unit, totals, direct lookup, source access and field allowlist
26–30 | test_publication_has_no_operational_effect checks Unknown, Draft and unchanged assignment, task and grant counts
31 | test_talent_migration_and_interrupted_upgrade
32 | Windows exported snapshot restore in the operational harness, separate from pytest

The final repeat measured p95 34.15 ms for ordinary detail and 168.50 ms for dual-certificate detail. The second case remains above the test target.

The previous suite did not force empty intermediate windows. test_recruitment.py test_sparse_directory_last_valid_window now uses real PostgreSQL ordering and an injected late projection predicate. The new ranking test covers the final source window separately. Confidentiality tests are scoped examples, not a proof that arbitrary free text is free of secrets.
