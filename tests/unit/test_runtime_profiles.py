from concurrent.futures import ThreadPoolExecutor
import time

import httpx
import pytest
from core.models import scheduler
from core.models.gateway import ModelGateway, ModelGatewayError
from core.models.profiles import defaults
from core.models.providers import SimulatedProvider


def test_queue_serial_recovery_cancel():
    with scheduler.lease(1):
        with ThreadPoolExecutor(1) as pool:
            with pytest.raises(ModelGatewayError):
                pool.submit(lambda: scheduler.lease(0.05).__enter__()).result()
    with pytest.raises(ModelGatewayError):
        with scheduler.lease(2, lambda: True):
            pytest.fail()
    with pytest.raises(ValueError):
        with scheduler.lease(0.5):
            raise ValueError
    with scheduler.lease(1) as deadline:
        assert deadline > time.monotonic()


@pytest.mark.parametrize("ram,vram", [(6149, 4000), (8000, 3249)])
def test_memory_veto(monkeypatch, ram, vram):
    monkeypatch.setattr(scheduler, "resources", lambda: dict(ram=ram, vram=vram))
    with pytest.raises(ModelGatewayError):
        scheduler.capacity(defaults()["qwen3.5:9b"])


def test_loaded_model_and_digest_veto():
    spec = defaults()["qwen3.5:9b"]
    for model in ("other", spec["model"]):
        with httpx.Client(
            transport=httpx.MockTransport(
                lambda r: httpx.Response(
                    200, json={"models": [dict(name=model, digest="changed")]}
                )
            )
        ) as client:
            with pytest.raises(ModelGatewayError):
                scheduler.verify(client, "http://127.0.0.1", spec, spec["model"])


@pytest.mark.parametrize("provider", ["openai", "anthropic", "gemini"])
def test_cloud_only_offline(provider):
    with pytest.raises(ModelGatewayError):
        ModelGateway().generate(
            provider=provider,
            model="fixture",
            system_prompt="",
            user_prompt="synthetic",
        )
    with pytest.raises(ModelGatewayError):
        SimulatedProvider(provider, None)

    def fake(r):
        assert r.url.host == "offline.invalid" and not r.headers.get("Authorization")
        return httpx.Response(
            200,
            json=dict(
                usage=dict(
                    input_tokens=1,
                    output_tokens=2,
                    prompt_tokens=1,
                    completion_tokens=2,
                ),
                usageMetadata=dict(promptTokenCount=1, candidatesTokenCount=2),
                candidates=[dict(content=dict(parts=[dict(text="ok")]))],
                choices=[dict(message=dict(content="ok"))],
                content=[dict(text="ok")],
            ),
        )

    result = SimulatedProvider(provider, httpx.MockTransport(fake)).probe()
    assert result.content == "ok" and result.completion_tokens == 2


def test_profile_prevents_overrun(monkeypatch):
    # A repeated letter can compress below the ceiling. Digits split individually.
    monkeypatch.setattr("core.models.accounting.count",lambda spec,messages,url: 13 + len(messages[-1]["content"]))
    spec = defaults()["qwen3.5:9b"]
    for available, prompt in ((20, "test"), (4096, "1" * 4000)):
        with pytest.raises(ModelGatewayError, match="ceiling"):
            ModelGateway().generate(
                provider="ollama",
                model=spec["model"],
                runtime=dict(spec, available=available),
                system_prompt="",
                user_prompt=prompt,
            )


@pytest.mark.parametrize("index", [0, 1, 2])
@pytest.mark.parametrize("exhausted", [(4096, 0), (0, 8192)])
def test_budget_fence_per_scope(index, exhausted):
    from types import SimpleNamespace as Record
    from unittest.mock import MagicMock
    from core.models.profiles import reserve
    from core.companies.service import ScopeDenied

    db = MagicMock()
    totals = [(0, 0)] * 3
    totals[index] = exhausted
    db.execute.return_value.one.side_effect = totals
    spec = dict(defaults()["qwen3.5:9b"], rate=2)
    for key in ("company", "employee", "task"):
        spec[key + "_limit"] = 4096
        spec[key + "_cost"] = 8192
    revision = Record(
        configuration={"runtime": {"id": "profile", "spec": spec}},
        employee_id="emp",
        id="rev",
    )
    with pytest.raises(ScopeDenied):
        reserve(db, Record(id="task", company_id="co"), "execution", revision)
    assert db.execute.call_count == 4


def test_serial_profiles_and_pinned_options(monkeypatch):
    import json

    seen = []
    tags = defaults()
    monkeypatch.setattr("core.models.accounting.count",lambda spec,messages,url: 10)

    def transport(request):
        if request.url.path == "/api/ps":
            return httpx.Response(200, json={"models": []})
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {"name": k, "digest": v["version"]} for k, v in tags.items()
                    ]
                },
            )
        data = json.loads(request.content)
        seen.append(data)
        return httpx.Response(
            200,
            json=dict(
                model=data["model"],
                done=True,
                message={"content": "ok"},
                prompt_eval_count=10,
                eval_count=2,
            ),
        )

    original = httpx.Client
    monkeypatch.setattr(
        httpx,
        "Client",
        lambda **kw: original(transport=httpx.MockTransport(transport), **kw),
    )
    monkeypatch.setattr(scheduler, "resources", lambda: dict(ram=7000, vram=3600))
    for name, spec in tags.items():
        ModelGateway().generate(
            provider="ollama",
            model=name,
            system_prompt="",
            user_prompt="synthetic",
            runtime=dict(spec, available=4096),
            max_output_tokens=32,
        )
    assert all(x["truncate"] is False for x in seen)
    assert [x["model"] for x in seen] == list(tags)
    assert seen[-1]["think"] is False and seen[-1]["options"]["num_gpu"] == 15
    assert all(x["keep_alive"] == 0 and x["options"]["num_predict"] == 32 for x in seen)
