"""Two-company isolation, using real PostgreSQL and the normal worker/API."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError
from apps.api.main import app
from apps.worker.runner import run_once
from core.config import get_settings
from core.models.gateway import ModelGateway, ModelResponse
from infrastructure.database.models import (
    Task,
    TaskDependency,
    CompanyMemory,
    CompanyAssignment,
    AuditEvent,
)
from infrastructure.database.session import SessionLocal

client = TestClient(app)
BASE = "/api/v2/companies"
PASSWORD = "disposable-test-only-password"


def post(path, body):
    r = client.post(path, json=body)
    assert r.status_code in (200, 201), r.text
    return r.json()


def companies():
    return [
        post(BASE, {"name": n, "industry": "sports"})["id"]
        for n in ["Sports A", "Sports B"]
    ]


def agent(name="Shared analyst"):
    return post(
        "/agents",
        {
            "name": name,
            "role": "Analyst",
            "system_instructions": "Reusable template",
            "allowed_tools": ["system_analyze", "workspace_read", "workspace_write"],
            "permission_classes": ["Analyze", "Read", "WriteWorkspace"],
        },
    )["id"]


def hire(c, aid, role="Reporter", **kwargs):
    return post(f"{BASE}/{c}/assignments", {"agent_id": aid, "role": role, **kwargs})[
        "id"
    ]


def enqueue(c, a, **kwargs):
    return post(
        f"{BASE}/{c}/tasks",
        {
            "assignment_id": a,
            "title": "Company task",
            "objective": "Summarize safely",
            **kwargs,
        },
    )["id"]


def detail(c, t):
    r = client.get(f"{BASE}/{c}/tasks/{t}")
    assert r.status_code == 200, r.text
    return r.json()


def test_operator_requires_company_membership_and_cannot_use_legacy():
    a, b = companies()
    aid = agent()
    aa = hire(a, aid)
    bb = hire(b, aid)
    t = enqueue(b, bb)
    u = post(
        f"{BASE}/{a}/operators", {"username": "company-user", "password": PASSWORD}
    )["id"]
    with TestClient(app) as op:
        assert (
            op.post(
                "/api/v1/auth/login",
                json={"username": "company-user", "password": PASSWORD},
            ).status_code
            == 200
        )
        assert [x["id"] for x in op.get(BASE).json()] == [a]
        for path in [
            "/agents",
            "/tasks",
            "/approvals",
            "/api/v1/memories/query",
            "/api/v1/companies",
            "/api/v1/orchestration/handoffs",
        ]:
            assert op.get(path).status_code == 403
        for path in [
            "assignments",
            "tasks",
            "analytics",
            "memories",
            "approvals",
            "audit",
        ]:
            assert op.get(f"{BASE}/{b}/{path}").status_code == 404
        assert op.get(f"{BASE}/{a}/tasks/{t}").status_code == 404
        assert (
            op.post(
                f"{BASE}/{a}/tasks",
                json={"assignment_id": bb, "title": "Bad", "objective": "Bad"},
            ).status_code
            == 404
        )
        assert op.post(f"{BASE}/{a}/tasks/{t}/cancel").status_code == 404
        assert (
            op.post(
                f"{BASE}/{a}/memories", json={"title": "Bad", "content": "No"}
            ).status_code
            == 404
        )
        assert (
            op.put(
                f"{BASE}/{b}/memberships", json={"user_id": u, "role": "manager"}
            ).status_code
            == 403
        )
        assert op.post(BASE, json={"name": "Unauthorized"}).status_code == 403
        assert (
            op.post(
                f"{BASE}/{a}/tasks",
                json={"assignment_id": aa, "title": "OK", "objective": "OK"},
            ).status_code
            == 201
        )
        assert (
            client.put(
                f"{BASE}/{a}/memberships", json={"user_id": u, "is_active": False}
            ).status_code
            == 200
        )
        assert op.get(f"{BASE}/{a}/tasks").status_code == 404
        assert op.get(BASE).json() == []
    assert client.get(f"/tasks/{t}").status_code == 404
    assert client.post(f"/api/v1/orchestration/tasks/{t}/cancel").status_code == 404


def test_shared_agent_version_memory_workspace_and_usage(monkeypatch):
    a, b = companies()
    aid = agent()
    grants = {
        "allowed_tools": ["workspace_write", "workspace_read"],
        "permission_classes": ["Analyze", "Read", "WriteWorkspace"],
    }
    aa = hire(a, aid, role="Editor A", instructions="A-role-only", **grants)
    bb = hire(b, aid, role="Editor B", instructions="B-role-only", **grants)
    assert (
        client.post(
            f"{BASE}/{a}/assignments", json={"agent_id": aid, "role": "Duplicate"}
        ).status_code
        == 409
    )
    post(
        f"{BASE}/{a}/memories",
        {"title": "A knowledge", "content": "A-private-knowledge"},
    )
    post(
        f"{BASE}/{b}/memories",
        {"title": "B knowledge", "content": "B-private-knowledge"},
    )
    post(
        f"{BASE}/{a}/memories",
        {"title": "A assignment", "content": "A-assignment-only", "assignment_id": aa},
    )
    assert (
        client.post(
            f"{BASE}/{a}/memories",
            json={"title": "Cross", "content": "Cross", "assignment_id": bb},
        ).status_code
        == 404
    )
    post(
        "/api/v1/memories",
        {
            "scope": "Agent",
            "owner_id": aid,
            "title": "Legacy",
            "content": "legacy-private",
        },
    )
    # The reusable version changes, but existing assignments retain their version.
    assert (
        client.patch(
            f"/api/v1/agents/{aid}", json={"system_instructions": "New template"}
        ).status_code
        == 200
    )
    seen = []

    def model(self, **kwargs):
        seen.append(kwargs)
        return ModelResponse("ok", kwargs["model"], "ollama", 10, 2, 1)

    monkeypatch.setattr(ModelGateway, "generate", model)
    ta = enqueue(
        a,
        aa,
        requested_tool="workspace_write",
        input_payload={"path": "same.txt", "content": "A-only"},
    )
    assert run_once("company-worker")
    assert detail(a, ta)["status"] == "Completed"
    tb = enqueue(
        b,
        bb,
        requested_tool="workspace_write",
        input_payload={"path": "same.txt", "content": "B-only"},
    )
    assert run_once("company-worker")
    assert detail(b, tb)["status"] == "Completed"
    assert (
        "A-private-knowledge" in seen[0]["user_prompt"]
        and "A-assignment-only" in seen[0]["user_prompt"]
    )
    assert (
        "B-private-knowledge" not in seen[0]["user_prompt"]
        and "legacy-private" not in seen[0]["user_prompt"]
    )
    assert (
        "B-private-knowledge" in seen[1]["user_prompt"]
        and "A-private-knowledge" not in seen[1]["user_prompt"]
    )
    assert (
        "A-role-only" in seen[0]["system_prompt"]
        and "B-role-only" in seen[1]["system_prompt"]
    )
    assert "New template" not in seen[0]["system_prompt"]
    root = get_settings().workspace_root
    assert (root / "companies" / a / aa / "same.txt").read_text() == "A-only"
    assert (root / "companies" / b / bb / "same.txt").read_text() == "B-only"
    for c in (a, b):
        stats = client.get(f"{BASE}/{c}/analytics").json()
        assert (
            stats["tasks_total"] == 1
            and stats["prompt_tokens"] == 10
            and stats["completion_tokens"] == 2
        )
        events = client.get(f"{BASE}/{c}/audit").json()
        assert events
    assert client.get("/tasks").json() == []
    assert client.post(f"{BASE}/{a}/assignments/{aa}/end").status_code == 200
    assert (
        client.post(
            f"{BASE}/{a}/tasks",
            json={"assignment_id": aa, "title": "No", "objective": "No"},
        ).status_code
        == 404
    )
    aa2 = hire(a, aid, role="Rehired")
    assert aa2 != aa
    rows = client.get(f"{BASE}/{a}/assignments").json()
    assert len(rows) == 2 and rows[0]["ended_at"]
    assert client.get(f"{BASE}/{a}/analytics").json()["tasks_total"] == 1
    assert detail(a, ta)["assignment_id"] == aa


def test_db_rejects_cross_scope_relationships_and_mutation():
    a, b = companies()
    aid = agent()
    aa = hire(a, aid)
    bb = hire(b, aid)
    ta = enqueue(a, aa)
    tb = enqueue(b, bb)
    assert (
        client.post(
            f"{BASE}/{a}/tasks/{ta}/dependencies", json={"depends_on_task_id": tb}
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/orchestration/dependencies",
            json={"task_id": ta, "depends_on_task_id": tb},
        ).status_code
        == 404
    )
    with SessionLocal() as db:
        db.add(TaskDependency(task_id=ta, depends_on_task_id=tb))
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.get(Task, ta).parent_task_id = tb
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.get(Task, ta).company_id = b
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
        db.add(
            Task(
                title="bad",
                objective="bad",
                agent_id=aid,
                company_id=a,
                assignment_id=bb,
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
        db.rollback()
    assert detail(a, ta)["company_id"] == a


def test_scoped_plan_reporting_and_parent_reconciliation():
    a, b = companies()
    mgr = agent("Manager")
    worker = agent("Worker")
    ma = hire(a, mgr)
    sa = hire(a, worker, manager_assignment_id=ma)
    sb = hire(b, worker)
    payload = {
        "manager_assignment_id": ma,
        "title": "Prepare report",
        "objective": "Summarize safely",
        "subordinate_assignment_ids": [sb],
    }
    assert client.post(f"{BASE}/{a}/plans", json=payload).status_code == 404
    payload["subordinate_assignment_ids"] = [sa]
    p = post(f"{BASE}/{a}/plans", payload)
    assert detail(a, p["parent_task_id"])["status"] == "WaitingChildren"
    assert client.post(f"{BASE}/{a}/assignments/{sa}/end").status_code == 409
    assert run_once("plan-worker")
    assert detail(a, p["parent_task_id"])["status"] == "Completed"
    assert client.get(f"{BASE}/{b}/analytics").json()["tasks_total"] == 0


def test_approval_cannot_be_decided_from_another_company():
    a, b = companies()
    aid = agent()
    aa = hire(
        a,
        aid,
        allowed_tools=["workspace_write"],
        permission_classes=["WriteWorkspace", "Analyze"],
    )
    hire(b, aid)
    post(
        "/api/v1/governance/policies",
        {
            "name": "review",
            "agent_id": aid,
            "allowed_classes": ["WriteWorkspace", "Analyze"],
            "requires_approval_classes": ["WriteWorkspace"],
        },
    )
    t = enqueue(
        a,
        aa,
        requested_tool="workspace_write",
        input_payload={"path": "approved.txt", "content": "yes"},
    )
    assert run_once("approval-worker")
    (row,) = client.get(f"{BASE}/{a}/approvals").json()
    body = {"decision": "Approved", "action_digest": row["action_digest"]}
    assert (
        client.post(f'{BASE}/{b}/approvals/{row["id"]}/decide', json=body).status_code
        == 404
    )
    assert client.post(f'/approvals/{row["id"]}/decide', json=body).status_code == 404
    assert (
        client.post(f'{BASE}/{a}/approvals/{row["id"]}/decide', json=body).status_code
        == 200
    )
    assert run_once("approval-worker")
    assert detail(a, t)["status"] == "Completed"
    assert (
        client.post(f'{BASE}/{a}/approvals/{row["id"]}/decide', json=body).status_code
        == 409
    )


def test_assignment_budget_live_revocation_and_path_escape(monkeypatch):
    a, b = companies()
    aid = agent()
    aa = hire(a, aid, max_tokens_per_task=1)
    t = enqueue(a, aa)
    assert run_once("budget")
    assert detail(a, t)["failure_category"] == "budget_exceeded"
    bb = hire(
        b,
        aid,
        allowed_tools=["workspace_write"],
        permission_classes=["Analyze", "WriteWorkspace"],
    )
    target = enqueue(
        b,
        bb,
        requested_tool="workspace_write",
        input_payload={"path": "../../../../escape.txt", "content": "must not exist"},
    )
    assert run_once("escape")
    assert detail(b, target)["status"] != "Completed"
    assert not (get_settings().workspace_root / "escape.txt").exists()
    t2 = enqueue(
        b,
        bb,
        requested_tool="workspace_write",
        input_payload={"path": "revoked.txt", "content": "no"},
    )
    assert (
        client.patch(f"/api/v1/agents/{aid}", json={"allowed_tools": []}).status_code
        == 200
    )
    assert run_once("revoked")
    assert detail(b, t2)["failure_category"] == "permission_denied"
    assert not (
        get_settings().workspace_root / "companies" / b / bb / "revoked.txt"
    ).exists()


def test_two_workers_share_agent_but_not_context():
    a, b = companies()
    aid = agent()
    grants = {
        "allowed_tools": ["workspace_write"],
        "permission_classes": ["Analyze", "WriteWorkspace"],
    }
    aa = hire(a, aid, **grants)
    bb = hire(b, aid, **grants)
    ta = enqueue(
        a,
        aa,
        requested_tool="workspace_write",
        input_payload={"path": "same.txt", "content": "first"},
    )
    tb = enqueue(
        b,
        bb,
        requested_tool="workspace_write",
        input_payload={"path": "same.txt", "content": "second"},
    )
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert all(pool.map(run_once, ["worker-a", "worker-b"]))
    assert (
        detail(a, ta)["status"] == "Completed"
        and detail(b, tb)["status"] == "Completed"
    )
    root = get_settings().workspace_root
    assert (root / "companies" / a / aa / "same.txt").read_text() == "first"
    assert (root / "companies" / b / bb / "same.txt").read_text() == "second"
    assert client.get(f"{BASE}/{a}/analytics").json()["tasks_total"] == 1
    assert client.get(f"{BASE}/{b}/analytics").json()["tasks_total"] == 1


def test_provisioning_validation_never_echoes_secret():
    a, _ = companies()
    short = "secret-xyz"
    response = client.post(
        f"{BASE}/{a}/operators", json={"username": "invalid", "password": short}
    )
    assert response.status_code == 422 and short not in response.text


def test_atomic_transfer_keeps_history_and_does_not_copy_memory():
    a, b = companies()
    aid = agent()
    aa = hire(a, aid)
    post(
        f"{BASE}/{a}/memories",
        {"assignment_id": aa, "title": "Private source", "content": "never copy"},
    )
    t = enqueue(a, aa)
    assert run_once("transfer-worker")
    bb = hire(b, aid)
    url = f"{BASE}/{a}/assignments/{aa}/transfer"
    payload = {"destination_company_id": b, "role": "New company role"}
    assert client.post(url, json=payload).status_code == 409
    assert not client.get(f"{BASE}/{a}/assignments").json()[0]["ended_at"]
    assert client.post(f"{BASE}/{b}/assignments/{bb}/end").status_code == 200
    transfer = post(url, payload)
    assert (
        transfer["assignment"]["company_id"] == b
        and transfer["assignment"]["agent_id"] == aid
    )
    assert transfer["assignment"]["id"] not in (aa, bb)
    assert client.get(f"{BASE}/{a}/assignments").json()[0]["ended_at"]
    assert detail(a, t)["assignment_id"] == aa
    assert client.get(f"{BASE}/{b}/memories").json() == []
    assert client.get(f"{BASE}/{b}/analytics").json()["tasks_total"] == 0
