# B6.2 — Test traceability

This is a scenario crosswalk, not 45 independent test functions. JUnit name comparisons use class and parameterized test name. Unit cases use the live Catalog comparison implementation with synthetic objects. API cases use PostgreSQL, sessions, real Foundry and Academy services and a deterministic test adapter. The separate Windows laboratory retains the real local model and process evidence.

Scenario | Evidence | What was exercised
---|---|---
1 | tests/unit/test_matching.py test_exact_minimum | Exact target and level
2 | test_exact_minimum | Higher verified level passes
3 | test_exact_minimum | Lower level blocked
4 | test_only_single_current_direction and load lab | One approved forward edge
5 | test_only_single_current_direction | Inverse denied
6 | test_only_single_current_direction | Two-hop path denied
7 | test_only_single_current_direction and test_governance_registry.py test_expiring_edge_without_clock_override | Expired edge excluded
8 | test_governance_registry.py test_ambiguous_mappings_and_expiry and test_only_single_current_direction | Conflicting links and duplicate qualifying edges
9 | test_talent.py test_current_evidence_and_direct_mapping_only and load lab | Expired linked certificate, including natural expiration in the lab
10 | tests/integration/test_recruitment.py test_withdrawn_certificate_blocks_recommendation_and_preserves_result | Revocation after matching
11 | test_talent.py test_two_specialties_require_independent_programs_and_live_evidence and test_stale_never_ranked | Suspended linked evidence
12 | test_duplicate_weight_and_gate | Missing mandatory competency
13 | test_duplicate_weight_and_gate | All optional points cannot override failure
14 | test_duplicate_weight_and_gate | Partial optional score and zero optional passes
15 | test_duplicate_weight_and_gate and test_current_evidence_and_direct_mapping_only | Repeated proof and duplicate certificate
16 | test_two_specialties_require_independent_programs_and_live_evidence and load lab | Two independent certified programs
17 | test_recommendation_history_isolated_no_effects_and_replay | Availability remains Unknown
18 | test_unpublished_scope_and_cancelled_revision | Draft excluded
19 | test_talent.py test_new_employee_revision_invalidates_pending_decision and test_stale_never_ranked | New revision invalidation at source and engine failure gate
20 | test_unpublished_scope_and_cancelled_revision and load lab | Additional published profile in another unit excluded from the scanned population
21 | test_unpublished_scope_and_cancelled_revision | Cross-unit API and source restrictions
22 | test_unpublished_scope_and_cancelled_revision and load lab | No foreign results in local population, exact database match counts
23 | test_whole_scan_last_page_and_reproducible_ties | Best candidate at position 53 of a synthetic three-window scan
24 | test_sparse_directory_last_valid_window | Real profile keyset traversal with injected late filter
25 | test_whole_scan_last_page_and_reproducible_ties and load lab | Repeat scan ordering plus SQL top two
26 | Same cases | Equal score stable ID order and dense SQL rank
27 | test_duplicate_weight_and_gate | Reordered and repeated evidence yields same score
28 | test_requirements_mapping_training_recommendation_and_expiry | Published links changed, review stale
29 | test_withdrawn_certificate_blocks_recommendation_and_preserves_result | Positive decision rejected after revocation
30 | test_matching_interruption_and_reviewer_withdrawal | Withdrawal before lock acquisition
31 | test_policy_change_and_concurrent_decisions | Concurrent recommend and reject, one winner
32 | prepared fixture and test_recommendation_history_isolated_no_effects_and_replay | Owner cannot approve own request or final recommendation
33 | test_withdrawn_certificate_blocks_recommendation_and_preserves_result | New scan retains prior run and prevents rewrite
34 | test_requirements_mapping_training_recommendation_and_expiry | Approved mapped B4 program and absent-program fallback
35 | test_recommendation_history_isolated_no_effects_and_replay | No new enrollment
36 | Same case | No new employee or hiring side effect
37 | Same case | Company assignment count unchanged
38 | Same case and load lab | No model usage change during matching
39 | Same case | Manufactured agents stay Draft
40 | Same case | Task and reservation counts unchanged
41 | test_0016_rollback_and_history and test_requirements_mapping_training_recommendation_and_expiry | Interrupted transaction, 0015 before and after, populated rollback refused
42 | Native operations harness backup.py | See acceptance report for actual restore evidence
43 | tests/ui/recruitment_browser.py | See acceptance report for actual browser evidence
44 | test_matching_interruption_and_reviewer_withdrawal | Interrupted scan rolls back all rows and no final result is exposed
45 | test_policy_change_and_concurrent_decisions | Changed policy invalidates recommendation

The last-page unit fixture does not manufacture 53 certified employees. The performance population separately uses actual published profiles and a sparse certificate mix. The tests do not demonstrate capacity with 1,000 fully qualified, multi-program profiles.
