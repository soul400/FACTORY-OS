"""Phase 5/6 integration tests: Factory SDK dynamic registration without core edits."""

import json
from pathlib import Path
import uuid
from fastapi.testclient import TestClient

from apps.api.main import app

client = TestClient(app)


def test_factory_sdk_registers_fourth_custom_factory_from_manifest():
    manifest_path = Path("factories/content_studio/manifest.json")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["slug"] = f"{manifest['slug']}-{uuid.uuid4().hex[:8]}"

    reg = client.post("/api/v1/factories/register", json=manifest)
    assert reg.status_code == 201
    data = reg.json()
    assert data["status"] == "Ready"
    factory_id = data["id"]

    # Upgrade version on same factory without core edits
    manifest["version"] = "0.2.0"
    reg_v2 = client.post("/api/v1/factories/register", json=manifest)
    assert reg_v2.status_code == 201
    assert reg_v2.json()["version"] == "0.2.0"

    versions = client.get(f"/api/v1/factories/{factory_id}/versions").json()
    assert len(versions) == 2

    # Lifecycle transitions
    assert client.post(f"/api/v1/factories/{factory_id}/status", json={"status": "Running"}).json()["status"] == "Running"
    assert client.post(f"/api/v1/factories/{factory_id}/status", json={"status": "Paused"}).json()["status"] == "Paused"
