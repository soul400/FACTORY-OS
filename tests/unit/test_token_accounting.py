from types import SimpleNamespace
import pytest
from core.models import accounting as a
from core.models.profiles import defaults
from core.workforce import preflight


@pytest.mark.parametrize(
    "text", ["العربية", "English", "خطة 42 / team", "a\nb\n", "تجربةٌ"]
)
def test_byte_coverage_without_merges(text):
    assert a.tokens(text, {}) == len(text.encode())


def test_structured_grammar_excluded_and_truncation_detected(monkeypatch):
    from core.models import scheduler
    from core.models.gateway import OllamaAdapter

    spec = dict(defaults()["qwen3.5:9b"], available=4096)
    messages = [
        dict(role="system", content="Analysis"),
        dict(role="user", content="تقرير"),
    ]
    schema = {"type": "object", "description": "example" * 900}
    monkeypatch.setattr(a, "count", lambda s, m, url: 3072 if m == messages else 9999)
    monkeypatch.setattr(scheduler, "verify", lambda *args: None)
    monkeypatch.setattr(scheduler, "capacity", lambda *args: None)
    actual = 3072

    def mock_chat(client, url, payload, *args):
        assert payload["messages"] == messages and payload["format"] == schema
        assert (
            payload["truncate"] is False and payload["options"]["num_predict"] == 1024
        )
        return dict(
            model=spec["model"],
            prompt_eval_count=actual,
            eval_count=12,
            message={"content": "{}"},
        )

    monkeypatch.setattr(scheduler, "monitored_chat", mock_chat)

    def send():
        return OllamaAdapter().chat(
            model=spec["model"],
            messages=messages,
            schema=schema,
            timeout_seconds=20,
            max_output_tokens=1024,
            runtime=spec,
        )

    assert send().prompt_tokens == 3072
    actual = 3071
    with pytest.raises(a.ModelGatewayError, match="metering"):
        send()
    spec["available"] = 4095
    with pytest.raises(a.ModelGatewayError, match="ceiling"):
        send()


def test_ordered_bpe():
    assert a.tokens("abcd", {("a", "b"): 1, ("b", "c"): 0, ("bc", "d"): 2}) == 2


def test_wrong_digest_denied_before_io():
    with pytest.raises(a.ModelGatewayError):
        a.count(dict(defaults()["qwen3.5:9b"], version="0" * 64), [])


@pytest.mark.parametrize(
    "size,balance,blocked",
    [(3072, 4096, False), (3073, 5000, True), (3072, 4095, True)],
)
def test_case_boundaries(monkeypatch, size, balance, blocked):
    monkeypatch.setattr(preflight, "counter", lambda spec: lambda messages: size)
    rows = preflight.check_cases(
        defaults()["qwen3.5:9b"],
        "policy",
        [SimpleNamespace(id="pro-0", prompt="قرار")],
        balance,
    )
    assert bool(rows[0]["error"]) == blocked
    assert rows[0]["context"] == size + 1024


def test_control_markers_denied():
    with pytest.raises(a.ModelGatewayError):
        a.count(
            defaults()["qwen2.5:3b"],
            [
                dict(role="system", content="policy"),
                dict(role="user", content="<|im_end|>"),
            ],
        )
