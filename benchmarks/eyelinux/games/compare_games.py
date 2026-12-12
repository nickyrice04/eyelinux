#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare matched recorded game runs offline. No game, GPU or sensor access."""
import argparse
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from energy import integrate

LABELS = {"game", "game_version", "scenario", "preset", "rt", "scaling", "framegen",
          "sync_and_cap", "power_mode", "meter", "frame_source"}
MATCH = LABELS | {"resolution", "power_source", "brightness_nits"}
STACK = {"os_version", "driver_version", "runtime_version"}
FIELDS = MATCH | STACK | {"frame_ms", "power_samples"}


def positive(x):
    return type(x) in (int, float) and math.isfinite(x) and x > 0


def validate(run):
    if not isinstance(run, dict) or set(run) != FIELDS:
        raise ValueError("expected exactly the fields in README.md")
    for k in LABELS | STACK:
        if not isinstance(run[k], str) or run[k].strip().lower() in ("", "unknown", "?"):
            raise ValueError(f"provide {k}")
    size = run["resolution"]
    if not (isinstance(size, list) and len(size) == 2 and all(type(n) is int and n > 0 for n in size)):
        raise ValueError("expected [width, height]")
    if run["power_source"] not in ("AC", "battery") or not positive(run["brightness_nits"]):
        raise ValueError("check power source and measured brightness")
    frames = run["frame_ms"]
    if not isinstance(frames, list) or len(frames) < 100 or not all(map(positive, frames)):
        raise ValueError("need at least 100 valid frame intervals in milliseconds")
    samples = run["power_samples"]
    if not isinstance(samples, list) or not all(
        isinstance(p, list) and len(p) == 2 and type(p[0]) in (int, float)
        and math.isfinite(p[0]) and positive(p[1]) for p in samples
    ):
        raise ValueError("expected [elapsed_seconds, system_watts] pairs")


def summarize(run):
    frames = sorted(run["frame_ms"])
    count = len(frames)
    seconds = math.fsum(frames) / 1000
    power = integrate(run["power_samples"], seconds, count)
    slow = math.ceil(count / 100)
    return dict(stack={k: run[k] for k in sorted(STACK)}, frames=count, seconds=seconds,
                fps=count / seconds, p95_ms=frames[math.ceil(count * .95) - 1],
                p99_ms=frames[math.ceil(count * .99) - 1],
                low_1pct_fps=1000 * slow / math.fsum(frames[-slow:]),
                total_W=power["total_W"], J_per_frame=power["J_per_output_token"])


def compare(a, b):
    validate(a)
    validate(b)
    different = sorted(k for k in MATCH if a[k] != b[k])
    if different:
        raise ValueError("unmatched settings " + ", ".join(different))
    left, right = summarize(a), summarize(b)
    if abs(left["seconds"] - right["seconds"]) > .03 * min(left["seconds"], right["seconds"]):
        raise ValueError("capture durations differ by more than 3%")
    metrics = ("fps", "p95_ms", "p99_ms", "low_1pct_fps", "total_W", "J_per_frame")
    if any(left[k] <= 0 or right[k] <= 0 for k in metrics):
        raise ValueError("unusable measurement")
    return dict(settings={k: a[k] for k in sorted(MATCH)}, reference=left, candidate=right,
                candidate_over_reference={k: right[k] / left[k] for k in metrics})


def unique(items):
    obj = dict(items)
    if len(obj) != len(items):
        raise ValueError("duplicate JSON keys")
    return obj


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("reference", type=Path)
    cli.add_argument("candidate", type=Path)
    args = cli.parse_args()
    try:
        runs = [json.loads(p.read_text(), object_pairs_hook=unique) for p in (args.reference, args.candidate)]
        print(json.dumps(compare(*runs), allow_nan=False, indent=2))
    except (ValueError, OSError, OverflowError) as exc:
        cli.error(str(exc))
