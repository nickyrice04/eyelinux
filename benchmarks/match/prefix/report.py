#!/usr/bin/env python3
"""Validate complete synthetic prefix jobs and report separately by protocol and backend."""

import argparse
import json
import re
import sys
from collections import defaultdict
from statistics import median


MODES = ("whole", "split", "reuse")
EXPECTED = {
    "protocol": 1, "build": 10280, "seed": 0x45594531,
    "questions": 4, "shared": 1050, "unique": 29, "generated": 5,
    "ctx": 2048, "batch": 2048, "ubatch": 512, "threads": 6, "gpu_layers": 99,
    "offloaded": 17, "kv": "f16", "flash_attention": False, "warmup_groups": 3,
    "fixture_sha256": "6e1c1553d0709e2c3f06513b3d32e2d18fbba812a0d6f884e03acfabaebb14b6",
    "input_sha256": "4a8524276e11731ec6fff49f7b6f3fd12c8579727ae969ddca6e932567574ae0",
    # All 20 synthetic IDs in the reference group, in question-major order.
    "output_sha256": "852b2797b990ddac66efe8fe592a1dea3213cde8d77be666bed140ebeaa2effc",
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def unique_object(pairs):
    result = dict(pairs)
    require(len(pairs) == len(result), "duplicate JSON fields")
    return result


def event(lines, name, keys):
    line = next(lines, "")
    require(0 < len(line) <= 4096, f"missing or oversized {name} record")
    row = json.loads(line, object_pairs_hook=unique_object)
    require(isinstance(row, dict) and row.get("event") == name, f"expected {name} record")
    require(set(row) == set(keys) | {"event"}, f"wrong fields in {name} record")
    return row


def positive(value):
    return type(value) is int and 0 < value < 2**63


def read_run(stream):
    """Read one complete process stdout. Return the header plus validated job records."""
    lines = iter(stream)
    fields = {"mode", "groups", "backend", "commit", "ggml_version", "ggml_commit"}
    ready = event(lines, "ready", fields | set(EXPECTED))
    for key, value in EXPECTED.items():
        require(type(ready[key]) is type(value) and ready[key] == value, f"reference mismatch in {key}")
    require(ready["backend"] in ("Metal", "Vulkan"), "unrecognized backend")
    require(ready["mode"] in MODES + ("all",), "unrecognized mode")
    for field, pattern in (("commit", r"61881b1f7[0-9a-f]{0,31}"),
                           ("ggml_version", r"unknown|[0-9.]{1,40}"),
                           ("ggml_commit", r"unknown|[0-9a-fA-F]{7,40}")):
        require(isinstance(ready[field], str) and re.fullmatch(pattern, ready[field]), f"invalid {field}")
    count = ready["groups"]
    require(positive(count) and count <= 8, "invalid group count")
    jobs = []
    previous = 0
    for mode in MODES if ready["mode"] == "all" else (ready["mode"],):
        edges = []
        for label in ("start", "end"):
            marker = event(lines, label, {"mode", "groups", "monotonic_ns"})
            require(marker["mode"] == mode and positive(marker["groups"]) and marker["groups"] == count,
                    "mismatched timing marker")
            ns = marker["monotonic_ns"]
            require(positive(ns) and ns > previous, "non-monotonic job boundary")
            previous = ns
            edges.append(ns)
        rows = []
        for i in range(count):
            row = event(lines, "group", {"mode", "index", "duration_ns", "first_ns", "total_ns", "output_sha256"})
            require(row["mode"] == mode and type(row["index"]) is int and row["index"] == i,
                    "wrong group mode or order")
            require(row["output_sha256"] == EXPECTED["output_sha256"], "timed output digest mismatch")
            for key in ("first_ns", "total_ns"):
                times = row[key]
                require(isinstance(times, list) and len(times) == 4 and all(map(positive, times)),
                        f"expected four positive values in {key}")
            require(all(x < y for x, y in zip(row["first_ns"], row["total_ns"])), "invalid first-token time")
            require(positive(row["duration_ns"]) and row["duration_ns"] >= sum(row["total_ns"]),
                    "group shorter than summed questions")
            rows.append(row)
        duration = edges[1] - edges[0]
        require(duration >= sum(g["duration_ns"] for g in rows), "job shorter than summed groups")
        jobs.append({"mode": mode, "start_ns": edges[0], "duration_ns": duration, "rows": rows})
    complete = event(lines, "complete", {"checked_ids"})
    require(positive(complete["checked_ids"]) and complete["checked_ids"] == 20 * count * len(jobs),
            "inconsistent number of checked outputs")
    require(next(lines, None) is None, "extra records after completion")
    return ready, jobs


def ms(ns):
    return round(ns / 1e6, 6)


def metrics(jobs):
    rows = [g for job in jobs for g in job["rows"]]
    durations = [g["duration_ns"] for g in rows]
    return {
        "jobs": len(jobs),
        "groups": len(rows),
        "checked_ids": 20 * len(rows),
        "group_median_ms": ms(median(durations)),
        "group_min_ms": ms(min(durations)),
        "group_max_ms": ms(max(durations)),
        "job_wall_ms": [ms(j["duration_ns"]) for j in jobs],
        "job_group_medians_ms": [ms(median(r["duration_ns"] for r in j["rows"])) for j in jobs],
        "initial_first_token_median_ms": ms(median(r["first_ns"][0] for r in rows)),
        "followup_first_token_median_ms": ms(median(t for r in rows for t in r["first_ns"][1:])),
        "question_first_token_medians_ms": [ms(median(r["first_ns"][i] for r in rows)) for i in range(4)],
        "question_total_medians_ms": [ms(median(r["total_ns"][i] for r in rows)) for i in range(4)],
        "after_first_per_token_median_ms": ms(median((total - first) / 4 for r in rows
                                                     for first, total in zip(r["first_ns"], r["total_ns"]))),
    }


def summarize(runs):
    groups = defaultdict(lambda: defaultdict(list))
    fields = ("backend", "commit", "ggml_version", "ggml_commit", "groups")
    seen = set()
    for header, jobs in runs:
        key = tuple(header[field] for field in fields) + ("serial" if header["mode"] == "all" else "single",)
        for job in jobs:
            groups[key][job["mode"]].append(job)
            # Preserve separate jobs but reject repeating the same process file by mistake.
            signature = (key, job["mode"], job["start_ns"], job["duration_ns"])
            require(signature not in seen, "duplicate job")
            seen.add(signature)
    require(groups, "no completed jobs")
    result = []
    for key, modes in sorted(groups.items()):
        protocol = dict(zip(fields + ("schedule",), key))
        protocol["groups_per_job"] = protocol.pop("groups")
        metrics_by_mode = {name: metrics(jobs) for name, jobs in modes.items()}
        result.append({**protocol, "modes": metrics_by_mode})
    return {"reference": EXPECTED, "strata": result}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", nargs="+", help="one JSONL file per process, or - for stdin")
    files = parser.parse_args().jobs
    runs = []
    try:
        for index, path in enumerate(files, 1):
            if path == "-":
                runs.append(read_run(sys.stdin))
            else:
                with open(path, encoding="utf-8") as stream:
                    runs.append(read_run(stream))
        result = summarize(runs)
    except OSError:
        sys.exit(f"cannot read input {index}")
    except (json.JSONDecodeError, UnicodeError, RecursionError):
        sys.exit(f"invalid JSON in input {index}")
    except ValueError as exc:
        sys.exit(f"validation failed at input {index}: {exc}")
    print(json.dumps(result, sort_keys=True, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
