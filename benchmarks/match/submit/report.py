#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate a complete submission trace and print a JSON summary, without raw samples."""
import argparse
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parent
SIZES = (4096, 262144, 4194304)
MODES = ("many", "final", "batch")
ORDER = ((0, 1, 2), (2, 1, 0), (1, 2, 0), (0, 2, 1), (2, 0, 1), (1, 0, 2))
HOST = ("encode_ns", "submit_ns", "wait_ns", "host_ns", "thread_ns", "write_ns",
        "read_ns", "poison_ns")
GPU = ("gpu_span_ns", "gpu_sum_ns")
BASE = {"type", "bytes", "round", "pos", "mode", "check", *HOST}
HEADER = {"type", "schema", "fixture_sha256", "clock", "backend", "device", "rounds",
          "warmups", "steps", "lanes", "guard_words", "queries", "timestamps",
          "memory_flags", "valid_bits", "ns_per_tick"}


def require(condition, why):
    if not condition:
        raise ValueError(why)


def fixture_hash():
    digest = hashlib.sha256()
    for name in ("step.inc", "harness.h", "chain.metal", "chain.comp"):
        digest.update(name.encode() + b"\0" + (ROOT / name).read_bytes())
    return digest.hexdigest()


@lru_cache(maxsize=1800)
def expected_check(nbytes, trial):
    """Recompute only the oracle fingerprint lanes with independent Python arithmetic."""
    mask = (1 << 32) - 1
    salt = (0x31415927 + (trial + 10) * 0x9E3779B9) & mask
    last = nbytes // 4 - 1

    def value(layer, i):
        if layer == 0:
            return ((i * 0x27D4EB2D) ^ (salt + i // 128)) & mask
        a = value(layer - 1, i)
        b = value(layer - 1, i ^ (1 << (4 + layer)))
        rotate = (b << 11) | (b >> 21)
        v = ((rotate ^ (a + salt + layer - 1)) * 0x85EBCA6B) & mask
        return v ^ (v >> 13)

    check = value(0, 0) ^ value(0, last)
    for step in range(5):
        check = ((check * 0x1000193) ^ value(step + 1, step * 191) ^ value(step + 1, last)) & mask
    return check


def object_pairs(pairs):
    record = dict(pairs)
    require(len(record) == len(pairs), "duplicate JSON field")
    return record


def read_rows(path):
    require(path.is_file() and path.stat().st_size <= 16 * 1024 * 1024, "invalid or oversized trace")
    rows = []
    with path.open("rb") as src:
        for line in src:
            require(len(rows) < 5403 and len(line) <= 2048, "unexpected trace dimensions")
            record = json.loads(line, object_pairs_hook=object_pairs)
            require(type(record) is dict, "expected a JSON object")
            rows.append(record)
    return rows


def validate_meta(m):
    require(set(m) == HEADER and m["type"] == "meta", "invalid metadata")
    for key in ("schema", "rounds", "warmups", "steps", "lanes", "guard_words",
                "valid_bits", "memory_flags"):
        require(type(m[key]) is int and 0 <= m[key] < 2**32, f"invalid {key}")
    require((m["schema"], m["steps"], m["lanes"], m["guard_words"]) == (1, 5, 128, 16),
            "wrong dispatch geometry or schema")
    require(m["fixture_sha256"] == fixture_hash(), "fixture differs from local checkout")
    require(m["clock"] in ("monotonic_raw", "monotonic"), "unknown clock")
    require((m["rounds"], m["warmups"]) in ((6, 1), (600, 12)), "wrong trial count")
    require(type(m["queries"]) is bool and type(m["timestamps"]) is bool, "timestamp flags")
    period = m["ns_per_tick"]
    require(type(period) in (float, int) and math.isfinite(period) and 0 <= period <= 1e9,
            "bad timestamp period")
    api, kind, smoke = m["backend"], m["device"], m["rounds"] == 6
    if api == "metal":
        require(kind == "unified" and m["timestamps"] and not m["queries"] and
                m["valid_bits"] == m["memory_flags"] == period == 0, "Metal metadata")
    elif api in ("vulkan", "vulkan-macos"):
        require(kind in ("software", "apple-integrated") and
                (smoke or (api == "vulkan" and kind == "apple-integrated")),
                "software and translation layers are smoke-only")
        require(m["memory_flags"] & 6 == 6, "mapped storage lacks coherent visibility")
        bits = m["valid_bits"]
        require((bits == 0 and period == 0 and not m["queries"]) or
                (36 <= bits <= 64 and period > 0), "Vulkan timestamp support")
        require(m["queries"] == m["timestamps"], "Vulkan query metadata")
    else:
        require(api == "mock" and kind == "software" and smoke and
                not m["timestamps"] and not m["queries"], "unknown backend")


def validate(rows):
    require(len(rows) >= 3, "truncated trace")
    meta = rows[0]
    validate_meta(meta)
    count = meta["rounds"] * len(SIZES) * len(MODES)
    require(len(rows) == count + 3, "missing or extra rows")
    require(rows[1] == {"type": "drained", "prefixes": list(range(6))} and
            all(type(v) is int for v in rows[1]["prefixes"]), "incomplete prefix drain")
    require(rows[-1] == {"type": "complete", "samples": count, "mismatches": 0} and
            type(rows[-1]["samples"]) is int and type(rows[-1]["mismatches"]) is int,
            "missing or invalid completion")
    cases = {size: {mode: [] for mode in MODES} for size in SIZES}
    idx = 2
    for size in SIZES:
        for trial in range(meta["rounds"]):
            check = expected_check(size, trial)
            for pos, m in enumerate(ORDER[trial % len(ORDER)]):
                r = rows[idx]
                idx += 1
                where = f"row {idx}"
                has_gpu = set(r) == BASE.union(GPU)
                require(set(r) == BASE or has_gpu, f"{where} fields")
                require((not has_gpu or meta["timestamps"]) and (has_gpu or not meta["queries"]),
                        f"{where} timestamp coverage")
                for key in r.keys() - {"type", "mode"}:
                    require(type(r[key]) is int and 0 <= r[key] < 2**64, f"{where} {key}")
                require((r["type"], r["bytes"], r["round"], r["pos"], r["mode"]) ==
                        ("sample", size, trial, pos, MODES[m]), f"{where} schedule")
                require(r["check"] == check, f"{where} wrong oracle fingerprint")
                require(0 < r["host_ns"] and
                        sum(r[key] for key in HOST[:3]) <= r["host_ns"], f"{where} time bounds")
                if has_gpu and r["mode"] == "batch":
                    require(r["gpu_span_ns"] == r["gpu_sum_ns"], f"{where} batch timestamps")
                cases[size][MODES[m]].append(r)
    return meta, cases


def nearest(ordered, percentile):
    return ordered[(percentile * len(ordered) + 99) // 100 - 1]


def quantiles(values, percentiles=(50, 95, 99), scale=1, digits=3):
    values = sorted(values)
    return {f"p{q}": round(nearest(values, q) / scale, digits) for q in percentiles} if values else None


def by_mode(rows):
    fields = {k.replace("_ns", "_us"): quantiles((r[k] for r in rows if k in r), scale=1000)
              for k in (*HOST, *GPU)}
    fields["gpu_samples"] = sum(GPU[0] in r for r in rows)
    fields["host_p50_us_by_position"] = [
        quantiles((r["host_ns"] for r in rows if r["pos"] == pos), (50,), 1000)["p50"]
        for pos in range(3)
    ]
    return fields


def paired(a, b):
    # Same trial salt in each control/candidate pair. One six-round block
    # contains every order to expose speedup variation over the run.
    host = [(x["host_ns"], y["host_ns"]) for x, y in zip(a, b)]
    ratios = [x / y for x, y in host]
    blocks = [nearest(sorted(ratios[i:i + 6]), 50) for i in range(0, len(ratios), 6)]
    return {
        "candidate_wins": sum(x > y for x, y in host),
        "pair_count": len(host),
        "paired_host_speedup": quantiles(ratios, (10, 50, 90), digits=4),
        "six_round_block_speedup": quantiles(blocks, (10, 50, 90), digits=4),
        "paired_host_saved_us": quantiles((x - y for x, y in host), (10, 50, 90), 1000),
    }


def summarize(meta, cases):
    smoke = meta["rounds"] == 6
    result = {
        "meta": meta,
        "verified_samples": meta["rounds"] * 9,
        "verified_prefixes": list(range(6)),
        "kind": "correctness_only" if smoke else
                "vulkan_timestamp_pass" if meta["queries"] else "native_host_pass",
    }
    if smoke:
        return result
    result["sizes_bytes"] = {}
    for size, trial in cases.items():
        metrics = {mode: by_mode(trial[mode]) for mode in MODES}
        if not meta["queries"]:
            metrics["paired"] = {
                f"{a}_to_{b}": paired(trial[a], trial[b])
                for a, b in (("many", "final"), ("many", "batch"), ("final", "batch"))
            }
        result["sizes_bytes"][str(size)] = metrics
    return result


def compare(metal, vulkan):
    for report, backend in ((metal, "metal"), (vulkan, "vulkan")):
        require(report["kind"] == "native_host_pass" and report["meta"]["backend"] == backend,
                "comparison requires native Metal reference and query-free native Vulkan")
    require(metal["meta"]["fixture_sha256"] == vulkan["meta"]["fixture_sha256"], "fixture mismatch")
    ratios = {}
    for size, trial in vulkan["sizes_bytes"].items():
        ref = metal["sizes_bytes"][size]
        ratios[size] = {
            mode: {p: round(value / ref[mode]["host_us"][p], 4)
                   for p, value in trial[mode]["host_us"].items()}
            for mode in MODES
        }
    return ratios


def repeats(reports):
    """Keep variation between runs visible. No pooling of individual samples."""
    require(all(r["kind"] == "native_host_pass" and r["meta"] == reports[0]["meta"]
                for r in reports), "repeats require identical native host metadata")
    result = {"kind": "native_host_repeats", "meta": reports[0]["meta"],
              "runs": len(reports), "verified_samples": sum(r["verified_samples"] for r in reports),
              "sizes_bytes": {}}
    for size in reports[0]["sizes_bytes"]:
        trials = [r["sizes_bytes"][size] for r in reports]
        summary = {}
        for mode in MODES:
            summary[mode] = {}
            for p in ("p50", "p95", "p99"):
                times = [t[mode]["host_us"][p] for t in trials]
                summary[mode][p] = {"host_us": times, "median_us": median(times)}
        summary["candidate_faster_runs"] = {
            f"{a}_to_{b}": {
                p: sum(t[b]["host_us"][p] < t[a]["host_us"][p] for t in trials)
                for p in ("p50", "p95", "p99")
            } for a, b in (("many", "final"), ("many", "batch"), ("final", "batch"))
        }
        result["sizes_bytes"][size] = summary
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, nargs="+", help="one trace or repeated native host traces")
    parser.add_argument("--reference", type=Path, help="optional native Metal trace for a Linux host pass")
    args = parser.parse_args()
    try:
        traces = [p.resolve() for p in args.trace]
        require(len(set(traces)) == len(traces), "duplicate trace path")
        reports = [summarize(*validate(read_rows(path))) for path in traces]
        result = reports[0] if len(reports) == 1 else repeats(reports)
        if args.reference:
            reference = summarize(*validate(read_rows(args.reference)))
            result["vulkan_over_metal_host_time"] = compare(reference, result)
        print(json.dumps(result, allow_nan=False, indent=2))
    except (OSError, ValueError, OverflowError, RecursionError) as exc:
        sys.exit(f"Invalid trace: {exc}")


if __name__ == "__main__":
    main()
