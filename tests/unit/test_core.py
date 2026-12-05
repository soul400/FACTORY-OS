"""Unit tests for FACTORY OS Phase 1 core modules."""

from pathlib import Path
import pytest

from core.models.gateway import ModelGateway, ModelGatewayError
from core.observability.audit import redact_secrets
from core.permissions.engine import resolve_sandbox_path


def test_redact_secrets_masks_sensitive_keys():
    payload = {
        "username": "operator",
        "api_key": "sk-secret-123",
        "nested": {"password": "hunter2", "safe": "ok"},
    }
    redacted = redact_secrets(payload)
    assert redacted["username"] == "operator"
    assert redacted["api_key"] == "***REDACTED***"
    assert redacted["nested"]["password"] == "***REDACTED***"
    assert redacted["nested"]["safe"] == "ok"


def test_resolve_sandbox_path_allows_inside_and_blocks_escape(tmp_path: Path):
    ws = tmp_path / "agent_ws"
    ws.mkdir()
    inside = resolve_sandbox_path(ws, "notes/report.txt")
    assert inside == (ws / "notes" / "report.txt").resolve()

    with pytest.raises(PermissionError):
        resolve_sandbox_path(ws, "../outside.txt")


def test_model_gateway_blocks_external_provider_by_default():
    gw = ModelGateway()
    with pytest.raises(ModelGatewayError, match="disabled"):
        gw.generate(
            provider="openai_compat",
            model="gpt-4o",
            system_prompt="",
            user_prompt="hello",
        )
