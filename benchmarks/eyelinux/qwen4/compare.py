#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare split-last trials, including exact greedy IDs. First JSON line is the environment."""
import argparse
import json
import math
from pathlib import Path
from statistics import median

FIXED = ("model", "revision", "runtime", "mlx_lm", "backend", "mtp")
METRICS = ("first_token_ms", "prefill_incl_first_tps", "decode_aggregate_tps")


def switches(record):
    # Older runs predate these options. Each option may vary between files only.
    flags = tuple(record.get(key, False) for key in ("pad_decode", "native_gather"))
    if any(type(value) is not bool for value in flags):
        raise ValueError("expected boolean optimization settings")
    readers = record.get("prefill_readers", 1)
    if type(readers) is not int or not 1 <= readers <= 8:
        raise ValueError("invalid prefill reader count")
    if readers > 1 and (not flags[1] or record.get("lexical") not in ("mmap", "random")):
        raise ValueError("multiple readers require native mapped rows")
    return (*flags, readers)


def read(path):
    with path.open() as f:
        header = json.loads(next(f))
        records = [json.loads(line) for line in f]
    fixed = tuple(header[k] for k in FIXED)
    settings = switches(header)
    cells, outputs = {}, {}
    if not records:
        raise ValueError("missing measurements")
    for row in records:
        if (tuple(row[k] for k in FIXED) != fixed or row["protocol"] != "split-last"
                or row["lexical"] != header["lexical"]
                or row.get("submit_every", 0) != header.get("submit_every", 0)
                or switches(row) != settings
                or row["matches_first"] is not True):
            raise ValueError("inconsistent protocol or rejected result")
        if any(not math.isfinite(row[k]) or row[k] <= 0 for k in METRICS):
            raise ValueError("invalid timing")
        batch, n, prefix = row["batch"], row["prompt_tokens"], row["cached_tokens"]
        if prefix not in (0, n-1):
            raise ValueError("unexpected prefix")
        key = batch, n, row["tokens_per_lane"], row["input_sha256"]
        digest = row["output_sha256"]
        if outputs.setdefault(key, digest) != digest:
            raise ValueError("token mismatch")
        group = cells.setdefault((batch, n, prefix), {})
        if row["rep"] in group:
            raise ValueError("duplicate run")
        group[row["rep"]] = row
    reps = set(range(len(next(iter(cells.values())))))
    for (batch, n, prefix), group in cells.items():
        if set(group) != reps or (batch, n, n-1-prefix) not in cells:
            raise ValueError("unpaired measurements")
    if len(outputs)*2 != len(cells):
        raise ValueError("inconsistent prompts")
    return (fixed, outputs, reps, set(cells)), [
        dict(batch=b, prompt_tokens=n, cached_tokens=p, **{
            k: median(row[k] for row in group.values()) for k in METRICS})
        for (b, n, p), group in sorted(cells.items())]


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("trials", nargs="+", type=Path)
    args = ap.parse_args()
    reference = None
    summaries = []
    for path in args.trials:
        current, summary = read(path)
        if reference is None:
            reference = current
        if current != reference:
            raise SystemExit("STOP: protocol, repetitions, inputs or generated tokens changed")
        summaries.append(dict(trial=path.name, medians=summary))
    print(json.dumps(summaries))
