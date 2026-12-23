# FACTORY OS — B6.3.1 Database Integrity Report

- **Migration:** `0018_b6_3_1_placement_hardening.py` (`down_revision = "0017_b6_3_operational_placement"`).
- **Financial Precision:** Altered `company_cost_centers.allocated_budget`, `company_cost_centers.reserved_budget`, `placement_requests.reserved_amount`, and `company_accounting_holds.amount` from `Float` to `Numeric(14, 2)` (`Decimal`).
- **Non-Destructive:** Existing rows preserved; `downgrade()` cleanly reverts column types.
