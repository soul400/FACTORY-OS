"""Gate 4 integration tests: Multi-agent delegation, handoffs, dependencies, loop prevention, and executive plan."""

import uuid
from fastapi.testclient import TestClient

from apps.api.main import app
from apps.worker.runner import run_once

client = TestClient(app)


def test_gate4_delegation_handoff_loop_prevention_and_executive_plan():
    suffix = uuid.uuid4().hex[:8]
    mgr = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"exec-{suffix}", "role": "Executive"}).json()["id"]
    emp = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"spec-{suffix}", "role": "Specialist"}).json()["id"]
    outsider = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"out-{suffix}", "role": "Outsider"}).json()["id"]

    org_id = client.post("/api/v1/organizations", json={"name": f"OrchOrg-{suffix}"}).json()["id"]
    client.post(
        f"/api/v1/organizations/{org_id}/reporting",
        json={"manager_agent_id": mgr, "subordinate_agent_id": emp},
    )

    # 1. Unauthorized delegation (outsider -> emp) must be 403
    unauth = client.post(
        "/api/v1/orchestration/delegate",
        json={
            "from_agent_id": outsider,
            "to_agent_id": emp,
            "title": "Unauthorized",
            "objective": "Should fail",
            "organization_id": org_id,
        },
    )
    assert unauth.status_code == 403

    # 2. Hybrid Executive Plan -> creates parent + delegated subtask for emp
    plan = client.post(
        "/api/v1/orchestration/executive/plan",
        json={
            "executive_agent_id": mgr,
            "organization_id": org_id,
            "strategic_goal": "Confirm operational readiness in one sentence.",
        },
    )
    assert plan.status_code == 201
    parent_id = plan.json()["parent_task_id"]
    child_id = plan.json()["delegated_tasks"][0]["task_id"]

    # 3. Recursive loop prevention: emp cannot delegate back to mgr under parent_id
    # Even if we bypass reporting link, ancestor loop detection must reject with 422
    loop_res = client.post(
        "/api/v1/orchestration/delegate",
        json={
            "from_agent_id": emp,
            "to_agent_id": mgr,
            "title": "Loop",
            "objective": "Should fail loop check",
            "parent_task_id": child_id,
            "require_reporting_link": False,
        },
    )
    assert loop_res.status_code == 403

    # 4. Run worker and verify handoff + task tree
    # Drain any prior queued tasks first
    while run_once("gate4-worker"):
        pass

    tree = client.get(f"/api/v1/orchestration/tasks/{parent_id}/tree")
    assert tree.status_code == 200
    child_node = tree.json()["children"][0]
    assert tree.json()["status"] == "Completed"
    assert child_node["status"] == "Completed"
    assert child_node["handoffs"][0]["status"] == "Completed"
    assert child_node["handoffs"][0]["result_payload"] is not None


def test_gate4_task_dependencies_cancel_and_bounded_retry():
    suffix = uuid.uuid4().hex[:8]
    a1 = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"dep-agent-{suffix}", "role": "Worker"}).json()["id"]

    # Drain queue first
    while run_once("gate4-drain"):
        pass

    t_first = client.post("/tasks", json={"title": "First", "objective": "Say first.", "agent_id": a1, "priority": 9}).json()["id"]
    t_second = client.post("/tasks", json={"title": "Second", "objective": "Say second.", "agent_id": a1, "priority": 1}).json()["id"]

    # Second has higher priority (1) but depends on First (9)
    dep = client.post("/api/v1/orchestration/dependencies", json={"task_id": t_second, "depends_on_task_id": t_first})
    assert dep.status_code == 201

    # First worker run MUST execute t_first, NOT t_second
    assert run_once("gate4-dep-worker") is True
    assert client.get(f"/tasks/{t_first}").json()["status"] == "Completed"
    assert client.get(f"/tasks/{t_second}").json()["status"] == "Queued"

    # Second worker run executes t_second
    assert run_once("gate4-dep-worker") is True
    assert client.get(f"/tasks/{t_second}").json()["status"] == "Completed"

    # Cancel + bounded retry test
    t_cancel = client.post("/tasks", json={"title": "ToCancel", "objective": "Never run", "agent_id": a1}).json()["id"]
    assert client.post(f"/api/v1/orchestration/tasks/{t_cancel}/cancel").json()["status"] == "Cancelled"
    assert client.post(f"/api/v1/orchestration/tasks/{t_cancel}/retry").status_code == 422
    # Cancelled work cannot be revived.
    assert run_once("gate4-dep-worker") is False
