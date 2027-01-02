"""Opt-in loopback parity checks. No database, production tasks or answer logging."""

from core.models.accounting import counter
from core.models.gateway import ModelGatewayError, OllamaAdapter
from core.models.profiles import defaults
from core.models.scheduler import resources
from core.academy.professional import response_schema


def verify(model):
    spec = dict(defaults()[model], available=4096)
    adapter = OllamaAdapter("http://127.0.0.1:11434")
    measure = counter(spec, adapter.base_url)
    messages = [
        dict(role="system", content="Internal simulation only. Do not publish."),
        dict(role="user", content="حلّل الموارد وحدد المسؤوليات. Review 42 items.\n"),
    ]
    # Qwen splits digits individually. Verify rather than assuming this holds.
    messages[1]["content"] += "1" * (spec["input_limit"] - measure(messages))
    assert measure(messages) == spec["input_limit"]

    def send():
        return adapter.chat(
            model=model,
            messages=messages,
            timeout_seconds=spec["timeout"],
            runtime=spec,
            max_output_tokens=1,
            schema=response_schema(),
        )

    messages[1]["content"] += "1"
    assert measure(messages) == spec["input_limit"] + 1
    try:
        send()
    except ModelGatewayError as exc:
        if str(exc) != "Profile token ceiling":
            raise
    else:
        raise AssertionError("Oversize message dispatched")
    messages[1]["content"] = messages[1]["content"][:-1]
    print(model, "3073 denied", resources(), flush=True)
    result = send()
    assert result.prompt_tokens == spec["input_limit"]
    print(model, "verified", result.prompt_tokens, flush=True)


if __name__ == "__main__":
    for name in ("qwen2.5:3b", "qwen3.5:9b"):
        verify(name)
