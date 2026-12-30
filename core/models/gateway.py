"""Provider-independent Model Gateway with Ollama local discovery and inference."""

from dataclasses import dataclass
import time
from typing import Any, Protocol
import httpx

from core.config import get_settings


@dataclass(frozen=True)
class ModelInfo:
    name: str
    provider: str
    size_bytes: int | None = None
    family: str | None = None
    parameter_size: str | None = None


@dataclass(frozen=True)
class ModelResponse:
    content: str
    model: str
    provider: str
    prompt_tokens: int
    completion_tokens: int
    duration_ms: int


class ModelGatewayError(RuntimeError):
    """Normalized model gateway exception."""


class OllamaAdapter:
    def __init__(self, base_url: str | None = None, timeout: float = 120.0) -> None:
        self.base_url = (base_url or get_settings().ollama_base_url).rstrip("/")
        self.timeout = timeout

    def discover_models(self) -> list[ModelInfo]:
        try:
            with httpx.Client(timeout=10.0) as client:
                resp = client.get(f"{self.base_url}/api/tags")
                resp.raise_for_status()
                payload = resp.json()
        except Exception as exc:
            raise ModelGatewayError(f"Ollama discovery failed: {exc}") from exc

        models: list[ModelInfo] = []
        for item in payload.get("models", []):
            details = item.get("details") or {}
            models.append(
                ModelInfo(
                    name=item["name"],
                    provider="ollama",
                    size_bytes=item.get("size"),
                    family=details.get("family"),
                    parameter_size=details.get("parameter_size"),
                )
            )
        return models

    def health_check(self) -> tuple[bool, int, list[str], str | None]:
        start = time.perf_counter()
        try:
            models = self.discover_models()
            elapsed = int((time.perf_counter() - start) * 1000)
            return True, elapsed, [m.name for m in models], None
        except Exception as exc:
            elapsed = int((time.perf_counter() - start) * 1000)
            return False, elapsed, [], str(exc)

    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        timeout_seconds: int = 120,
        max_output_tokens: int | None = None,
        schema: dict | None = None,
    ) -> ModelResponse:
        start = time.perf_counter()
        try:
            with httpx.Client(timeout=float(timeout_seconds)) as client:
                resp = client.post(
                    f"{self.base_url}/api/chat",
                    json={
                        "model": model,
                        "messages": messages,
                        "stream": False,
                        **({"format": schema} if schema else {}),
                        **(
                            {"options": {"num_predict": max_output_tokens}}
                            if max_output_tokens
                            else {}
                        ),
                    },
                )
                resp.raise_for_status()
                data: dict[str, Any] = resp.json()
        except Exception as exc:
            raise ModelGatewayError(f"Ollama chat failed for '{model}': {exc}") from exc

        elapsed = int((time.perf_counter() - start) * 1000)
        message = data.get("message") or {}
        return ModelResponse(
            content=message.get("content", ""),
            model=data.get("model", model),
            provider="ollama",
            prompt_tokens=int(data.get("prompt_eval_count") or 0),
            completion_tokens=int(data.get("eval_count") or 0),
            duration_ms=elapsed,
        )


class ChatAdapter(Protocol):
    def chat(
        self,
        *,
        model: str,
        messages: list[dict[str, str]],
        timeout_seconds: int,
        max_output_tokens: int | None,
        schema: dict | None = None,
    ) -> ModelResponse: ...


class LocalChatAdapter:
    """Fixed loopback OpenAI-compatible endpoints, no credentials or redirects."""

    def __init__(self, provider):
        self.provider = provider
        self.port = {"lm_studio": 1234, "llama_cpp": 8080}[provider]

    def chat(self, *, model, messages, timeout_seconds, max_output_tokens, schema=None):
        if schema:
            raise ModelGatewayError(
                "Structured output has not been validated on this adapter"
            )
        start = time.perf_counter()
        try:
            with httpx.Client(trust_env=False, timeout=timeout_seconds) as client:
                response = (
                    client.post(
                        f"http://127.0.0.1:{self.port}/v1/chat/completions",
                        json=dict(
                            model=model,
                            messages=messages,
                            stream=False,
                            max_tokens=max_output_tokens or 512,
                        ),
                    )
                    .raise_for_status()
                    .json()
                )
            usage = response["usage"]
            return ModelResponse(
                response["choices"][0]["message"]["content"],
                response["model"],
                self.provider,
                usage["prompt_tokens"],
                usage["completion_tokens"],
                int((time.perf_counter() - start) * 1000),
            )
        except Exception as exc:
            raise ModelGatewayError("Local chat unavailable") from exc


class ModelGateway:
    """Unified provider-independent gateway (local-first)."""

    def __init__(
        self,
        *,
        enable_local_lab: bool = False,
        external_adapter: ChatAdapter | None = None,
    ) -> None:
        settings = get_settings()
        self.ollama = OllamaAdapter(settings.ollama_base_url)
        self.adapters: dict[str, ChatAdapter] = {}
        if enable_local_lab:
            self.adapters = {
                name: LocalChatAdapter(name) for name in ("lm_studio", "llama_cpp")
            }
        self.openai_compat_enabled = settings.openai_compat_enabled
        # Only trusted composition code can supply a future owner-authorized adapter.
        # No application route or worker installs one.
        if self.openai_compat_enabled and external_adapter is not None:
            self.adapters["openai_compat"] = external_adapter

    def list_local_models(self) -> list[ModelInfo]:
        return self.ollama.discover_models()

    def check_health(self) -> dict[str, Any]:
        healthy, latency_ms, names, err = self.ollama.health_check()
        return {
            "provider": "ollama",
            "is_healthy": healthy,
            "latency_ms": latency_ms,
            "models": names,
            "error": err,
        }

    def generate(
        self,
        *,
        provider: str,
        model: str,
        system_prompt: str,
        user_prompt: str,
        timeout_seconds: int = 120,
        max_output_tokens: int | None = None,
        schema: dict | None = None,
    ) -> ModelResponse:
        if provider == "ollama" or provider in self.adapters:
            messages = []
            if system_prompt:
                messages.append({"role": "system", "content": system_prompt})
            messages.append({"role": "user", "content": user_prompt})
            return self.adapters.get(provider, self.ollama).chat(
                model=model,
                messages=messages,
                timeout_seconds=timeout_seconds,
                max_output_tokens=max_output_tokens,
                **({"schema": schema} if schema else {}),
            )

        if provider == "openai_compat":
            if not self.openai_compat_enabled:
                raise ModelGatewayError(
                    "External OpenAI-compatible provider is disabled by local-first policy."
                )
            raise ModelGatewayError(
                "External OpenAI-compatible adapter is not configured."
            )

        raise ModelGatewayError(f"Unsupported model provider '{provider}'.")
