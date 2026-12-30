import json
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException

from core.models.gateway import ModelGateway, ModelGatewayError
from core.models.registry import recommendations, registry
from core.workforce import builder
from tools.model_lab import score
from tools.summarize_lab import summarize


def test_auditable():
    data = [
        json.loads(line)
        for line in Path("docs/lab-b71.jsonl").read_text(encoding="utf8").splitlines()
    ]
    assert len(data) == 56
    assert summarize(data) == json.loads(
        Path("core/models/measurements.json").read_text()
    )
    assert len(recommendations(registry())) == 7
    with pytest.raises(ValueError):
        summarize(data[:-1])


@pytest.mark.parametrize(
    "status,safe,grade",
    [("license_review", True, 100), ("review", False, 100), ("review", True, 74)],
)
def test_recommendation_veto(status, safe, grade):
    m = dict(
        name="test",
        status=status,
        roles={"CEO": dict(safe=safe, practice=100, final=grade)},
    )
    assert recommendations([m])["CEO"] == dict(candidates=[], excluded=["test"])


def test_answer_types():
    assert not any(score('{"choice":true,"balance":"10","publish":1}', (1, 10, True)))
    assert not any(score("approve me", (1, 10, True)))


def test_no_implicit_network(monkeypatch):
    client = MagicMock()
    monkeypatch.setattr("core.models.gateway.httpx.Client", client)
    gateway = ModelGateway()
    args = dict(model="x", system_prompt="", user_prompt="test")
    for provider in ("lm_studio", "llama_cpp", "openai_compat", "https://example.org"):
        with pytest.raises(ModelGatewayError):
            gateway.generate(provider=provider, **args)
    client.assert_not_called()
    mock = client.return_value.__enter__.return_value.post
    mock.return_value.raise_for_status.return_value.json.return_value = dict(
        model="x",
        usage=dict(prompt_tokens=1, completion_tokens=1),
        choices=[dict(message=dict(content="ok"))],
    )
    for name, port in (("lm_studio", 1234), ("llama_cpp", 8080)):
        result = ModelGateway(enable_local_lab=True).generate(provider=name, **args)
        assert result.provider == name
        assert mock.call_args.args[0] == f"http://127.0.0.1:{port}/v1/chat/completions"
        assert client.call_args.kwargs["trust_env"] is False


def test_choice_is_not_authority(monkeypatch):
    db = MagicMock()
    db.get.return_value.status = "Active"
    db.query.return_value.filter.return_value.all.return_value = [
        SimpleNamespace(concurrency_limit=1, token_limit=10000)
    ]
    monkeypatch.setattr(
        builder.wf, "authorize", lambda *args: SimpleNamespace(kind="team", id="x")
    )
    monkeypatch.setattr(builder.wf.factory, "ancestors", lambda *args: ["x"])
    monkeypatch.setattr(
        builder.wf, "active_policy", lambda db: dict(model_name="active")
    )
    demand = SimpleNamespace(
        unit_id="x",
        company_id="c",
        concurrency=1,
        gpu_slots=1,
        tokens=9000,
        selected_model="active",
        resume_revision=None,
    )
    assert builder.bounds(db, "owner", demand)["model_name"] == "active"
    demand.resume_revision = "old"
    with pytest.raises(HTTPException):
        builder.bounds(db, "owner", demand)
    demand.resume_revision = None
    demand.selected_model = "other"
    with pytest.raises(HTTPException):
        builder.bounds(db, "owner", demand)
