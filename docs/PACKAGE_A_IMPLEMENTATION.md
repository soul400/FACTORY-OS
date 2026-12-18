# FACTORY OS — Package A runtime hardening

Base upstream: `71ec86ceea115e7a849017252c7657a6ea639c32`.
Development branch: `codex/runtime-hardening`. All development and validation
are local. GitHub rejected branch creation with HTTP 403; no remote branch
or merge has been created.

## Implemented

- Operator bootstrap guarded by a high-entropy configured secret, PBKDF2-HMAC-SHA256
  salted password storage, five-attempt lockout, expiring hashed session tokens,
  HttpOnly SameSite session cookie, authenticated local API and web login gate.
  Operator identity comes from the session rather than a decision payload.
- Executable tool registry derives permissions on the server; empty allowlists
  and absent permissions deny execution. Policies apply before approval.
  Approvals are bound to a digest of task, agent, tool, permission, objective
  and input. A decision must match the pending action; an approved tool effect
  is consumed once. Unsupported external and destructive actions fail closed.
- PostgreSQL task leases, generation fencing, periodic heartbeat, bounded
  retries and backoff, cooperative cancellation, conservative recovery of
  unknown effects, terminal parent aggregation and dependency failure propagation.
  Executive plans and sequential workflow tasks/dependencies are committed as
  one transaction.
- Six resource limits, cumulative reservation across attempts, actual vs estimated
  usage, Ollama output limit, active-agent and emergency-stop checks before
  tool/model calls and before result finalization.
- General verified Agent-scoped professional memory only, limited to five
  records and 1500 characters. Team/Organization/KnowledgeBase integration is
  deferred until a task has an enforced company context in Package B.
- Atomic workspace file replacement and a durable per-task tool-effect journal.
  Workspace root uses the stable agent ID; existing legacy name-based
  directories are not moved or deleted. Plan an explicit mapping/copy after
  reviewing existing data.
- Liveness and readiness separated. Readiness returns 503 when PostgreSQL,
  worker heartbeat, or Ollama is unavailable. Authenticated dashboard reads
  degraded status. Transaction-aware audit events for the core runtime.
- Additive migration 0008, test URL guard, non-admin role and actual server
  identity verification, test workspace isolation, test data cleanup, tests of
  ownership, authorization, cancellation, budget and effect reconciliation.

## Acceptance and boundaries

This is a local implementation candidate, not a production acceptance.
The suite uses a real isolated PostgreSQL 16.2 cluster. Without
`FACTORY_TEST_REAL_OLLAMA=1`, the model adapter is explicitly substituted
for deterministic engineering tests. A real local Ollama inference test and
Windows operational acceptance remain required. No production database was
migrated, no production backups were read, and no external effects were sent.

The user approved Package A and the future company-isolation work is Package B.
Organization/team/knowledge data must not be automatically injected until that
work establishes the company context. No general cloud adapter, autonomous
external publishing, external write adapter, or company data-isolation
acceptance is implied by the current changes. Model prompt-token estimation
is conservative/approximate and reconciled with actual provider usage;
transport calls cannot be forcibly interrupted after a side effect has begun.
Pending or uncertain tool effects must be reviewed, never blindly replayed.
Existing pending approvals without action digests cannot be approved; cancel
and recreate only after reviewing the original task. Legacy running leaves
without a valid lease are flagged for reconciliation; legacy parent plans are
settled from child status. No preexisting records are deleted by upgrade.

Bootstrap assumes the documented previous state of an empty users table.
For an installation with existing user rows without password hashes,
review and prepare an explicit protected credential-enrollment migration or
operator recovery before rollout. Do not delete existing users to bootstrap.
No automatic credential or workspace migration is performed.

## Reproduce tests

PowerShell in a dedicated development checkout, after installing dependencies.
Provision a separate PostgreSQL database exactly named `factory_os_test` and
a dedicated role `factory_os_tester`, with no administrative or production
access. In a shared database server, ensure the role cannot CONNECT to
`factory_os`; a separate development cluster is preferable.

```powershell
$env:APP_ENV = "test"
$env:TEST_DATABASE_URL = "postgresql+psycopg://factory_os_tester:<test-password>@127.0.0.1:5432/factory_os_test"
python -m pytest -q
pnpm --dir apps/web build
```

Run with a configured local Ollama and `FACTORY_TEST_REAL_OLLAMA=1` for a
separate real-model acceptance. Test fixtures intentionally truncate only the
validated disposable test database after migration; no DATABASE_URL fallback.

## Installation gate

Before rollout: review the exact diff and upstream base, verify GitHub write
access and branch publication, back up the target PostgreSQL database,
verify actual restore into an isolated database, validate existing users and
workspace paths plus in-flight/legacy tasks, stop old API/worker, migrate
the verified copy first, and obtain operational acceptance on Windows.
Do not start an old worker against revision 0008. The downgrade removes
new runtime metadata and credentials, so restore a validated backup if
rollback must retain those historical values. On a fresh installation use
a high-entropy private BOOTSTRAP_SECRET (minimum 32 characters), create the
first owner through the UI, and remove the bootstrap secret afterward.
Keep API bound to loopback. TLS deployment requires secure session cookies
and explicit trusted origins if network deployment is introduced.
