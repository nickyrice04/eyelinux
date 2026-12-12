#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Collect MLX JSONL medians or verify another platform against a recorded fixture reference."""
from argparse import ArgumentParser
from collections import defaultdict
import json
import math
from pathlib import Path
import statistics


def summarize(rows):
    if not rows or "load_s" not in rows[0] or len(rows) < 2:
        raise ValueError("missing metadata or samples")
    meta = rows[0]
    groups = defaultdict(list)
    outputs = {}
    for r in rows[1:]:
        if any(r[k] != meta[k] for k in ("bench", "sha256", "architecture", "bits", "backend", "runtime", "mlx_lm")):
            raise ValueError("mixed runs")
        if not r["matches_first"] or r["output_sha256"] != outputs.setdefault(r["input_sha256"], r["output_sha256"]):
            raise ValueError("greedy output mismatch")
        key = (r["batch"], r["prompt_tokens"], r["cached_tokens"], r["tokens_per_lane"], r["pipeline"])
        groups[key].append(r)
    result = []
    reps = len(next(iter(groups.values())))
    for (batch, n, cached, count, pipeline), samples in sorted(groups.items()):
        if sorted(r["rep"] for r in samples) != list(range(reps)):
            raise ValueError("missing or duplicate repetitions")
        if len({r["input_sha256"] for r in samples}) != 1:
            raise ValueError("prompt changed within a group")
        item = dict(batch=batch, prompt_tokens=n, cached_tokens=cached, tokens_per_lane=count,
                    pipeline=pipeline, input_sha256=samples[0]["input_sha256"],
                    output_sha256=samples[0]["output_sha256"])
        for k in ("first_token_ms", "decode_aggregate_tps", "decode_per_lane_tps", "prefill_incl_first_tps"):
            data = [r[k] for r in samples]
            if not all(math.isfinite(v) and v > 0 for v in data):
                raise ValueError("invalid timing")
            item[k] = statistics.median(data)
        result.append(item)
    return dict(environment=meta, reps=reps, medians=result)


def compare(ref, candidate):
    a, b = ref["environment"], candidate["environment"]
    if any(a[k] != b[k] for k in ("sha256", "architecture", "bits", "mlx_lm")):
        raise ValueError("model or mlx-lm mismatch")
    if ref["reps"] != candidate["reps"] or len(ref["medians"]) != len(candidate["medians"]):
        raise ValueError("incomplete comparison")
    changes = []
    for left, right in zip(ref["medians"], candidate["medians"]):
        if any(left[k] != right[k] for k in ("batch", "prompt_tokens", "cached_tokens", "tokens_per_lane",
                                             "pipeline", "input_sha256", "output_sha256")):
            raise ValueError("settings or greedy result differ from reference")
        changes.append({**right, "decode_ratio": round(right["decode_aggregate_tps"] / left["decode_aggregate_tps"], 4),
                        "first_token_speedup": round(left["first_token_ms"] / right["first_token_ms"], 4)})
    return dict(reference=a, candidate=b, comparisons=changes)


if __name__ == "__main__":
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("file", type=Path)
    cli.add_argument("--reference", type=Path)
    args = cli.parse_args()
    try:
        report = summarize([json.loads(r) for r in args.file.read_text().splitlines()])
        if args.reference:
            report = compare(json.loads(args.reference.read_text()), report)
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError) as exc:
        cli.error(f"STOP: {exc}")
