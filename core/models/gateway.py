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
            with httpx.Client(timeout=10.0, trust_env=False) as client:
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
        runtime=None,
        cancelled=lambda: False,
    ) -> ModelResponse:
        from core.models.scheduler import lease, verify, capacity, monitored_chat
        from urllib.parse import urlparse
        from core.models.accounting import count

        start = time.perf_counter()
        if urlparse(self.base_url).hostname not in {"localhost", "127.0.0.1", "::1"}:
            raise ModelGatewayError("Loopback Ollama only")
        options = {"num_predict": max_output_tokens} if max_output_tokens else {}
        payload = dict(
            model=model, messages=messages, stream=False, keep_alive=0, options=options
        )
        if schema:
            payload["format"] = schema
        if runtime:
            timeout_seconds = min(timeout_seconds, runtime["timeout"])
            # Structured format is an Ollama decoding grammar, not a message.
            size = count(runtime, messages, self.base_url)
            payload["truncate"] = False
            cap = min(
                max_output_tokens or runtime["output_limit"],
                runtime["output_limit"],
            )
            if (
                size > runtime["input_limit"]
                or cap <= 0
                or size + cap > min(runtime["available"], runtime["task_limit"])
                or size + cap > runtime["context"]
            ):
                raise ModelGatewayError("Profile token ceiling")
            options.update(
                num_ctx=runtime["context"],
                num_thread=runtime["threads"],
                num_gpu=runtime["gpu_layers"],
                num_predict=cap,
            )
            if model.startswith("qwen3.5"):
                payload["think"] = runtime["think"]
        try:
            with (
                lease(timeout_seconds, cancelled) as deadline,
                httpx.Client(timeout=6, trust_env=False) as client,
            ):
                verify(client, self.base_url, runtime, model)
                remaining = deadline - time.monotonic()
                if remaining <= 0 or cancelled():
                    raise ModelGatewayError("Cancelled before dispatch")
                data = (
                    monitored_chat(
                        client, self.base_url, payload, deadline, runtime, cancelled
                    )
                    if runtime
                    else (
                        client.post(
                            f"{self.base_url}/api/chat", json=payload, timeout=remaining
                        )
                        .raise_for_status()
                        .json()
                    )
                )
                if (
                    time.monotonic() > deadline
                    or cancelled()
                    or data.get("model") != model
                ):
                    raise ModelGatewayError("Late, cancelled or unpinned response")
                if runtime:
                    i, o = data.get("prompt_eval_count", 0), data.get("eval_count", 0)
                    if not (
                        0 < i == size <= runtime["input_limit"]
                        and 0 < o <= cap
                        and i + o <= runtime["available"]
                    ):
                        raise ModelGatewayError("Unverified runtime metering")
                    capacity(runtime, True)
        except ModelGatewayError:
            raise
        except Exception as exc:
            raise ModelGatewayError("Local inference unavailable") from exc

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
            from core.models.scheduler import lease

            with (
                lease(timeout_seconds),
                httpx.Client(trust_env=False, timeout=timeout_seconds) as client,
            ):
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
        if (
            settings.app_env == "test"
            and self.openai_compat_enabled
            and external_adapter is not None
        ):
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
        runtime=None,
        cancelled=lambda: False,
    ) -> ModelResponse:
        if runtime and provider != "ollama":
            raise ModelGatewayError("Local profile required")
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
                **({"runtime": runtime, "cancelled": cancelled} if runtime else {}),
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
