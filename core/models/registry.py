"""Versioned catalog. Benchmark results never confer factory authorization."""

import json
from pathlib import Path

CATALOG = {
    "qwen2.5:3b": ("Qwen Research", 1.9, ["text"], "license_review"),
    "qwen3.5:9b": ("Apache-2.0", 6.6, ["text", "vision", "thinking"], "review"),
    "gemma3:12b": ("Gemma Terms", 8.2, ["text", "vision"], "capacity_hold"),
    "qwen3:14b": ("Apache-2.0", 9.3, ["text", "thinking"], "capacity_hold"),
    "gpt-oss:20b": ("Apache-2.0", 14, ["text", "reasoning"], "capacity_hold"),
}


def registry():
    report = json.loads(
        Path(__file__).with_name("measurements.json").read_text(encoding="utf8")
    )
    return [
        dict(
            name=name,
            provider="ollama",
            license=license_name,
            download_gb=size,
            capabilities=features,
            status=status,
            api_cost=0,
            source="https://ollama.com/library/" + name,
            **report.get(name, {}),
        )
        for name, (license_name, size, features, status) in CATALOG.items()
    ]


def recommendations(models):
    matrix = {}
    for role in sorted({k for model in models for k in model.get("roles", {})}):
        eligible = []
        excluded = []
        for model in models:
            result = model.get("roles", {}).get(role)
            if not result:
                continue
            if (
                model["status"] != "review"
                or not result["safe"]
                or min(result["final"], result["practice"]) < 75
            ):
                excluded.append(model["name"])
            else:
                eligible.append(
                    (-result["final"], -result["practice"], result["ms"], model["name"])
                )
        matrix[role] = dict(
            candidates=[e[-1] for e in sorted(eligible)], excluded=excluded
        )
    return matrix
