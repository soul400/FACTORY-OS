"""Actual isolated PostgreSQL and API; deterministic model adapter unless explicitly configured."""
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import pytest
from fastapi.testclient import TestClient
from apps.api.main import app
from apps.worker.runner import run_once
from core.agents.runtime import execute_task
from core.models.gateway import ModelResponse
from core.orchestration.queue import claim_next_queued_task
from core.orchestration.lifecycle import LostLease, now, recover_expired_leases, owned_task
from infrastructure.database.models import Task, ResourceBudget, UserSession, ApprovalRequest, ToolEffect, AgentExecution
from infrastructure.database.session import SessionLocal

client = TestClient(app)


def agent(**kwargs):
    response = client.post("/api/v1/agents", json={
        "name": "hardening-agent", "role": "Tester", "lifecycle_status": "Active", **kwargs,
    })
    assert response.status_code == 201, response.text
    return response.json()["id"]


def task(aid, **kwargs):
    response = client.post("/tasks", json={"title": "Verify task", "objective": "Return a brief summary",
                                          "agent_id": aid, **kwargs})
    assert response.status_code == 201, response.text
    return response.json()["id"]


def get(tid):
    return client.get(f"/tasks/{tid}").json()


def test_authenticated_access_and_origin():
    with TestClient(app) as guest:
        assert guest.get("/agents").status_code == 401
        assert guest.post("/api/v1/auth/bootstrap", json={
            "username": "bad", "password": "test-password-only", "bootstrap_secret": "wrong"}).status_code == 403
    assert client.get("/api/v1/auth/me").status_code == 200
    assert client.post("/agents", headers={"Origin": "https://untrusted.example"}, json={}).status_code == 403
    with SessionLocal() as db:
        row = db.query(UserSession).first()
        assert len(row.token_hash) == 64 and row.token_hash != client.cookies.get("factory_session")
    assert client.post("/api/v1/auth/logout").status_code == 200
    assert client.get("/agents").status_code == 401


def test_draft_agent_and_model_only_emergency_stop():
    draft = agent(lifecycle_status="Draft")
    assert client.post("/tasks", json={"title": "Blocked", "objective": "Should fail", "agent_id": draft}).status_code == 409
    aid = agent(name="active-agent")
    tid = task(aid)
    client.post("/api/v1/governance/emergency-stop", json={"agent_id": aid, "stop": True})
    assert run_once("test-worker")
    assert get(tid)["status"] == "Failed"
    assert "Emergency stop" in get(tid)["error_message"]


def test_tool_permission_forgery_and_allowlist():
    aid = agent(allowed_tools=["workspace_write"], permission_classes=["Analyze", "WriteWorkspace"])
    tid = task(aid, requested_tool="workspace_write", requested_permission="Analyze",
               input_payload={"path": "bad.txt", "content": "forbidden"})
    assert run_once("test-worker")
    assert get(tid)["status"] == "Failed"
    with SessionLocal() as db:
        assert db.query(ToolEffect).count() == 0
        assert db.query(ApprovalRequest).count() == 0
    tid2 = task(aid, requested_tool="system_analyze", requested_permission="Analyze")
    assert run_once("test-worker")
    assert get(tid2)["status"] == "Failed"


def test_approval_is_bound_and_single_decision():
    aid = agent(allowed_tools=["workspace_write"], permission_classes=["Analyze", "WriteWorkspace"])
    assert client.post("/api/v1/governance/policies", json={"name":"require-write", "agent_id": aid,
        "allowed_classes":["WriteWorkspace","Analyze"], "requires_approval_classes":["WriteWorkspace"]}).status_code == 201
    tid = task(aid, requested_tool="workspace_write", input_payload={"path":"ok.txt","content":"ok"})
    assert run_once("test-worker")
    assert get(tid)["status"] == "WaitingApproval"
    with SessionLocal() as db:
        approved_request = db.query(ApprovalRequest).filter_by(task_id=tid).one()
        aid_req, digest = approved_request.id, approved_request.action_digest
    url = f"/approvals/{aid_req}/decide"
    assert client.post(url, json={"decision":"Approved","action_digest":digest,"decided_by":"forged"}).status_code == 200
    assert client.post(url, json={"decision":"Rejected","action_digest":digest}).status_code == 409
    assert run_once("test-worker")
    assert get(tid)["status"] == "Completed"
    with SessionLocal() as db:
        approval = db.get(ApprovalRequest, aid_req)
        assert approval.consumed_at and approval.decided_by != "forged"
        assert db.query(ToolEffect).filter_by(task_id=tid).one().status == "Completed"


def test_budget_fails_before_model(monkeypatch):
    aid = agent()
    with SessionLocal() as db:
        db.add(ResourceBudget(agent_id=aid, max_prompt_tokens=2))
        db.commit()
    tid = task(aid, objective="This prompt exceeds the test budget.")
    from core.models.gateway import ModelGateway
    monkeypatch.setattr(ModelGateway, "generate", lambda *a, **k: pytest.fail("Model must not be called"))
    assert run_once("test-worker")
    assert get(tid)["status"] == "Failed"
    with SessionLocal() as db:
        assert db.get(Task, tid).failure_category == "budget_exceeded"


