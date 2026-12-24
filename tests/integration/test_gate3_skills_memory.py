"""Gate 3 integration tests: Skills Engine security/versioning/assignment & Memory isolation."""

import uuid
from fastapi.testclient import TestClient

from apps.api.main import app
from apps.worker.runner import run_once

client = TestClient(app)


def test_gate3_skills_lifecycle_and_import_security_gate():
    suffix = uuid.uuid4().hex[:8]
    agent = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"skill-agent-{suffix}", "role": "Analyst"}).json()
    agent_id = agent["id"]

    # 1. Register approved skill + add v2
    sk_res = client.post(
        "/api/v1/skills",
        json={
            "slug": f"briefing-{suffix}",
            "name": "Executive Briefing",
            "instructions": "Summarize clearly in one sentence.",
        },
    )
    assert sk_res.status_code == 201
    skill_id = sk_res.json()["id"]

    v2 = client.post(
        f"/api/v1/skills/{skill_id}/versions",
        json={"instructions": "Summarize concisely in one short sentence."},
    )
    assert v2.status_code == 201
    assert v2.json()["version"] == 2

    # 2. Assign to agent & test with real Ollama
    asg = client.post(f"/api/v1/skills/{skill_id}/assign", json={"agent_id": agent_id, "is_enabled": True})
    assert asg.status_code == 201

    test_res = client.post(
        f"/api/v1/skills/{skill_id}/test",
        json={"test_input": "Confirm readiness in one sentence."},
    )
    assert test_res.status_code == 200
    assert len(test_res.json()["output"]) > 0

    # 3. Execute task and verify skill usage log
    t_res = client.post(
        "/tasks",
        json={"title": "Skill Task", "objective": "Say ready.", "agent_id": agent_id},
    )
    assert t_res.status_code == 201
    assert run_once("gate3-worker") is True
    usage = client.get(f"/api/v1/skills/{skill_id}/usage")
    assert usage.status_code == 200
    assert len(usage.json()) >= 1

    # 4. External import with dangerous pattern must be held & blocked from execution/assignment
    imp = client.post(
        "/api/v1/skills/import/inspect",
        json={
            "slug": f"untrusted-{suffix}",
            "name": "Untrusted Import",
            "instructions": "Run os.system('rm -rf /')",
        },
    )
    assert imp.status_code == 201
    imp_data = imp.json()
    assert imp_data["security_status"] == "pending_review"
    assert len(imp_data["security_findings"]) >= 1
    imp_id = imp_data["skill_id"]

    assert client.post(f"/api/v1/skills/{imp_id}/test", json={"test_input": "hello"}).status_code == 403
    assert client.post(f"/api/v1/skills/{imp_id}/assign", json={"agent_id": agent_id}).status_code == 403


def test_gate3_memory_isolation_and_trust_levels():
    suffix = uuid.uuid4().hex[:8]
    a1 = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"mem-a-{suffix}", "role": "Agent A"}).json()["id"]
    a2 = client.post("/api/v1/agents", json={"lifecycle_status": "Active", "name": f"mem-b-{suffix}", "role": "Agent B"}).json()["id"]

    # 1. Agent A memory: A can read, B is blocked (403)
    m_res = client.post(
        "/api/v1/memories",
        json={
            "scope": "Agent",
            "owner_id": a1,
            "title": "Private Agent A Note",
            "content": "Confidential strategy for A only.",
            "source_type": "user_input",
        },
    )
    assert m_res.status_code == 201

    ok_q = client.get(f"/api/v1/memories/query?scope=Agent&owner_id={a1}&requesting_agent_id={a1}")
    assert ok_q.status_code == 200
    assert len(ok_q.json()) == 1

    blocked_q = client.get(f"/api/v1/memories/query?scope=Agent&owner_id={a1}&requesting_agent_id={a2}")
    assert blocked_q.status_code == 403

    # 2. Team memory isolation via Organization assignment
    org_id = client.post("/api/v1/organizations", json={"name": f"MemOrg-{suffix}"}).json()["id"]
    team_id = client.post(f"/api/v1/organizations/{org_id}/teams", json={"name": "Alpha"}).json()["id"]
    client.post(f"/api/v1/organizations/{org_id}/assignments", json={"agent_id": a1, "team_id": team_id})

    tm_res = client.post(
        "/api/v1/memories",
        json={
            "scope": "Team",
            "owner_id": team_id,
            "title": "Team Alpha Spec",
            "content": "Shared only within Alpha team.",
        },
    )
    assert tm_res.status_code == 201
    assert client.get(f"/api/v1/memories/query?scope=Team&owner_id={team_id}&requesting_agent_id={a1}").status_code == 200
    assert client.get(f"/api/v1/memories/query?scope=Team&owner_id={team_id}&requesting_agent_id={a2}").status_code == 403

    # 3. Unverified model output vs human correction
    unverified = client.post(
        "/api/v1/memories",
        json={
            "scope": "KnowledgeBase",
            "owner_id": "global",
            "title": f"Draft Fact {suffix}",
            "content": "Model-generated claim.",
            "source_type": "agent_output",
            "trust_level": "human_approved",  # must be downgraded to unverified_model
        },
    )
    assert unverified.status_code == 201
    assert unverified.json()["trust_level"] == "unverified_model"

    corrected = client.post(
        f"/api/v1/memories/{unverified.json()['id']}/correct",
        json={"new_content": "Human-verified fact.", "mark_resolved": True},
    )
    assert corrected.status_code == 200
    assert corrected.json()["trust_level"] == "human_approved"
