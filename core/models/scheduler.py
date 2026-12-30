"""One host-local inference lease, shared by workers and API processes."""

import ctypes
import os
import subprocess
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path
from core.models.gateway import ModelGatewayError


def resources():
    if os.name != "nt":
        raise ModelGatewayError("Windows resource probe required")
    data = (ctypes.c_ulonglong * 8)()
    data[0] = 64
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(data)):
        raise ModelGatewayError("RAM telemetry unavailable")
    try:
        output = subprocess.check_output(
            [
                "nvidia-smi",
                "--id=0",
                "--query-gpu=memory.free,utilization.gpu",
                "--format=csv,noheader,nounits",
            ],
            timeout=4,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        free, busy = map(int, output.strip().split(","))
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        raise ModelGatewayError("GPU telemetry unavailable") from exc
    return dict(ram=data[2] // 1048576, vram=free, gpu=busy)


@contextmanager
def lease(seconds, cancelled=lambda: False):
    deadline = time.monotonic() + seconds
    path = Path(tempfile.gettempdir()) / "factory-os-inference-v1.lock"
    with path.open("a+b") as f:
        while True:
            if cancelled() or time.monotonic() >= deadline:
                raise ModelGatewayError("Inference queue expired or cancelled")
            try:
                if os.name == "nt":
                    import msvcrt

                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError:
                time.sleep(0.1)
        yield deadline


def capacity(spec, warm=False):
    free = resources()
    if free["ram"] < (1250 if warm else spec["ram"] + 1250) or free["vram"] < (
        350 if warm else spec["vram"] + 350
    ):
        raise ModelGatewayError("Insufficient memory reserve")


def verify(client, url, spec, model):
    loaded = client.get(url + "/api/ps").raise_for_status().json()["models"]
    if any(m["name"] != model for m in loaded):
        raise ModelGatewayError("A different model is resident")
    if spec:
        tags = client.get(url + "/api/tags").raise_for_status().json()["models"]
        if (
            spec["model"] != model
            or not any(
                m["name"] == model and m["digest"] == spec["version"] for m in tags
            )
            or any(m["digest"] != spec["version"] for m in loaded)
        ):
            raise ModelGatewayError("Model fingerprint mismatch")
        capacity(spec, bool(loaded))
    elif os.name == "nt":
        from core.models.profiles import defaults

        if model in defaults():
            capacity(defaults()[model], bool(loaded))
        else:
            tags = client.get(url + "/api/tags").raise_for_status().json()["models"]
            size = next((m["size"] for m in tags if m["name"] == model), None)
            if not size:
                raise ModelGatewayError("Unknown model size")
            mb = size // 1048576 + 512
            capacity(dict(ram=mb, vram=min(3500, mb)), bool(loaded))


def monitored_chat(client, url, payload, deadline, spec, cancelled):
    """Close the streaming request if the lease, authorization or reserve is lost."""
    import json

    chunks = []
    next_probe = 0
    remaining = deadline - time.monotonic()
    if remaining <= 0:
        raise ModelGatewayError("Inference deadline exceeded")
    with client.stream(
        "POST", url + "/api/chat", json=dict(payload, stream=True), timeout=remaining
    ) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line:
                continue
            now = time.monotonic()
            if now >= deadline:
                raise ModelGatewayError("Inference deadline exceeded")
            if now >= next_probe:
                if cancelled():
                    raise ModelGatewayError("Inference cancelled")
                capacity(spec, True)
                next_probe = now + 2
            frame = json.loads(line)
            if frame.get("model") != payload["model"] or frame.get("error"):
                raise ModelGatewayError("Unexpected local model response")
            chunks.append(frame.get("message", {}).get("content", ""))
            if frame.get("done") is True:
                frame["message"] = {"content": "".join(chunks)}
                return frame
    raise ModelGatewayError("Incomplete response")
