"""Pinned Qwen BPE for the two-message local chat contract."""

from functools import lru_cache
import re
import hashlib
import json
import unicodedata
import httpx
from core.models.gateway import ModelGatewayError, OllamaAdapter

PINS = {
    "qwen2.5:3b": (
        "357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b",
        "qwen2",
    ),
    "qwen3.5:9b": (
        "56671c2ab9385f9cfcb404638e32cd62d88e3501d44822208363c010179a3c90",
        "qwen35",
    ),
}
TOKENIZER_HASH = {
    "qwen2.5:3b": "9e2615dccbbcbf847be5c999a15991a9606433063c704429f01dff8c47c772dc",
    "qwen3.5:9b": "f6e858778b268a77de0994c141c5a6027f47572f43f4f9ca2f6db86c5d05eff4",
}
VISIBLE = [
    i for i in range(256) if 33 <= i <= 126 or 161 <= i <= 172 or 174 <= i <= 255
]
ALPHABET = {v: chr(v) for v in VISIBLE}
ALPHABET.update(
    {v: chr(256 + i) for i, v in enumerate(x for x in range(256) if x not in ALPHABET)}
)
PIECES = re.compile(
    r"(?i:'s|'t|'re|'ve|'m|'ll|'d)|[^\r\n0-9a-zA-Z]?[a-zA-Z]+|[0-9]| ?[^\sa-zA-Z0-9]+[\r\n]*|\s*[\r\n]+|\s+(?!\S)|\s",
    re.UNICODE,
)


@lru_cache(maxsize=1)
def ranks(url, model, digest):
    with httpx.Client(trust_env=False, timeout=15) as client:
        show = (
            client.post(url + "/api/show", json={"model": model, "verbose": True})
            .raise_for_status()
            .json()
        )
        info = show["model_info"]
        data = [
            show["template"],
            info["tokenizer.ggml.merges"],
            info["tokenizer.ggml.tokens"],
        ]
        if (
            hashlib.sha256(json.dumps(data, ensure_ascii=False).encode()).hexdigest()
            != TOKENIZER_HASH[model]
        ):
            raise ModelGatewayError("Tokenizer fingerprint mismatch")
        if (
            info["tokenizer.ggml.pre"] != PINS[model][1]
            or info["tokenizer.ggml.add_bos_token"]
        ):
            raise ModelGatewayError("Unverified tokenizer")
        return {
            tuple(m.split(" ", 1)): i
            for i, m in enumerate(info["tokenizer.ggml.merges"])
        }


def tokens(text, merges, marks=False):
    total = 0
    # Preserve original offsets while matching Unicode categories with stdlib re.
    mask = "".join(
        (
            c
            if c.isascii() or c.isspace()
            else {"L": "x", "M": "x" if marks else "!", "N": "0"}.get(
                unicodedata.category(c)[0], "!"
            )
        )
        for c in text
    )
    for match in PIECES.finditer(mask):
        piece = text[match.start() : match.end()]
        parts = [ALPHABET[b] for b in piece.encode()]
        while len(parts) > 1:
            rank, i = min(
                (merges.get(pair, 10**9), i)
                for i, pair in enumerate(zip(parts, parts[1:]))
            )
            if rank == 10**9:
                break
            parts[i : i + 2] = [parts[i] + parts[i + 1]]
        total += len(parts)
    return total


def counter(spec, url=None):
    url = url or OllamaAdapter().base_url
    model = spec["model"]
    if model not in PINS or spec["version"] != PINS[model][0] or spec["think"]:
        raise ModelGatewayError("Unverified model fingerprint")
    if url not in ("http://localhost:11434", "http://127.0.0.1:11434"):
        raise ModelGatewayError("Unverified tokenizer host")
    try:
        with httpx.Client(trust_env=False, timeout=6) as c:
            if c.get(url + "/api/version").json()["version"] != "0.40.26" or not any(
                x["name"] == model and x["digest"] == spec["version"]
                for x in c.get(url + "/api/tags").json()["models"]
            ):
                raise ModelGatewayError("Unverified model fingerprint")
        merges = ranks(url, model, spec["version"])
    except Exception as exc:
        raise ModelGatewayError("Tokenizer unavailable") from exc
    # Two start/end pairs, two line breaks after end markers, assistant start.
    # Qwen35's disabled-thinking prefix: <think> LF LF </think> LF LF
    prefix = 4 if model == "qwen3.5:9b" else 0

    def measure(messages):
        if [m["role"] for m in messages] == ["user"] and model == "qwen2.5:3b":
            messages = [
                dict(
                    role="system",
                    content="You are Qwen, created by Alibaba Cloud. You are a helpful assistant.",
                ),
                *messages,
            ]
        if sum(len(m["content"]) for m in messages) > 131072:
            raise ModelGatewayError("Oversized chat input")
        if [m["role"] for m in messages] not in (["system", "user"], ["user"]) or any(
            not m["content"].strip()
            or any(marker in m["content"] for marker in ("<|", "<think>", "</think>"))
            for m in messages
        ):
            raise ModelGatewayError("Unsupported chat template")
        return (
            prefix
            + 3 * len(messages)
            + 1
            + sum(
                tokens(m["role"] + "\n" + m["content"], merges, model == "qwen3.5:9b")
                for m in messages
            )
            + tokens("assistant\n", merges)
        )

    return measure


def count(spec, messages, url=None):
    if any("<|" in m["content"] for m in messages):
        raise ModelGatewayError("Reserved control marker")
    return counter(spec, url)(messages)
