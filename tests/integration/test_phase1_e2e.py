"""Integration tests proving Phase 1 acceptance criteria against real PostgreSQL and Ollama."""

import uuid
from fastapi.testclient import TestClient

from apps.api.main import app
from apps.worker.runner import run_once
from infrastructure.database.models import Agent, AgentExecution, ApprovalRequest, AuditEvent, Task
from infrastructure.database.session import SessionLocal

client = TestClient(app)


def test_phase1_end_to_end_core_proof():
    # 1. Health & PostgreSQL + Ollama discovery
    health_resp = client.get("/health")
    assert health_resp.status_code == 200
    health_data = health_resp.json()
    assert health_data["database"]["connected"] is True
    assert health_data["ollama"]["is_healthy"] is True
    assert len(health_data["ollama"]["models"]) >= 1

    models_resp = client.get("/models")
    assert models_resp.status_code == 200
    discovered = [m["name"] for m in models_resp.json()["models"]]
    assert len(discovered) >= 1
    chosen_model = "qwen2.5:3b" if "qwen2.5:3b" in discovered else discovered[0]

    # 2. Create an Agent and verify persistence in PostgreSQL
    agent_name = f"phase1-proof-agent-{uuid.uuid4().hex[:8]}"
    agent_resp = client.post(
        "/agents",
        json={
            "name": agent_name,
            "role": "System Analyst",
            "mission": "Verify Phase 1 local execution.",
            "system_instructions": "Reply concisely in one sentence.",
            "model_name": chosen_model,
            "provider_name": "ollama",
            "allowed_tools": ["system_analyze", "workspace_read"],
            "permission_classes": ["Read", "Analyze"],
        },
    )
    assert agent_resp.status_code == 201
    agent_id = agent_resp.json()["id"]

    # 3. Enqueue a task and execute it via real Worker
    task_resp = client.post(
        "/tasks",
        json={
            "title": "Phase 1 Smoke Analysis",
            "objective": "Confirm in one short sentence that FACTORY OS local execution is operational.",
            "agent_id": agent_id,
            "requested_tool": "system_analyze",
            "requested_permission": "Analyze",
        },
    )
    assert task_resp.status_code == 201
    task_id = task_resp.json()["id"]

    processed = run_once(worker_id="pytest-worker")
    assert processed is True

    # 4. Verify task + execution + audit persisted across fresh DB session (restart simulation)
    with SessionLocal() as fresh_db:
        persisted_task = fresh_db.query(Task).filter(Task.id == task_id).first()
        assert persisted_task is not None
        assert persisted_task.status == "Completed"
        assert persisted_task.output_payload is not None
        assert len(persisted_task.output_payload.get("text", "")) > 0

        execution = fresh_db.query(AgentExecution).filter(AgentExecution.task_id == task_id).first()
        assert execution is not None
        assert execution.status == "Completed"

        audit = fresh_db.query(AuditEvent).filter(AuditEvent.resource_id == task_id).all()
        assert len(audit) >= 1

    # 5. ExternalWrite must be blocked / held as WaitingApproval
    ext_resp = client.post(
        "/tasks",
        json={
            "title": "External Write Gate Test",
            "objective": "Attempt external write.",
            "agent_id": agent_id,
            "requested_tool": "external_webhook",
            "requested_permission": "ExternalWrite",
        },
    )
    assert ext_resp.status_code == 201
    ext_task_id = ext_resp.json()["id"]

    assert run_once(worker_id="pytest-worker") is True

    with SessionLocal() as fresh_db:
        ext_task = fresh_db.query(Task).filter(Task.id == ext_task_id).first()
        assert ext_task is not None
        assert ext_task.status == "WaitingApproval"
        approval = fresh_db.query(ApprovalRequest).filter(ApprovalRequest.task_id == ext_task_id).first()
        assert approval is not None
        assert approval.status == "Pending"
        assert approval.permission_class == "ExternalWrite"
