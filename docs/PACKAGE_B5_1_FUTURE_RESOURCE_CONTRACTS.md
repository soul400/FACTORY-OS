# B5.1 — Future accounting contracts for B6 and B8

**Design only.** No customer ledger, capacity service, plan dispatch or billing behavior is activated here. B5 administrative actual_tokens stays null. An estimate, a nomination and a human planning decision cannot reserve funds or launch a worker.

## Ownership and units

| Boundary | Responsible party | Proposed invariant |
|---|---|---|
| Factory | Factory owner | B2 internal ledger pays for manufacturing and Academy work. A client cannot inherit a factory funding source. |
| Tenant | Authorized company owner | One explicit payer per metered action and currency. Tenant-specific limits and independently authorized price book. |
| Department and team | Delegated unit manager | Consumption checks every applicable ancestor. Ancestor buckets are enforcement views of the same charge. |
| Assignment | Employment authority | Pin tenant, contract epoch, employee revision, limits, start and end. No shared-client allowance. |
| Task | Runtime | Pin an execution attempt, purpose, reservation ID and model/tool identity. A retry creates a new attempt only for a genuinely new effect. |
| Plan and workflow | B8 orchestrator | Aggregate only bindings proved by an authorized run manifest. One economic fact can appear in multiple views but contributes once to the payer total. |

Use UTC half-open periods and pin the period ID at admission even if settlement crosses a boundary. Store input/output tokens separately, active milliseconds, wall elapsed, tool count, price version, currency and exact decimal amounts. Missing price or missing execution linkage yields null cost, with a separate known subtotal and completeness flag. Never silently sum currencies.

## Transaction and failure contract

1. Check current user, tenant membership, assignment, contract epoch, qualification, tool decision, purpose and emergency stop. A separate short-lived run permit references the approved plan and workflow revisions, expected hashes, allowed tasks, tenant and payer.
2. Lock applicable capacity and budget records in a stable order. Check proposed usage plus consumed and outstanding amounts against all ceilings. Reject the whole admission if any check fails. Do not replace current safety locks without a concurrency proof.
3. Capacity leases cover model slots, RAM/VRAM and overlapping assignments. They expire by fenced ownership and are distinct from monetary reservations. Releasing a slot does not refund model usage.
4. Atomically record the task binding, reservation and audit/outbox event. Use a unique payer, purpose, action ID and attempt tuple. Same key and content replays the result. A different payload conflicts. Authorize again before the external effect. Do not hold transaction locks through inference.
5. Settle once under task generation and reservation lock. Charge measured usage, retain conservative unknown amounts as UNCERTAIN and keep refunds as explicit linked adjustments. An overrun is recorded in full and blocks new admission pending review. Never turn missing response into zero cost.
6. Recovery fences the old owner. Reuse completed effects, quarantine unknown effects, charge outstanding uncertain usage once and exclude lease downtime from active duration. Reconcile open reservations with execution and heartbeat records. A cancelled task still pays for committed work.

## Mandatory future verification

Exercise simultaneous last-slot requests, two tenants sharing a template, UTC rollover, retired prices, stale generation, loss after provider dispatch, late responses, partial tool failure, zero estimate, cancellation, duplicate settlement and a mismatched tenant binding. Recompute per-payer facts independently and compare each ancestor's constraint totals. Any orphan, unexplained difference, silent refund or charge without an authorized execution blocks acceptance. B5.1 does not certify these future contracts.
