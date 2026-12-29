# Solo owner mandates

Enterprise governance is the default. A signed decision replaces all scopes only for its (company, factory unit) pair, including when reverting to enterprise mode. Other companies retain their decisions. The latest decision wins even if it has expired or its owner is inactive. Previous decisions never resume.

The API accepts 1–90 days. PostgreSQL checks the expiry against its clock at authorization. An expired or revoked mandate cannot authorize new protected actions. Expiry does not undo completed work or guarantee interruption of inference already in progress.

Renewal requires an explicit new decision including risks, restrictions and scopes. Refresh the dashboard and review affected evidence again. A new ID neither revives old certificates or approvals nor activates an employee. If a historical binding cannot be reissued through a supported workflow, stop for review. Never edit historical rows, recreate an employee, or use first placement again to bypass mobility. Placement and runtime require separate explicit decisions.
