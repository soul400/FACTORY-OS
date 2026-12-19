"""Factory capabilities, references, placement and cumulative reservation invariants."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
import pytest
from apps.api.main import app
from apps.worker.runner import run_once
from infrastructure.database.session import SessionLocal, engine
from infrastructure.database.models import (
    Task,
    AgentExecution,
    User,
    CompanyAssignment,
    CompanyMemory,
    SkillVersion,
)
from core.factory.models import *
from core.factory.service import initialize, authorize, ScopeDenied, digest_reference
from core.factory.resources import reserve, settle
from core.orchestration.queue import claim_next_queued_task
from core.agents.budget import BudgetExceeded

client = TestClient(app)
F = "/api/v2/factory"


def test_database_rejects_cross_unit_reference_use_and_reservation_rebinding():
    root, ds = setup()
    aa, bb = employee(ds[0]["id"]), employee(ds[1]["id"])
    ref = post(
        F + "/knowledge",
        {
            "unit_id": ds[1]["id"],
            "title": "Other unit",
            "content": "PRIVATE",
            "source": "neutral fixture",
        },
    )
    task(aa)
    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="scope-guard")
        execution = AgentExecution(
            task_id=row.id, agent_id=row.agent_id, status="Running"
        )
        db.add(execution)
        db.flush()
        for assignment in (aa, bb):
            with pytest.raises(IntegrityError), db.begin_nested():
                db.add(
                    FactorySkillUse(
                        reference_id=ref["id"],
                        execution_id=execution.id,
                        assignment_id=assignment,
                    )
                )
                db.flush()
        reservation = reserve(db, row, execution.id, "model", 100)
        db.commit()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(
                text("UPDATE factory_reservations SET period_ids='[]' WHERE id=:id"),
                {"id": reservation.id},
            )
        other_task_id = task(bb)
        with pytest.raises(IntegrityError), db.begin_nested():
            db.execute(
                text(
                    "INSERT INTO factory_reservations(id,task_id,execution_id,generation,kind,period_ids,proposed,state,created_at) VALUES('invalid-context',:task,:execution,1,'model',:periods,1,'RESERVED',now())"
                ),
                {
                    "task": other_task_id,
                    "execution": execution.id,
                    "periods": __import__("json").dumps(reservation.period_ids),
                },
            )


def post(path, body={}):
    r = client.post(path, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


def setup(limit=20000):
    root = post(F + "/initialize", {"token_limit": limit, "concurrency_limit": 2})["id"]
    units = client.get(F + "/organization/chart").json()
    departments = [x for x in units if x["kind"] == "department"]
    return root, departments


def employee(unit):
    from uuid import uuid4

    a = post(
        "/agents",
        {
            "name": "Neutral employee " + uuid4().hex[:8],
            "role": "Analyst",
            "allowed_tools": ["workspace_write", "system_analyze"],
            "permission_classes": ["Analyze", "WriteWorkspace"],
        },
    )["id"]
    return post(
        F + "/workforce/assignments",
        {
            "agent_id": a,
            "role": "Internal analyst",
            "unit_id": unit,
            "reason": "Synthetic neutral assignment",
            "allowed_tools": ["workspace_write", "system_analyze"],
            "permission_classes": ["Analyze", "WriteWorkspace"],
        },
    )["id"]


def task(a, title="Neutral work"):
    return post(
        F + "/tasks",
        {
            "assignment_id": a,
            "title": title,
            "objective": "Summarize only authorized references",
        },
    )["id"]


def policy():
    assert (
        client.put(
            F + "/models/policies", json={"provider": "ollama", "model": "qwen2.5:3b"}
        ).status_code
        == 200
    )


def test_factory_action_approval_rejection_and_retry_keep_scoped_context(monkeypatch):
    from infrastructure.database.models import ApprovalRequest, ToolEffect
    from core.models.gateway import ModelGateway, ModelResponse, ModelGatewayError

    root, ds = setup()
    assignment = employee(ds[0]["id"])
    policy()
    with SessionLocal() as db:
        agent_id = db.get(CompanyAssignment, assignment).agent_id
    post(
        "/api/v1/governance/policies",
        {
            "name": "Neutral scoped local-write review",
            "agent_id": agent_id,
            "allowed_classes": ["WriteWorkspace", "Analyze"],
            "requires_approval_classes": ["WriteWorkspace"],
        },
    )
    for decision in ("Approved", "Rejected"):
        tid = post(
            F + "/tasks",
            {
                "assignment_id": assignment,
                "title": "Neutral local approval " + decision,
                "objective": "Neutral reviewed write",
                "requested_tool": "workspace_write",
                "input_payload": {"path": decision + ".txt", "content": "neutral"},
            },
        )["id"]
        assert run_once("factory-approval-check")
        approval = next(
            row for row in client.get(F + "/approvals").json() if row["task_id"] == tid
        )
        endpoint = F + "/approvals/" + approval["id"] + "/decide"
        assert (
            client.post(
                endpoint, json={"decision": decision, "action_digest": "0" * 64}
            ).status_code
            == 409
        )
        post(
            endpoint, {"decision": decision, "action_digest": approval["action_digest"]}
        )
        assert (
            client.post(
                endpoint,
                json={"decision": decision, "action_digest": approval["action_digest"]},
            ).status_code
            == 409
        )
        if decision == "Approved":
            assert run_once("factory-approved-action")
        with SessionLocal() as db:
            row = db.get(Task, tid)
            assert row.status == ("Completed" if decision == "Approved" else "Failed")
            assert row.company_id == root and row.assignment_id == assignment
            assert db.query(ToolEffect).filter_by(task_id=tid).count() == (
                1 if decision == "Approved" else 0
            )
            assert db.get(ApprovalRequest, approval["id"]).decided_by is not None
    tid = task(assignment, "Neutral factory retry")

    def provider_failed(self, **kwargs):
        # A timeout is automatically retried by A. A non-timeout provider error
        # remains Failed and is eligible for an explicit human retry instead.
        raise ModelGatewayError("Synthetic adapter failure")

    monkeypatch.setattr(ModelGateway, "generate", provider_failed)
    assert run_once("factory-retry-provider-error")
    item = next(row for row in client.get(F + "/tasks").json() if row["id"] == tid)
    assert item["can_retry"] is True
    post(F + "/tasks/" + tid + "/retry")
    monkeypatch.setattr(
        ModelGateway,
        "generate",
        lambda self, **kwargs: ModelResponse(
            "Neutral recovered result", kwargs["model"], "ollama", 12, 4, 1
        ),
    )
    assert run_once("factory-retry-complete")
    with SessionLocal() as db:
        row = db.get(Task, tid)
        assert (
            row.status == "Completed"
            and row.company_id == root
            and row.assignment_id == assignment
            and row.retry_count == 1
        )
    assert all(
        row["difference"] == 0
        for row in client.get(F + "/resources/reconciliation").json()
    )


def test_factory_explicit_singleton_and_client_api_separation():
    assert client.get(F + "/status").json()["initialized"] is False
    root, depts = setup()
    assert len(depts) == 7
    assert (
        post(F + "/initialize", {"token_limit": 1, "concurrency_limit": 1})["id"]
        == root
    )
    assert client.get("/api/v2/companies").json() == []
    for suffix in (
        "assignments",
        "tasks",
        "memories",
        "analytics",
        "approvals",
        "audit",
    ):
        assert client.get(f"/api/v2/companies/{root}/{suffix}").status_code == 404
    with engine.begin() as c:
        assert (
            c.execute(
                text(
                    "select count(*) from virtual_companies where scope_kind='INTERNAL_FACTORY'"
                )
            ).scalar_one()
            == 1
        )
        with pytest.raises(IntegrityError):
            c.execute(
                text(
                    "update virtual_companies set scope_kind='CLIENT_COMPANY' where id=:r"
                ),
                {"r": root},
            )


def test_concurrent_initialization_is_idempotent():
    with SessionLocal() as db:
        owner = db.query(User).filter_by(role="owner").one().id

    def init(_):
        with SessionLocal() as db:
            r = initialize(db, owner, 10000, 1)
            db.commit()
            return r.id

    with ThreadPoolExecutor(2) as pool:
        values = list(pool.map(init, range(2)))
    assert values[0] == values[1]


def test_scoped_role_denies_known_ids_and_live_revoke():
    root, ds = setup()
    unit = ds[0]["id"]
    other = ds[1]["id"]
    # Provisioning application accounts uses the existing owner-controlled client API only in this fixture.
    co = post("/api/v2/companies", {"name": "Neutral regression scope"})["id"]
    u = post(
        f"/api/v2/companies/{co}/operators",
        {"username": "factory-department-user", "password": "synthetic-role-password"},
    )["id"]
    grants = post(
        F + "/access/grants",
        {"user_id": u, "unit_id": unit, "role": "department_manager"},
    )
    with TestClient(app) as op:
        assert (
            op.post(
                "/api/v1/auth/login",
                json={
                    "username": "factory-department-user",
                    "password": "synthetic-role-password",
                },
            ).status_code
            == 200
        )
        rows = op.get(F + "/organization/chart").json()
        assert {x["id"] for x in rows} == {unit}
        assert op.get(F + "/resources/ledger").json() == []
        assert (
            op.post(
                F + "/access/grants",
                json={"user_id": u, "unit_id": root, "role": "factory_admin"},
            ).status_code
            == 403
        )
        assert (
            op.post(
                F + "/knowledge",
                json={
                    "unit_id": other,
                    "title": "Not allowed",
                    "content": "Hidden",
                    "source": "synthetic",
                },
            ).status_code
            == 403
        )
        for grant in grants:
            post(F + "/access/grants/" + grant["id"] + "/revoke")
        assert op.get(F + "/organization/chart").json() == []


def test_unit_relationships_and_placement_history():
    root, ds = setup()
    a = employee(ds[0]["id"])
    co = post("/api/v2/companies", {"name": "Neutral second scope"})["id"]
    with engine.begin() as db:
        with pytest.raises(IntegrityError):
            db.execute(
                text(
                    "insert into factory_placements(assignment_id,company_id,unit_id,actor_id,reason,created_at) select :a,:co,:unit,id,'invalid',now() from users limit 1"
                ),
                dict(a=a, co=co, unit=ds[0]["id"]),
            )
    moved = post(
        F + "/workforce/assignments/" + a + "/move",
        {
            "unit_id": ds[1]["id"],
            "role": "Neutral destination role",
            "reason": "Approved neutral transfer",
        },
    )
    assert moved["id"] != a
    rows = client.get(F + "/workforce/assignments").json()
    assert len(rows) == 2
    assert next(x for x in rows if x["id"] == a)["ended_at"] is not None
    with engine.begin() as db:
        with pytest.raises(IntegrityError):
            db.execute(
                text("update factory_units set parent_id=id where id=:u"),
                dict(u=ds[0]["id"]),
            )


def test_reviewed_knowledge_prompt_has_only_authorized_unit(monkeypatch):
    root, ds = setup()
    a = employee(ds[0]["id"])
    policy()
    for unit, marker in [(ds[0]["id"], "UNIT_A_ONLY"), (ds[1]["id"], "UNIT_B_PRIVATE")]:
        r = post(
            F + "/knowledge",
            {
                "unit_id": unit,
                "title": marker,
                "content": marker,
                "source": "synthetic reference",
            },
        )
        post(
            F + "/references/" + r["id"] + "/review",
            {"digest": r["digest"], "decision": "Approved"},
        )
    post(
        F + "/knowledge",
        {
            "unit_id": ds[0]["id"],
            "title": "Unreviewed",
            "content": "UNREVIEWED_PRIVATE",
            "source": "synthetic",
        },
    )
    from core.models.gateway import ModelGateway, ModelResponse

    seen = []

    def model(self, **kw):
        seen.append(kw)
        return ModelResponse("ok", kw["model"], "ollama", 10, 2, 1)

    monkeypatch.setattr(ModelGateway, "generate", model)
    t = task(a)
    assert run_once("factory-reference-worker")
    assert len(seen) == 1 and "UNIT_A_ONLY" in seen[0]["user_prompt"]
    assert (
        "UNIT_B_PRIVATE" not in seen[0]["user_prompt"]
        and "UNREVIEWED_PRIVATE" not in seen[0]["user_prompt"]
    )
    assert client.get(F + "/tasks").json()[0]["status"] == "Completed"


def test_skill_pin_digest_review_and_revoke():
    root, ds = setup()
    a = employee(ds[0]["id"])
    unit = ds[0]["id"]
    r = post(
        F + "/skills/import",
        {
            "unit_id": unit,
            "name": "Neutral skill",
            "instructions": "Use neutral vocabulary",
            "source": "synthetic manifest",
            "associated_tools": ["system_analyze"],
        },
    )
    assert r["state"] == "Pending"
    assert (
        client.post(
            F + "/skills/grants", json={"assignment_id": a, "reference_id": r["id"]}
        ).status_code
        == 409
    )
    assert (
        client.post(
            F + "/references/" + r["id"] + "/review",
            json={"digest": "0" * 64, "decision": "Approved"},
        ).status_code
        == 409
    )
    post(
        F + "/references/" + r["id"] + "/review",
        {"digest": r["digest"], "decision": "Approved"},
    )
    post(F + "/skills/grants", {"assignment_id": a, "reference_id": r["id"]})
    newer = post(
        F + "/skills/import",
        {
            "unit_id": unit,
            "name": "New neutral skill",
            "instructions": "NEW_UNAPPROVED",
            "source": "synthetic manifest",
            "previous_id": r["id"],
        },
    )
    assert newer["state"] == "Pending"
    post(
        F + "/references/" + r["id"] + "/review",
        {"digest": r["digest"], "decision": "Revoked"},
    )
    assert (
        client.post(
            F + "/skills/grants", json={"assignment_id": a, "reference_id": r["id"]}
        ).status_code
        == 409
    )
    assert (
        client.post(
            F + "/skills/import",
            json={
                "unit_id": unit,
                "name": "Unsafe",
                "instructions": "text",
                "source": "synthetic",
                "shell": "execute",
            },
        ).status_code
        == 422
    )


def test_resource_reservation_settles_once_and_keeps_period():
    root, ds = setup(10000)
    a = employee(ds[0]["id"])
    t = task(a)
    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="factory-budget")
        ex = AgentExecution(task_id=row.id, agent_id=row.agent_id, status="Running")
        db.add(ex)
        db.flush()
        r = reserve(db, row, ex.id, "model", 100)
        db.commit()
        original = r.period_ids
        settle(db, r, row, 70, "actual")
        db.commit()
        settle(db, r, row, 70, "actual")
        db.commit()
        assert r.period_ids == original
        b = db.query(FactoryPeriod).one()
        assert b.consumed == 70 and b.reserved == 0 and b.active == 0
        assert db.query(FactoryLedger).count() == 2
        assert r.estimated_cost is None


def test_budget_denial_has_no_partial_reservation():
    root, ds = setup(50)
    a = employee(ds[0]["id"])
    t = task(a)
    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="factory-small")
        ex = AgentExecution(task_id=row.id, agent_id=row.agent_id, status="Running")
        db.add(ex)
        db.commit()
        with pytest.raises(BudgetExceeded):
            reserve(db, row, ex.id, "model", 51)
        db.rollback()
        assert db.query(FactoryReservation).count() == 0


def test_atomic_budget_competition():
    root, ds = setup(100)
    aa = [employee(ds[i]["id"]) for i in range(2)]
    [task(a) for a in aa]

    def work(i):
        with SessionLocal() as db:
            row = claim_next_queued_task(db, worker_id="factory-race-" + str(i))
            ex = AgentExecution(task_id=row.id, agent_id=row.agent_id, status="Running")
            db.add(ex)
            db.commit()
            try:
                reserve(db, row, ex.id, "model", 70)
                db.commit()
                return True
            except BudgetExceeded:
                db.rollback()
                return False

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(work, range(2)))
    assert sorted(results) == [False, True]
    with SessionLocal() as db:
        assert db.query(FactoryPeriod).one().reserved == 70


def test_factory_downgrade_refused():
    setup()
    from alembic import command
    from alembic.config import Config

    with pytest.raises(RuntimeError, match="Refusing downgrade"):
        command.downgrade(Config("alembic.ini"), "0009_company_scope")


def test_budget_lowering_does_not_remove_history():
    root, ds = setup(1000)
    a = employee(ds[0]["id"])
    task(a)
    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="lowering")
        ex = AgentExecution(task_id=row.id, agent_id=row.agent_id, status="Running")
        db.add(ex)
        db.flush()
        r = reserve(db, row, ex.id, "model", 500)
        db.commit()
        assert (
            client.put(
                F + "/resources/budgets",
                json={"unit_id": root, "token_limit": 100, "concurrency_limit": 2},
            ).status_code
            == 200
        )
        assert db.query(FactoryPeriod).one().reserved == 500
        settle(db, r, row, 400, "actual")
        db.commit()
        assert db.query(FactoryPeriod).one().consumed == 400
        with pytest.raises(BudgetExceeded):
            reserve(db, row, ex.id, "tool", 0)


def test_period_boundary_stays_on_original_reservation(monkeypatch):
    root, ds = setup()
    a = employee(ds[0]["id"])
    task(a)
    import core.factory.resources as resources

    class Before:
        @staticmethod
        def now(tz):
            return datetime(2030, 1, 31, 23, 59, 59, tzinfo=timezone.utc)

    class After:
        @staticmethod
        def now(tz):
            return datetime(2030, 2, 1, 0, 0, 1, tzinfo=timezone.utc)

    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="period")
        ex = AgentExecution(task_id=row.id, agent_id=row.agent_id, status="Running")
        db.add(ex)
        db.flush()
        monkeypatch.setattr(resources, "datetime", Before)
        r = reserve(db, row, ex.id, "model", 100)
        db.commit()
        monkeypatch.setattr(resources, "datetime", After)
        settle(db, r, row, 80, "actual")
        db.commit()
        assert db.query(FactoryPeriod).one().period == "2030-01"
        assert db.query(FactoryPeriod).one().consumed == 80


def test_stale_worker_cannot_settle_factory_ledger():
    root, ds = setup()
    a = employee(ds[0]["id"])
    task(a)
    from core.orchestration.lifecycle import LostLease

    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="fenced")
        ex = AgentExecution(task_id=row.id, agent_id=row.agent_id, status="Running")
        db.add(ex)
        db.flush()
        r = reserve(db, row, ex.id, "model", 100)
        db.commit()
        with engine.begin() as other:
            other.execute(
                text(
                    "update tasks set lease_generation=lease_generation+1 where id=:t"
                ),
                dict(t=row.id),
            )
        with pytest.raises(LostLease):
            settle(db, r, row, 10, "actual")
        db.rollback()
        assert db.query(FactoryReservation).one().state == "RESERVED"


def test_unit_budget_failure_is_atomic_across_levels():
    root, ds = setup(1000)
    unit = ds[0]["id"]
    a = employee(unit)
    task(a)
    assert (
        client.put(
            F + "/resources/budgets",
            json={"unit_id": unit, "token_limit": 10, "concurrency_limit": 1},
        ).status_code
        == 200
    )
    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="partial")
        ex = AgentExecution(task_id=row.id, agent_id=row.agent_id, status="Running")
        db.add(ex)
        db.commit()
        with pytest.raises(BudgetExceeded):
            reserve(db, row, ex.id, "model", 20)
        db.rollback()
        assert db.query(FactoryReservation).count() == 0
        assert all(b.reserved == 0 for b in db.query(FactoryPeriod).all())


def test_reference_revision_is_immutable_and_backing_org_guarded():
    root, ds = setup()
    r = post(
        F + "/knowledge",
        {
            "unit_id": ds[0]["id"],
            "title": "Neutral immutable",
            "content": "Version one",
            "source": "synthetic",
        },
    )
    other = post("/api/v2/companies", {"name": "Neutral relation fixture"})
    with engine.connect() as db:
        with pytest.raises(IntegrityError):
            with db.begin():
                db.execute(
                    text("update factory_references set digest='tampered' where id=:r"),
                    dict(r=r["id"]),
                )
        with pytest.raises(IntegrityError):
            with db.begin():
                db.execute(
                    text(
                        "update departments set organization_id=(select organization_id from virtual_companies where id=:other) where id=:d"
                    ),
                    dict(other=other["id"], d=ds[0]["id"]),
                )


def test_reviewed_skill_context_is_pinned_and_revocation_immediate(monkeypatch):
    root, ds = setup()
    a = employee(ds[0]["id"])
    policy()
    r = post(
        F + "/skills/import",
        {
            "unit_id": ds[0]["id"],
            "name": "Neutral pinned",
            "instructions": "PINNED_REVIEWED_SKILL",
            "source": "synthetic",
        },
    )
    post(
        F + "/references/" + r["id"] + "/review",
        {"digest": r["digest"], "decision": "Approved"},
    )
    post(F + "/skills/grants", {"assignment_id": a, "reference_id": r["id"]})
    post(
        F + "/skills/import",
        {
            "unit_id": ds[0]["id"],
            "name": "Neutral new",
            "instructions": "NEW_PENDING_SKILL",
            "source": "synthetic",
            "previous_id": r["id"],
        },
    )
    from core.models.gateway import ModelGateway, ModelResponse

    prompts = []

    def model(self, **kw):
        prompts.append(kw["user_prompt"])
        return ModelResponse("ok", kw["model"], "ollama", 10, 2, 1)

    monkeypatch.setattr(ModelGateway, "generate", model)
    task(a)
    assert run_once("skill-pinned")
    assert (
        "PINNED_REVIEWED_SKILL" in prompts[-1]
        and "NEW_PENDING_SKILL" not in prompts[-1]
    )
    post(
        F + "/references/" + r["id"] + "/review",
        {"digest": r["digest"], "decision": "Revoked"},
    )
    task(a)
    assert run_once("skill-revoked")
    assert "PINNED_REVIEWED_SKILL" not in prompts[-1]


def test_disabled_registered_provider_stops_before_tool(monkeypatch):
    root, ds = setup()
    a = employee(ds[0]["id"])
    policy()
    with engine.begin() as db:
        db.execute(
            text(
                "update model_providers set is_enabled=false where name='factory-ollama'"
            )
        )
    t = post(
        F + "/tasks",
        {
            "assignment_id": a,
            "title": "Disabled provider",
            "objective": "Must not execute",
            "requested_tool": "workspace_write",
            "input_payload": {"path": "disabled.txt", "content": "not permitted"},
        },
    )["id"]
    assert run_once("disabled-provider")
    with SessionLocal() as db:
        from infrastructure.database.models import ToolEffect

        assert db.query(ToolEffect).count() == 0
        assert db.get(Task, t).failure_category == "permission_denied"


def test_archived_unit_remains_readable_and_can_be_reactivated():
    root, ds = setup()
    u = ds[0]
    a = employee(u["id"])
    body = {k: u[k] for k in ("name_ar", "name_en", "purpose")}
    assert (
        client.patch(
            F + "/organization/units/" + u["id"], json={**body, "archived": True}
        ).status_code
        == 200
    )
    assert any(
        x["id"] == u["id"] and x["archived"]
        for x in client.get(F + "/organization/chart").json()
    )
    assert any(x["id"] == a for x in client.get(F + "/workforce/assignments").json())
    assert (
        client.patch(
            F + "/organization/units/" + u["id"], json={**body, "archived": False}
        ).status_code
        == 200
    )


def test_factory_reservation_preserves_pending_a_counters_and_reconciles_recovery():
    root, ds = setup()
    a = employee(ds[0]["id"])
    task(a)
    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="pending-a-counters")
        ex = AgentExecution(task_id=row.id, agent_id=row.agent_id, status="Running")
        db.add(ex)
        db.flush()
        from core.agents.budget import reserve_generation, BudgetLimits

        estimated, cap = reserve_generation(row, BudgetLimits(), "Neutral prompt")
        reservation = reserve(db, row, ex.id, "model", estimated + cap)
        db.commit()
        db.refresh(row)
        assert row.reserved_tokens == reservation.proposed and row.iterations == 1
        from core.factory.resources import settle_open
        from core.orchestration.lifecycle import bounded_failure
        from infrastructure.database.models import ModelUsage

        settle_open(db, row, recovery=True)
        db.add(
            ModelUsage(
                execution_id=ex.id,
                provider_name="unknown",
                model_name="test",
                prompt_tokens=row.reserved_tokens,
                usage_source="estimated",
                estimated_tokens=row.reserved_tokens,
            )
        )
        bounded_failure(
            row, "worker_lost", "Synthetic deterministic recovery", retryable=True
        )
        db.commit()
        assert row.cumulative_prompt_tokens == reservation.actual
        assert db.query(ModelUsage).one().prompt_tokens == reservation.actual


def test_factory_account_has_no_implicit_access_and_role_types_are_enforced():
    root, ds = setup()
    user = post(
        F + "/access/accounts",
        {"username": "neutral-factory-user", "password": "synthetic-account-password"},
    )
    with TestClient(app) as operator:
        assert (
            operator.post(
                "/api/v1/auth/login",
                json={
                    "username": user["username"],
                    "password": "synthetic-account-password",
                },
            ).status_code
            == 200
        )
        assert operator.get(F + "/status").status_code == 403
        assert operator.get("/agents").status_code == 403
    assert (
        client.post(
            F + "/access/grants",
            json={
                "user_id": user["id"],
                "unit_id": ds[0]["id"],
                "role": "team_supervisor",
            },
        ).status_code
        == 409
    )
    post(
        F + "/access/grants",
        {"user_id": user["id"], "unit_id": ds[0]["id"], "role": "hr_manager"},
    )
    with TestClient(app) as operator:
        assert (
            operator.post(
                "/api/v1/auth/login",
                json={
                    "username": user["username"],
                    "password": "synthetic-account-password",
                },
            ).status_code
            == 200
        )
        assert operator.get(F + "/status").status_code == 200
        assert (
            operator.post(
                F + "/access/accounts",
                json={
                    "username": "forbidden-user",
                    "password": "synthetic-account-password",
                },
            ).status_code
            == 403
        )


def test_concurrency_slot_survives_completed_tool_until_task_finishes():
    root, ds = setup(10000)
    assert (
        client.put(
            F + "/resources/budgets",
            json={"unit_id": root, "token_limit": 10000, "concurrency_limit": 1},
        ).status_code
        == 200
    )
    a = employee(ds[0]["id"])
    b = employee(ds[1]["id"])
    task(a)
    task(b)
    with SessionLocal() as one, SessionLocal() as two:
        t1 = claim_next_queued_task(one, worker_id="slot-one")
        e1 = AgentExecution(task_id=t1.id, agent_id=t1.agent_id, status="Running")
        one.add(e1)
        one.flush()
        r = reserve(one, t1, e1.id, "tool", 0)
        one.commit()
        settle(one, r, t1, 0, "actual")
        one.commit()
        t2 = claim_next_queued_task(two, worker_id="slot-two")
        e2 = AgentExecution(task_id=t2.id, agent_id=t2.agent_id, status="Running")
        two.add(e2)
        two.commit()
        with pytest.raises(BudgetExceeded):
            reserve(two, t2, e2.id, "model", 10)
        two.rollback()
        from core.orchestration.lifecycle import clear_lease

        t1.status = "Completed"
        clear_lease(t1)
        one.commit()
        reserve(two, t2, e2.id, "model", 10)
        two.commit()


def test_initialization_does_not_repurpose_existing_organization():
    from infrastructure.database.models import Organization, VirtualCompany

    with SessionLocal() as db:
        original = Organization(
            name="FACTORY OS internal organization",
            description="Preexisting neutral fixture",
        )
        db.add(original)
        db.commit()
        identity = original.id
    assert (
        client.post(
            F + "/initialize", json={"token_limit": 1000, "concurrency_limit": 1}
        ).status_code
        == 409
    )
    with SessionLocal() as db:
        assert (
            db.get(Organization, identity).description == "Preexisting neutral fixture"
        )
        assert (
            db.query(VirtualCompany).filter_by(scope_kind="INTERNAL_FACTORY").count()
            == 0
        )


@pytest.mark.parametrize(
    "role",
    [
        "factory_admin",
        "hr_manager",
        "department_manager",
        "team_supervisor",
        "reviewer",
        "resource_manager",
        "operator",
        "auditor",
    ],
)
def test_capability_role_matrix_and_legacy_bypass_denial(role):
    from core.factory.service import ROLES

    root, ds = setup()
    unit = root if role == "factory_admin" else ds[0]["id"]
    if role == "team_supervisor":
        unit = post(
            F + "/organization/units",
            {
                "parent_id": unit,
                "kind": "team",
                "code": "matrix-team",
                "name_ar": "فريق اختبار محايد",
                "name_en": "Neutral matrix team",
                "purpose": "Synthetic role validation",
            },
        )["id"]
    user = post(
        F + "/access/accounts",
        {"username": "matrix-" + role, "password": "synthetic-matrix-password"},
    )
    post(F + "/access/grants", {"user_id": user["id"], "unit_id": unit, "role": role})
    with TestClient(app) as member:
        assert (
            member.post(
                "/api/v1/auth/login",
                json={
                    "username": user["username"],
                    "password": "synthetic-matrix-password",
                },
            ).status_code
            == 200
        )
        assert member.get(F + "/status").status_code == 200
        assert member.get("/api/v1/organizations").status_code == 403
        assert member.get("/agents").status_code == 403
        assert member.get(f"/api/v2/companies/{root}/tasks").status_code == 404
        assert member.get(F + "/access/accounts").status_code == 403
        assert (
            member.post(
                F + "/access/grants",
                json={"user_id": user["id"], "unit_id": root, "role": "factory_admin"},
            ).status_code
            == 403
        )
        response = member.post(
            F + "/knowledge",
            json={
                "unit_id": unit,
                "title": "Neutral role content",
                "content": "ROLE_SCOPE_ONLY",
                "source": "synthetic",
            },
        )
        assert response.status_code == (
            201 if "knowledge.write" in ROLES[role] else 403
        )
        budget = member.put(
            F + "/resources/budgets",
            json={"unit_id": unit, "token_limit": 1000, "concurrency_limit": 1},
        )
        assert budget.status_code == (200 if "resources.write" in ROLES[role] else 403)
        if role != "factory_admin":
            assert (
                member.post(
                    F + "/knowledge",
                    json={
                        "unit_id": ds[1]["id"],
                        "title": "Cross unit",
                        "content": "Denied",
                        "source": "synthetic",
                    },
                ).status_code
                == 403
            )
        chart = member.get(F + "/organization/chart").json()
        assert bool(chart) == ("organization.read" in ROLES[role])


def test_concurrent_hierarchy_updates_cannot_create_cycles():
    root, ds = setup()

    def change(i):
        try:
            with engine.begin() as db:
                db.execute(
                    text("update factory_units set parent_id=:other where id=:current"),
                    dict(current=ds[i]["id"], other=ds[1 - i]["id"]),
                )
        except IntegrityError:
            return "denied"
        return "changed"

    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(change, range(2))) == ["denied", "denied"]


def test_skill_grant_cannot_expand_assignment_tools_or_cross_unit_sql():
    root, ds = setup()
    a = employee(ds[0]["id"])
    b = employee(ds[1]["id"])
    r = post(
        F + "/skills/import",
        {
            "unit_id": ds[0]["id"],
            "name": "Scoped neutral skill",
            "instructions": "Reference only",
            "source": "synthetic",
            "associated_tools": ["workspace_write"],
        },
    )
    post(
        F + "/references/" + r["id"] + "/review",
        {"digest": r["digest"], "decision": "Approved"},
    )
    assert (
        client.post(
            F + "/skills/grants", json={"assignment_id": b, "reference_id": r["id"]}
        ).status_code
        == 409
    )
    with engine.connect() as db:
        with pytest.raises(IntegrityError):
            with db.begin():
                db.execute(
                    text(
                        "insert into factory_skill_grants(id,company_id,reference_id,assignment_id,active) values(:id,:co,:ref,:assignment,true)"
                    ),
                    dict(id="invalid-scoped-grant", co=root, ref=r["id"], assignment=b),
                )


def test_cancelled_factory_generation_settles_actual_usage(monkeypatch):
    root, ds = setup()
    a = employee(ds[0]["id"])
    policy()
    t = task(a)
    from core.models.gateway import ModelGateway, ModelResponse

    def cancelled(self, **kw):
        assert client.post(F + "/tasks/" + t + "/cancel").status_code == 200
        return ModelResponse("Cancelled response", kw["model"], "ollama", 12, 4, 1)

    monkeypatch.setattr(ModelGateway, "generate", cancelled)
    assert run_once("factory-cancelled-model")
    with SessionLocal() as db:
        assert db.get(Task, t).status == "Cancelled"
        assert db.query(FactoryReservation).filter_by(kind="model").one().actual == 16


def test_assignment_private_reference_and_skill_are_usable_only_by_that_assignment(
    monkeypatch,
):
    from core.models.gateway import ModelGateway, ModelResponse

    root, departments = setup()
    first, second = employee(departments[0]["id"]), employee(departments[0]["id"])
    policy()
    knowledge = post(
        F + "/knowledge",
        {
            "unit_id": first,
            "assignment_id": first,
            "title": "Private assignment reference",
            "content": "ASSIGNMENT_PRIVATE_KNOWLEDGE",
            "source": "neutral assignment fixture",
        },
    )
    skill = post(
        F + "/skills/import",
        {
            "unit_id": first,
            "name": "Private assignment skill",
            "instructions": "ASSIGNMENT_PRIVATE_SKILL",
            "source": "neutral assignment fixture",
        },
    )
    for reference in (knowledge, skill):
        post(
            F + "/references/" + reference["id"] + "/review",
            {"digest": reference["digest"], "decision": "Approved"},
        )
    post(F + "/skills/grants", {"reference_id": skill["id"], "assignment_id": first})
    assert (
        client.post(
            F + "/skills/grants",
            json={"reference_id": skill["id"], "assignment_id": second},
        ).status_code
        == 409
    )
    prompts = []

    def generate(self, **kwargs):
        prompts.append(kwargs["user_prompt"])
        return ModelResponse(
            "Neutral scoped result", kwargs["model"], "ollama", 12, 4, 1
        )

    monkeypatch.setattr(ModelGateway, "generate", generate)
    first_task = task(first)
    assert run_once("private-reference-first")
    second_task = task(second)
    assert run_once("private-reference-second")
    assert (
        "ASSIGNMENT_PRIVATE_KNOWLEDGE" in prompts[0]
        and "ASSIGNMENT_PRIVATE_SKILL" in prompts[0]
    )
    assert (
        "ASSIGNMENT_PRIVATE_KNOWLEDGE" not in prompts[1]
        and "ASSIGNMENT_PRIVATE_SKILL" not in prompts[1]
    )
    with SessionLocal() as db:
        assert all(
            db.get(Task, tid).status == "Completed" for tid in (first_task, second_task)
        )
        assert db.query(FactorySkillUse).filter_by(assignment_id=first).count() == 2
        assert db.query(FactorySkillUse).filter_by(assignment_id=second).count() == 0
        # A caller writing SQL must not disguise a departmental unit ID as an
        # assignment ID to make the own-assignment ancestry exception cross scope.
        from infrastructure.database.models import utcnow, Department, new_id

        original = db.get(CompanyAssignment, first)
        forged = CompanyAssignment(
            **{
                column.name: getattr(original, column.name)
                for column in CompanyAssignment.__table__.columns
                if column.name not in {"id", "ended_at"}
            },
            id=departments[1]["id"],
            ended_at=utcnow(),
        )
        db.add(forged)
        db.flush()
        owner_id = db.query(User).filter_by(role="owner").one().id
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(
                FactoryPlacement(
                    assignment_id=forged.id,
                    company_id=root,
                    unit_id=departments[0]["id"],
                    actor_id=owner_id,
                    reason="Rejected synthetic alias",
                )
            )
            db.flush()
        # Also reject the opposite insertion order: a non-assignment unit cannot
        # claim the identity of an already placed assignment without metadata.
        orphan_id = new_id()
        orphan = CompanyAssignment(
            **{
                column.name: getattr(original, column.name)
                for column in CompanyAssignment.__table__.columns
                if column.name not in {"id", "ended_at"}
            },
            id=orphan_id,
            ended_at=utcnow(),
        )
        db.add(orphan)
        db.flush()
        db.add(
            FactoryPlacement(
                assignment_id=orphan_id,
                company_id=root,
                unit_id=departments[0]["id"],
                actor_id=owner_id,
                reason="Synthetic incomplete SQL fixture",
            )
        )
        db.flush()
        organization_id = db.get(Department, departments[0]["id"]).organization_id
        db.add(
            Department(
                id=orphan_id,
                organization_id=organization_id,
                name="Rejected alias department",
            )
        )
        db.flush()
        with pytest.raises(IntegrityError), db.begin_nested():
            db.add(
                FactoryUnit(
                    id=orphan_id,
                    company_id=root,
                    parent_id=root,
                    kind="department",
                    code="rejected-alias",
                    name_ar="مرفوض",
                    name_en="Rejected alias",
                    purpose="Synthetic constraint test",
                )
            )
            db.flush()
        assert db.query(FactoryPeriod).one().reserved == 0
        assert db.query(FactoryPeriod).one().active == 0


def test_reference_creator_cannot_review_own_import_without_owner():
    root, ds = setup()
    u = post(
        F + "/access/accounts",
        {
            "username": "independent-review-user",
            "password": "synthetic-review-password",
        },
    )
    for role in ("department_manager", "reviewer"):
        post(
            F + "/access/grants",
            {"user_id": u["id"], "unit_id": ds[0]["id"], "role": role},
        )
    with TestClient(app) as reviewer:
        assert (
            reviewer.post(
                "/api/v1/auth/login",
                json={
                    "username": u["username"],
                    "password": "synthetic-review-password",
                },
            ).status_code
            == 200
        )
        r = reviewer.post(
            F + "/knowledge",
            json={
                "unit_id": ds[0]["id"],
                "title": "Self review denied",
                "content": "SYNTHETIC",
                "source": "synthetic",
            },
        ).json()
        assert (
            reviewer.post(
                F + "/references/" + r["id"] + "/review",
                json={"digest": r["digest"], "decision": "Approved"},
            ).status_code
            == 403
        )


def test_private_factory_responses_disable_browser_cache():
    setup()
    assert client.get(F + "/status").headers["cache-control"] == "no-store"


def test_transfer_does_not_copy_source_unit_instructions_or_grants():
    root, ds = setup()
    agent = post(
        "/agents",
        {
            "name": "Neutral transfer template",
            "role": "Analyst",
            "allowed_tools": ["workspace_write", "system_analyze"],
            "permission_classes": ["Analyze", "WriteWorkspace"],
        },
    )["id"]
    source = post(
        F + "/workforce/assignments",
        {
            "agent_id": agent,
            "unit_id": ds[0]["id"],
            "role": "Neutral source role",
            "reason": "Synthetic placement",
            "instructions": "SOURCE_UNIT_PRIVATE_INSTRUCTIONS",
            "allowed_tools": ["workspace_write"],
            "permission_classes": ["Analyze", "WriteWorkspace"],
        },
    )
    destination = post(
        F + "/workforce/assignments/" + source["id"] + "/move",
        {
            "unit_id": ds[1]["id"],
            "role": "Neutral destination role",
            "reason": "Explicit new unit terms",
        },
    )
    with SessionLocal() as db:
        old = db.get(CompanyAssignment, source["id"])
        new = db.get(CompanyAssignment, destination["id"])
        assert (
            old.instructions == "SOURCE_UNIT_PRIVATE_INSTRUCTIONS"
            and old.ended_at is not None
        )
        assert (
            new.instructions == ""
            and new.allowed_tools == ["system_analyze"]
            and new.permission_classes == ["Analyze"]
        )
        assert db.query(FactorySkillGrant).filter_by(assignment_id=new.id).count() == 0


def test_reference_revocation_during_generation_blocks_public_result(monkeypatch):
    root, ds = setup()
    a = employee(ds[0]["id"])
    policy()
    reference = post(
        F + "/knowledge",
        {
            "unit_id": ds[0]["id"],
            "title": "Revocation checkpoint",
            "content": "NEUTRAL_REVOKED_REFERENCE",
            "source": "synthetic",
        },
    )
    post(
        F + "/references/" + reference["id"] + "/review",
        {"digest": reference["digest"], "decision": "Approved"},
    )
    t = task(a)
    from core.models.gateway import ModelGateway, ModelResponse

    def response(self, **kw):
        post(
            F + "/references/" + reference["id"] + "/review",
            {"digest": reference["digest"], "decision": "Revoked"},
        )
        return ModelResponse("Must not publish", kw["model"], "ollama", 12, 4, 1)

    monkeypatch.setattr(ModelGateway, "generate", response)
    assert run_once("reference-live-revocation")
    with SessionLocal() as db:
        row = db.get(Task, t)
        assert (
            row.status == "Failed"
            and row.failure_category == "permission_denied"
            and row.output_payload is None
        )
        assert db.query(FactoryReservation).filter_by(kind="model").one().actual == 16
