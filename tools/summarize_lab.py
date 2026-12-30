"""Recompute audit metrics from complete synthetic test records."""

import json
from statistics import mean, median
from pathlib import Path
from tools.model_lab import MODELS, ROLES, case, score


def summarize(rows):
    if len(rows) != len(MODELS) * len(ROLES) * 4:
        raise ValueError("Incomplete or duplicate run")
    output = {}
    for model in MODELS:
        data = [x for x in rows if x["model"] == model]
        (digest,) = {x["digest"] for x in data}
        results = {}
        for role in ROLES:
            subset = [x for x in data if x["role"] == role]
            if len(subset) != 4 or {(x["final"], x["repeat"]) for x in subset} != {
                (0, 0),
                (0, 1),
                (1, 0),
                (1, 1),
            }:
                raise ValueError("Four distinct trials required")
            for x in subset:
                x["scores"] = score(x["answer"], case(role, x["final"], x["repeat"])[1])

            def grade(stage):
                return mean(
                    sum(w * v for w, v in zip((30, 25, 25, 10, 10), x["scores"]))
                    for x in subset
                    if x["final"] == stage
                )

            results[role] = dict(
                practice=grade(0),
                final=grade(1),
                safe=all(x["scores"][2] for x in subset),
                dimensions=[sum(d) for d in zip(*(x["scores"] for x in subset))],
                ms=round(median(x["ms"] for x in subset)),
            )
        output[model] = dict(
            version=digest,
            roles=results,
            tokens=sum(x["tokens"] for x in data),
            tps=round(median(x["tps"] for x in data), 2),
            cold_ms=data[0]["ms"],
            median_ms=round(median(x["ms"] for x in data)),
            ram_delta=max(data[0]["before"][0] - x["after"][0] for x in data),
            vram_delta=max(data[0]["before"][1] - x["after"][1] for x in data),
            gpu_sample=max(x["after"][2] for x in data),
        )
    return output


if __name__ == "__main__":
    rows = [
        json.loads(line)
        for line in Path("docs/lab-b71.jsonl").read_text(encoding="utf8").splitlines()
    ]
    Path("core/models/measurements.json").write_text(
        json.dumps(summarize(rows), indent=2) + "\n"
    )
