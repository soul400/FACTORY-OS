"""Phase 3 integration tests: Virtual Company Factory (company, objectives, KPIs, workflow, analytics)."""

import uuid
from fastapi.testclient import TestClient

from apps.api.main import app
from apps.worker.runner import run_once

client = TestClient(app)


def test_phase3_virtual_company_workflow_and_analytics():
    suffix = uuid.uuid4().hex[:8]
    ceo = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"ceo-{suffix}", "role": "CEO"}).json()["id"]
    eng = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"eng-{suffix}", "role": "Engineer"}).json()["id"]

    # 1. Create Virtual Company (auto-creates Organization + 3 default departments)
    comp = client.post(
        "/api/v1/companies",
        json={
            "name": f"AI-Corp-{suffix}",
            "industry": "software",
            "mission": "Build reliable local AI systems.",
            "executive_agent_id": ceo,
        },
    )
    assert comp.status_code == 201
    comp_id = comp.json()["id"]
    org_id = comp.json()["organization_id"]

    # Assign agents to company's organization
    client.post(f"/api/v1/organizations/{org_id}/assignments", json={"agent_id": ceo})
    client.post(f"/api/v1/organizations/{org_id}/assignments", json={"agent_id": eng})

    # 2. Add Objective & KPI
    obj = client.post(f"/api/v1/companies/{comp_id}/objectives", json={"title": "Launch v1"}).json()
    kpi = client.post(
        f"/api/v1/companies/{comp_id}/kpis",
        json={"name": "Release Readiness", "target_value": 100.0, "current_value": 50.0, "objective_id": obj["id"]},
    ).json()
    client.patch(f"/api/v1/companies/kpis/{kpi['id']}", json={"current_value": 80.0})

    # 3. Create & Run a 2-step Operational Workflow
    wf = client.post(
        f"/api/v1/companies/{comp_id}/workflows",
        json={
            "name": "Product Delivery",
            "steps": [
                {"title": "Plan", "objective": "Reply with 'Plan ready.'", "agent_id": ceo},
                {"title": "Build", "objective": "Reply with 'Build ready.'", "agent_id": eng},
            ],
        },
    )
    assert wf.status_code == 201
    wf_id = wf.json()["id"]

    # Drain queue first
    while run_once("phase3-drain"):
        pass

    run_res = client.post(f"/api/v1/companies/workflows/{wf_id}/run")
    assert run_res.status_code == 200
    t1, t2 = run_res.json()["task_ids"]

    # Step 1 must run before Step 2 due to dependency
    assert run_once("phase3-worker") is True
    assert client.get(f"/tasks/{t1}").json()["status"] == "Completed"
    assert client.get(f"/tasks/{t2}").json()["status"] == "Queued"

    assert run_once("phase3-worker") is True
    assert client.get(f"/tasks/{t2}").json()["status"] == "Completed"

    # 4. Analytics reflects real DB state
    analytics = client.get(f"/api/v1/companies/{comp_id}/analytics").json()
    assert analytics["org_summary"]["departments"] == 3
    assert analytics["objectives_count"] == 1
    assert analytics["avg_kpi_progress_pct"] == 80.0
    assert analytics["tasks_completed"] == 2
