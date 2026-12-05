"""Phase 4 integration tests: AI Product Foundry (sandboxed workspace, Git init, stages, artifacts, release)."""

from pathlib import Path
import uuid
from fastapi.testclient import TestClient

from apps.api.main import app

client = TestClient(app)


def test_phase4_product_foundry_lifecycle_and_sandbox():
    suffix = uuid.uuid4().hex[:8]
    slug = f"proj-{suffix}"

    # 1. Create project -> creates sandboxed workspace + git init + idea_intake artifact
    res = client.post(
        "/api/v1/foundry/projects",
        json={
            "slug": slug,
            "name": f"Test Product {suffix}",
            "idea_summary": "A local task tracker CLI.",
        },
    )
    assert res.status_code == 201
    data = res.json()
    project_id = data["id"]
    ws_path = Path(data["workspace_path"])
    assert ws_path.exists()
    assert (ws_path / ".git").exists()
    assert data["git_initialized"] is True

    # 2. Path traversal outside workspace must be blocked (403)
    escape = client.post(
        f"/api/v1/foundry/projects/{project_id}/stages",
        json={
            "stage": "prd_generation",
            "title": "Bad Path",
            "file_path": "../../evil.md",
            "content": "blocked",
        },
    )
    assert escape.status_code == 403

    # 3. Advance stage using real Ollama model -> persists artifact in DB and workspace
    prd = client.post(
        f"/api/v1/foundry/projects/{project_id}/stages",
        json={
            "stage": "prd_generation",
            "title": "PRD Document",
            "file_path": "docs/04_prd.md",
            "use_model": True,
            "model_name": "qwen2.5:3b",
        },
    )
    assert prd.status_code == 201
    assert (ws_path / "docs" / "04_prd.md").exists()

    artifacts = client.get(f"/api/v1/foundry/projects/{project_id}/artifacts").json()
    assert len(artifacts) == 2

    # 4. Prepare release with test evidence
    rel = client.post(
        f"/api/v1/foundry/projects/{project_id}/releases",
        json={
            "version": "0.1.0",
            "release_notes": "Initial MVP release",
            "test_evidence": "All unit tests passed",
            "security_status": "reviewed",
        },
    )
    assert rel.status_code == 201
    assert rel.json()["approval_status"] == "Pending"
