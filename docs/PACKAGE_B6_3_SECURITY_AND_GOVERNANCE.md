# FACTORY OS — B6.3 Security & Governance Report

- **Authority Separation:**
  1. Professional Recommendation (B6.2 `Recommend`) — administrative only.
  2. Hiring Authorization (B6.3 `PlacementAuthorization`) — requires `reviewer_id != requested_by`.
  3. Company Assignment (`PlacementAgreement`) — isolated per `company_id` with `CompanyAccountingHold`.
  4. Runtime Activation — **never** triggered automatically; `runtime_activation_authorized` remains `False` and `Draft` agents remain inactive.
- **Financial & Capacity Isolation:** Cost centers and accounting holds are strictly scoped to `company_id` with row-level locking (`with_for_update()`).
- **Revocation & Audit:** `PlacementHistory` is append-only; revocation/cancellation releases holds and windows while preserving historical records.