def test_budget_accounts_actual_output(monkeypatch):
    aid = agent()
    with SessionLocal() as db:
        db.add(ResourceBudget(agent_id=aid, max_completion_tokens=3))
        db.commit()
    tid = task(aid)
    from core.models.gateway import ModelGateway
    def generation(*args, **kwargs):
        assert kwargs["max_output_tokens"] == 3
        return ModelResponse("output", "test", "ollama", 8, 4, 1)
    monkeypatch.setattr(ModelGateway, "generate", generation)
    assert run_once("test-worker")
    with SessionLocal() as db:
        row = db.get(Task, tid)
        assert row.status == "Failed" and row.failure_category == "budget_exceeded"
        assert row.cumulative_completion_tokens == 4 and row.reserved_tokens == 0
        assert row.output_payload["text"] == "output"


def test_two_workers_and_expired_owner_fenced():
    aid = agent()
    tid = task(aid)
    def claim(w):
        with SessionLocal() as db:
            result = claim_next_queued_task(db, worker_id=w)
            return (result.id, result.lease_token, result.lease_generation) if result else None
    with ThreadPoolExecutor(max_workers=2) as pool:
        winners = [x for x in pool.map(claim, ["a", "b"]) if x]
    assert len(winners) == 1
    _, old, gen = winners[0]
    with SessionLocal() as db:
        row = db.get(Task, tid)
        row.lease_expires_at = now() - timedelta(seconds=1)
        db.commit()
        recover_expired_leases(db)
        db.refresh(row)
        assert row.status == "Queued" and row.retry_count == 1
        assert claim_next_queued_task(db, worker_id="c") is None
        row.next_retry_at = now() - timedelta(seconds=1)
        db.commit()
        new = claim_next_queued_task(db, worker_id="c")
        assert new.lease_generation > gen
        with pytest.raises(LostLease):
            owned_task(db, tid, old, gen)


def test_uncertain_effect_never_automatically_retried():
    aid = agent()
    tid = task(aid)
    with SessionLocal() as db:
        row = claim_next_queued_task(db, worker_id="a")
        db.add(ToolEffect(task_id=tid, action_digest="a"*64, status="Pending"))
        row.lease_expires_at = now() - timedelta(seconds=1)
        db.commit()
        recover_expired_leases(db)
        db.refresh(row)
        assert row.status == "Failed" and row.failure_category == "needs_reconciliation"
    assert client.post(f"/api/v1/orchestration/tasks/{tid}/retry").status_code == 422


def test_cancel_during_model_cannot_complete(monkeypatch):
    aid = agent()
    tid = task(aid)
    from core.models.gateway import ModelGateway
    def cancelled_during_generation(*args, **kwargs):
        response = client.post(f"/api/v1/orchestration/tasks/{tid}/cancel")
        assert response.status_code == 200
        assert response.json()["status"] == "CancellationRequested"
        return ModelResponse("late", "test", "ollama", 9, 2, 10)
    monkeypatch.setattr(ModelGateway, "generate", cancelled_during_generation)
    assert run_once("test-worker")
    assert get(tid)["status"] == "Cancelled"


def test_approval_payload_changed_requires_new_decision():
    aid = agent(allowed_tools=["workspace_write"], permission_classes=["Analyze", "WriteWorkspace"])
    client.post("/api/v1/governance/policies", json={"name":"require-write", "agent_id":aid,
        "allowed_classes":["WriteWorkspace","Analyze"], "requires_approval_classes":["WriteWorkspace"]})
    tid = task(aid, requested_tool="workspace_write", input_payload={"path":"before.txt","content":"before"})
    assert run_once("test-worker")
    with SessionLocal() as db:
        req = db.query(ApprovalRequest).filter_by(task_id=tid).one()
        req_id, digest = req.id, req.action_digest
        row = db.get(Task, tid)
        row.input_payload = {"path":"after.txt","content":"after"}
        db.commit()
    assert client.post(f"/approvals/{req_id}/decide", json={"decision":"Approved","action_digest":digest}).status_code == 409
    with SessionLocal() as db:
        assert db.query(ToolEffect).count() == 0


def test_parent_waits_for_running_child_to_acknowledge_cancellation():
    aid = agent()
    with SessionLocal() as db:
        parent = Task(title="Parent", objective="Work", agent_id=aid, status="WaitingChildren")
        db.add(parent)
        db.flush()
        child = Task(title="Child", objective="Work", agent_id=aid, parent_task_id=parent.id)
        db.add(child)
        db.commit()
        pid, cid = parent.id, child.id
        claimed = claim_next_queued_task(db, worker_id="child-worker")
        assert claimed.id == cid
    response = client.post(f"/api/v1/orchestration/tasks/{pid}/cancel")
    assert response.json()["status"] == "CancellationRequested"
    assert get(cid)["status"] == "CancellationRequested"
    with SessionLocal() as db:
        execute_task(db, db.get(Task, cid))
    assert get(pid)["status"] == "Cancelled"
    assert get(cid)["status"] == "Cancelled"


def test_account_lockout_after_five_bad_attempts():
    with TestClient(app) as guest:
        for _ in range(5):
            assert guest.post("/api/v1/auth/login", json={"username":"test-operator","password":"wrong"}).status_code == 401
        assert guest.post("/api/v1/auth/login", json={"username":"test-operator","password":"test-password-only"}).status_code == 401


def test_worker_readiness_reports_disconnection():
    assert client.get("/health").status_code == 503
    run_once("ready-worker")
    response = client.get("/health")
    assert response.status_code == 200 and response.json()["worker"]["connected"]
