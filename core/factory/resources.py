"""Atomic, fenced monthly reservations. No inferred monetary price."""

from datetime import datetime, timezone
from sqlalchemy import select, text
from sqlalchemy.dialects.postgresql import insert
from core.agents.budget import BudgetExceeded
from core.orchestration.lifecycle import owned_task
from core.factory.models import (
    FactoryBudget,
    FactoryPeriod,
    FactoryReservation,
    FactoryLedger,
    FactoryPrice,
)
from core.factory.service import placement, ancestors, is_internal, model_policy, operational_placement_agreement


def active_executions(db, unit_id, exclude=None):
    from infrastructure.database.models import Task

    rows = (
        db.query(FactoryReservation)
        .join(Task, Task.id == FactoryReservation.task_id)
        .filter(
            Task.status.in_(["Running", "CancellationRequested"]),
            Task.lease_token.is_not(None),
            Task.lease_generation == FactoryReservation.generation,
        )
        .all()
    )
    # A settled tool retains its execution slot until the task finishes or loses
    # its lease. Model and tool reservations for one execution count only once.
    return len(
        {
            r.execution_id
            for r in rows
            if r.execution_id != exclude
            and any(p.startswith(unit_id + ":") for p in r.period_ids)
        }
    )


def reserve(db, task, execution_id, kind, tokens=0):
    op_ag = operational_placement_agreement(db, task)
    if op_ag is not None:
        from infrastructure.database.models import CompanyAccountingHold, PlacementRequest
        req = db.get(PlacementRequest, op_ag.placement_request_id)
        if not req or req.company_id != task.company_id:
            raise BudgetExceeded("Operational placement request is missing or mismatched")
        if req.reserved_amount and req.reserved_amount > 0:
            hold = (
                db.query(CompanyAccountingHold)
                .filter_by(
                    placement_request_id=req.id,
                    company_id=task.company_id,
                    cost_center_id=req.cost_center_id,
                    status="Held",
                )
                .first()
            )
            if not hold:
                raise BudgetExceeded("Operational placement accounting hold is missing or released")
        return None
    if not is_internal(db, task.company_id):
        return None
    # Runtime already holds the fenced task lock. Preserve A's pending token and
    # iteration updates before populate_existing reloads authoritative ownership.
    db.flush()
    owned_task(db, task.id, task.lease_token, task.lease_generation)
    db.execute(text("SELECT pg_advisory_xact_lock(1020241002)"))
    p = placement(db, task.assignment_id)
    path = ancestors(db, p.unit_id) + [task.assignment_id]
    policies = (
        db.execute(
            select(FactoryBudget)
            .where(FactoryBudget.unit_id.in_(path))
            .order_by(FactoryBudget.unit_id)
            .with_for_update()
        )
        .scalars()
        .all()
    )
    if not any(x.unit_id == task.company_id for x in policies):
        raise BudgetExceeded("Factory budget is required")
    previous = (
        db.query(FactoryReservation)
        .filter_by(
            task_id=task.id,
            execution_id=execution_id,
            generation=task.lease_generation,
            kind=kind,
        )
        .first()
    )
    if previous:
        return previous
    period = datetime.now(timezone.utc).strftime("%Y-%m")
    rows = []
    for policy in policies:
        key = policy.unit_id + ":" + period
        db.execute(
            insert(FactoryPeriod)
            .values(
                id=key,
                unit_id=policy.unit_id,
                period=period,
                consumed=0,
                reserved=0,
                tools=0,
                active=0,
            )
            .on_conflict_do_nothing()
        )
        bucket = db.execute(
            select(FactoryPeriod).where(FactoryPeriod.id == key).with_for_update()
        ).scalar_one()
        active = active_executions(db, policy.unit_id, execution_id)
        if (
            bucket.consumed + bucket.reserved + tokens > policy.token_limit
            or active >= policy.concurrency_limit
            or (
                kind == "tool"
                and policy.tool_limit is not None
                and bucket.tools + 1 > policy.tool_limit
            )
        ):
            raise BudgetExceeded("Factory resource limit reached")
        rows.append(bucket)
    row = FactoryReservation(
        task_id=task.id,
        execution_id=execution_id,
        generation=task.lease_generation,
        kind=kind,
        period_ids=[r.id for r in rows],
        proposed=tokens,
    )
    if kind == "model":
        from infrastructure.database.models import CompanyAssignment, AgentVersion

        a = db.get(CompanyAssignment, task.assignment_id)
        v = db.get(AgentVersion, a.version_id)
        spec = v.spec_snapshot
        price = (
            db.query(FactoryPrice)
            .filter(
                FactoryPrice.provider == spec.get("provider_name", "ollama"),
                FactoryPrice.model == spec.get("model_name", "qwen2.5:3b"),
                FactoryPrice.valid_from <= datetime.now(timezone.utc),
            )
            .order_by(FactoryPrice.valid_from.desc(), FactoryPrice.id)
            .first()
        )
        if price:
            row.price_id = price.id
    db.add(row)
    db.flush()
    for r in rows:
        r.reserved += tokens
        r.active += 1
        r.tools += int(kind == "tool")
    db.add(FactoryLedger(reservation_id=row.id, event="RESERVED", tokens=tokens))
    db.flush()
    return row


def settle(
    db,
    row,
    task,
    actual=None,
    source="estimated",
    recovery=False,
    prompt_tokens=None,
    completion_tokens=None,
):
    if row is None:
        return
    # Recovery is invoked only by the expired-task reconciler holding the task lock.
    if not recovery:
        owned_task(db, task.id, task.lease_token, task.lease_generation)
    row = db.execute(
        select(FactoryReservation)
        .where(FactoryReservation.id == row.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).scalar_one()
    if row.state != "RESERVED":
        return
    amount = row.proposed if actual is None else actual
    rows = (
        db.execute(
            select(FactoryPeriod)
            .where(FactoryPeriod.id.in_(row.period_ids))
            .order_by(FactoryPeriod.id)
            .with_for_update()
        )
        .scalars()
        .all()
    )
    for bucket in rows:
        bucket.reserved -= row.proposed
        bucket.consumed += amount
        bucket.active -= 1
    row.actual = amount
    row.state = "UNCERTAIN" if actual is None else "SETTLED"
    row.usage_source = source
    if (
        row.price_id
        and actual is not None
        and prompt_tokens is not None
        and completion_tokens is not None
    ):
        from decimal import Decimal

        price = db.get(FactoryPrice, row.price_id)
        row.estimated_cost = (
            Decimal(prompt_tokens) * price.input_price
            + Decimal(completion_tokens) * price.output_price
        ) / Decimal(price.per_tokens)
    if actual is not None and actual > row.proposed:
        from core.orchestration.lifecycle import audit

        audit(
            db,
            task,
            "factory.actual_usage_above_reservation",
            {"reserved": row.proposed, "actual": actual},
        )
    db.add(FactoryLedger(reservation_id=row.id, event=row.state, tokens=amount))
    db.flush()


def settle_open(db, task, recovery=False):
    if not is_internal(db, task.company_id):
        return
    for row in (
        db.query(FactoryReservation)
        .filter_by(task_id=task.id, state="RESERVED")
        .order_by(FactoryReservation.id)
        .all()
    ):
        settle(db, row, task, recovery=recovery)
