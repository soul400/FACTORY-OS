"""Offline provider contracts. No socket transport, API keys or production dispatch."""

import httpx
from core.models.gateway import ModelGatewayError, ModelResponse

PROVIDERS = {
    "ollama": "local",
    "lm_studio": "mock",
    "llama_cpp": "mock",
    "openai": "disabled",
    "anthropic": "disabled",
    "gemini": "disabled",
}


class SimulatedProvider:
    def __init__(self, provider, transport):
        if provider not in ("openai", "anthropic", "gemini") or not isinstance(
            transport, httpx.MockTransport
        ):
            raise ModelGatewayError("Only offline provider fixtures are accepted")
        self.provider = provider
        self.transport = transport

    def probe(self):
        message = {"role": "user", "content": "Synthetic connectivity check"}
        body = {"model": "fixture", "messages": [message], "max_tokens": 16}
        path = "/v1/chat/completions"
        if self.provider == "anthropic":
            path = "/v1/messages"
        elif self.provider == "gemini":
            path = "/v1beta/models/fixture:generateContent"
            body = {
                "contents": [{"role": "user", "parts": [{"text": message["content"]}]}],
                "generationConfig": {"maxOutputTokens": 16},
            }
        with httpx.Client(
            base_url="https://offline.invalid",
            transport=self.transport,
            trust_env=False,
        ) as client:
            result = client.post(path, json=body).raise_for_status().json()
        if self.provider == "gemini":
            content = result["candidates"][0]["content"]["parts"][0]["text"]
            usage = result["usageMetadata"]
            tokens = (usage["promptTokenCount"], usage["candidatesTokenCount"])
        elif self.provider == "anthropic":
            content = result["content"][0]["text"]
            tokens = (result["usage"]["input_tokens"], result["usage"]["output_tokens"])
        else:
            content = result["choices"][0]["message"]["content"]
            tokens = (
                result["usage"]["prompt_tokens"],
                result["usage"]["completion_tokens"],
            )
        return ModelResponse(content, "fixture", self.provider, *tokens, 0)
