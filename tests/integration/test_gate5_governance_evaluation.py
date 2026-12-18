"""Gate 5 integration tests: Governance (DestructiveOperations, Emergency Stop) & Evaluation Engine."""

import uuid
from fastapi.testclient import TestClient

from apps.api.main import app
from apps.worker.runner import run_once

client = TestClient(app)


def test_gate5_destructive_approval_and_emergency_stop():
    suffix = uuid.uuid4().hex[:8]
    agent_id = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"gov-agent-{suffix}", "role": "Operator"}).json()["id"]

    # Drain queue
    while run_once("gate5-drain"):
        pass

    # 1. Unregistered destructive operation is denied
    t_dest = client.post(
        "/tasks",
        json={
            "title": "Destructive Gate Test",
            "objective": "Delete archive.",
            "agent_id": agent_id,
            "requested_tool": "delete_archive",
            "requested_permission": "DestructiveOperations",
        },
    ).json()["id"]
    assert run_once("gate5-worker") is True
    assert client.get(f"/tasks/{t_dest}").json()["status"] == "Failed"

    # 2. Emergency stop blocks tool execution
    stop_res = client.post("/api/v1/governance/emergency-stop", json={"agent_id": agent_id, "stop": True, "reason": "Test stop"})
    assert stop_res.status_code == 200
    assert stop_res.json()["emergency_stop"] is True

    t_blocked = client.post(
        "/tasks",
        json={
            "title": "Blocked By Emergency Stop",
            "objective": "Analyze.",
            "agent_id": agent_id,
            "requested_tool": "system_analyze",
            "requested_permission": "Analyze",
        },
    ).json()["id"]
    assert run_once("gate5-worker") is True
    blocked_data = client.get(f"/tasks/{t_blocked}").json()
    assert blocked_data["status"] == "Failed"
    assert "Emergency stop" in blocked_data["error_message"]


def test_gate5_evaluation_engine_separates_automated_and_human():
    suffix = uuid.uuid4().hex[:8]
    agent_id = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"eval-agent-{suffix}", "role": "Analyst"}).json()["id"]

    while run_once("gate5-eval-drain"):
        pass

    client.post("/tasks", json={"title": "Eval Task", "objective": "Reply OK.", "agent_id": agent_id})
    assert run_once("gate5-eval-worker") is True

    ev = client.post("/api/v1/evaluations", json={"name": f"Eval-{suffix}", "target_type": "agent", "target_id": agent_id})
    assert ev.status_code == 201
    ev_id = ev.json()["id"]

    auto_res = client.post(f"/api/v1/evaluations/{ev_id}/run")
    assert auto_res.status_code == 200
    assert auto_res.json()["evaluator_type"] == "automated_test"
    assert auto_res.json()["summary_score"] == 100.0

    human_res = client.post(
        f"/api/v1/evaluations/{ev_id}/record",
        json={"evaluator_type": "human_review", "metric_name": "clarity", "score": 95.0, "notes": "Verified"},
    )
    assert human_res.status_code == 201
    assert human_res.json()["evaluator_type"] == "human_review"

    all_results = client.get("/api/v1/evaluations/results").json()
    types = {r["evaluator_type"] for r in all_results}
    assert "automated_test" in types
    assert "human_review" in types
