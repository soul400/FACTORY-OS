# FACTORY OS — B6.3 Migration & Rollback Report

- **Migration:** `0017_b6_3_operational_placement` (`down_revision = "0016_talent_matching_recruitment"`).
- **Non-Destructive:** Adds 7 new tables (`company_cost_centers`, `placement_requests`, `placement_authorizations`, `placement_agreements`, `employee_capacity_windows`, `company_accounting_holds`, `placement_history`) without altering or dropping existing B6.1/B6.2 tables.
- **Rollback:** `downgrade()` cleanly drops the 7 new tables and their indexes in reverse dependency order.
