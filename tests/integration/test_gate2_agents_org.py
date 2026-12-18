"""Gate 2 integration tests: Agent versioning/rollback/activation & Organization Engine cycle prevention."""

import uuid
from fastapi.testclient import TestClient

from apps.api.main import app

client = TestClient(app)


def test_gate2_agent_versioning_compare_rollback_and_activate():
    suffix = uuid.uuid4().hex[:8]
    # 1. Create agent in Draft
    res = client.post(
        "/api/v1/agents",
        json={
            "name": f"gate2-agent-{suffix}",
            "role": "Researcher",
            "mission": "Initial mission",
            "model_name": "qwen2.5:3b",
            "lifecycle_status": "Draft",
        },
    )
    assert res.status_code == 201
    agent_id = res.json()["id"]
    assert res.json()["lifecycle_status"] == "Draft"

    # 2. Update -> creates v2
    upd = client.patch(
        f"/api/v1/agents/{agent_id}",
        json={"role": "Senior Researcher", "mission": "Updated mission"},
    )
    assert upd.status_code == 200
    assert upd.json()["version"] == 2
    assert upd.json()["agent"]["role"] == "Senior Researcher"

    # 3. Compare v1 vs v2
    cmp_res = client.get(f"/api/v1/agents/{agent_id}/versions/compare?v1=1&v2=2")
    assert cmp_res.status_code == 200
    diff_fields = {d["field"] for d in cmp_res.json()["differences"]}
    assert "role" in diff_fields
    assert "mission" in diff_fields

    # 4. Rollback to v1 -> creates v3 with v1 role/mission
    rb_res = client.post(f"/api/v1/agents/{agent_id}/rollback/1")
    assert rb_res.status_code == 200
    assert rb_res.json()["new_version"] == 3
    assert rb_res.json()["agent"]["role"] == "Researcher"

    # 5. Safe test with real Ollama
    test_res = client.post(
        f"/api/v1/agents/{agent_id}/test",
        json={"prompt": "Reply with OK."},
    )
    assert test_res.status_code == 200
    assert len(test_res.json()["output"]) > 0

    # 6. Activate
    act_res = client.post(f"/api/v1/agents/{agent_id}/activate")
    assert act_res.status_code == 200
    assert act_res.json()["lifecycle_status"] == "Active"


def test_gate2_organization_hierarchy_and_cycle_prevention():
    suffix = uuid.uuid4().hex[:8]
    # Create two agents
    a1 = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"mgr-{suffix}", "role": "Manager"}).json()["id"]
    a2 = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"emp-{suffix}", "role": "Specialist"}).json()["id"]

    # Create org -> dept -> team -> position
    org = client.post("/api/v1/organizations", json={"name": f"Org-{suffix}", "description": "Test org"})
    assert org.status_code == 201
    org_id = org.json()["id"]

    dept = client.post(f"/api/v1/organizations/{org_id}/departments", json={"name": "Engineering"})
    assert dept.status_code == 201
    dept_id = dept.json()["id"]

    team = client.post(f"/api/v1/organizations/{org_id}/teams", json={"name": "Core AI", "department_id": dept_id})
    assert team.status_code == 201
    team_id = team.json()["id"]

    pos = client.post(
        f"/api/v1/organizations/{org_id}/positions",
        json={"title": "AI Lead", "department_id": dept_id, "team_id": team_id, "is_manager": True},
    )
    assert pos.status_code == 201
    pos_id = pos.json()["id"]

    # Assign agents
    asg1 = client.post(
        f"/api/v1/organizations/{org_id}/assignments",
        json={"agent_id": a1, "department_id": dept_id, "team_id": team_id, "position_id": pos_id},
    )
    assert asg1.status_code == 201
    asg2 = client.post(
        f"/api/v1/organizations/{org_id}/assignments",
        json={"agent_id": a2, "department_id": dept_id, "team_id": team_id},
    )
    assert asg2.status_code == 201

    # Valid reporting: a1 -> a2
    rep1 = client.post(
        f"/api/v1/organizations/{org_id}/reporting",
        json={"manager_agent_id": a1, "subordinate_agent_id": a2},
    )
    assert rep1.status_code == 201

    # Circular reporting: a2 -> a1 must be rejected with 422
    rep_cycle = client.post(
        f"/api/v1/organizations/{org_id}/reporting",
        json={"manager_agent_id": a2, "subordinate_agent_id": a1},
    )
    assert rep_cycle.status_code == 422

    # Self-reporting: a1 -> a1 must be rejected with 422
    rep_self = client.post(
        f"/api/v1/organizations/{org_id}/reporting",
        json={"manager_agent_id": a1, "subordinate_agent_id": a1},
    )
    assert rep_self.status_code == 422

    # Org chart
    chart = client.get(f"/api/v1/organizations/{org_id}/chart")
    assert chart.status_code == 200
    assert len(chart.json()["departments"]) == 1
    assert len(chart.json()["teams"]) == 1
    assert len(chart.json()["assignments"]) == 2
    assert len(chart.json()["reporting_relationships"]) == 1
