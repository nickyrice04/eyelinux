#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Time repeated Qwen4 n-gram row gathers on one local, previously verified checkpoint.

The first gather is the first in this process. The system file cache is left alone.
Logical bytes count the returned buffers, including duplicate requests. Neither
logical bytes nor process counters measure disk throughput or table residency.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import statistics
import struct
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checkpoint import MANIFEST, PREFIX, Lexicon, inspect
from codec import TEXT_EOS, ngrams


def positions(folder, table, batch, tokens):
    entry = table[PREFIX + "layer_multipliers"]
    if entry["dtype"] != "I64" or entry["shape"] != [3]:
        raise ValueError("invalid PLE multiplier layout")
    with (folder / entry["file"]).open("rb") as source:
        source.seek(entry["start"])
        multipliers = struct.unpack("<3q", source.read(24))

    # Fixed across Python versions and hosts. Each lane begins a separate sequence.
    indices = []
    for lane in range(batch):
        seed = b"eyelinux-lexbench-v1" + struct.pack("<I", lane)
        stream = hashlib.shake_256(seed).digest(tokens * 4)
        ids = [word % TEXT_EOS for word, in struct.iter_unpack("<I", stream)]
        for row in ngrams(ids, multipliers):
            indices.extend(row)
    return indices


def read_bytes():
    if sys.platform.startswith("linux"):
        try:
            for line in Path("/proc/self/io").read_text().splitlines():
                if line.startswith("read_bytes:"):
                    return int(line.split()[1])
        except (OSError, ValueError, IndexError):
            pass
    return None


def measure(fn, *args):
    # Hashing, reading counters and preparing indices are outside each timed call.
    before = read_bytes()
    a = resource.getrusage(resource.RUSAGE_SELF)
    start = time.perf_counter_ns()
    value = fn(*args)
    elapsed = time.perf_counter_ns() - start
    b = resource.getrusage(resource.RUSAGE_SELF)
    after = read_bytes()
    unit = 1 if sys.platform == "darwin" else 1024
    result = dict(ms=elapsed / 1e6, minor_faults=b.ru_minflt - a.ru_minflt,
                  major_faults=b.ru_majflt - a.ru_majflt,
                  maxrss_bytes=b.ru_maxrss * unit,
                  maxrss_delta_bytes=(b.ru_maxrss - a.ru_maxrss) * unit)
    if before is not None and after is not None:
        result["process_read_bytes"] = after - before
    return value, result


def gather(lex, indices):
    buffers, counters = measure(lex.gather, indices)
    if [len(b) for b in buffers] != [len(indices) * width for width in (128, 8, 8)]:
        raise ValueError("incomplete weight, scale or bias buffer")
    digest = hashlib.sha256()
    for buf in buffers:
        digest.update(buf)
    return digest.hexdigest(), counters


def benchmark(folder, mode, batch, tokens, reps):
    table = inspect(folder)
    indices = positions(folder, table, batch, tokens)
    if len(indices) != batch * tokens * 16:
        raise ValueError("incorrect n-gram index count")
    request = hashlib.sha256(struct.pack(f"<{len(indices)}I", *indices)).hexdigest()
    lex, setup = measure(Lexicon, folder, table, mode)
    try:
        expected, first = gather(lex, indices)
        repeats = []
        for _ in range(reps):
            actual, counters = gather(lex, indices)
            if actual != expected:
                raise ValueError("gathered bytes changed on repeat")
            repeats.append(counters)
    finally:
        lex.close()
    return dict(bench="qwen4-lexicon", revision=MANIFEST["revision"], mode=mode,
                platform=sys.platform, python=sys.version.split()[0], page_bytes=os.sysconf("SC_PAGE_SIZE"),
                batch=batch, tokens_per_lane=tokens, rows=len(indices), logical_bytes=len(indices)*144,
                indices_sha256=request, output_sha256=expected, setup=setup, first=first,
                repeats=repeats, repeat_median_ms=statistics.median(r["ms"] for r in repeats))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--mode", choices=("mmap", "random", "ram", "pread"), default="mmap",
                        help="default mmap. RAM mode copies the entire n-gram table into memory")
    parser.add_argument("--batch", type=int, default=1, help="independent sequences per gather")
    parser.add_argument("--tokens", type=int, default=128, help="tokens per sequence")
    parser.add_argument("--reps", type=int, default=5, help="repeat gathers after the first")
    args = parser.parse_args()
    if not (1 <= args.batch <= 128 and 1 <= args.tokens <= 2048 and args.batch * args.tokens <= 16384
            and 1 <= args.reps <= 100):
        parser.error("use 1–128 lanes of 1–2048 tokens, up to 16384 total, and 1–100 repeats")
    try:
        data = benchmark(args.folder, args.mode, args.batch, args.tokens, args.reps)
    except OSError as exc:
        parser.error(f"checkpoint or storage unavailable (errno {exc.errno})")
    except (ValueError, KeyError, struct.error, MemoryError) as exc:
        parser.error(f"cannot complete verified gather ({type(exc).__name__})")
    print(json.dumps(data, allow_nan=False))


if __name__ == "__main__":
    main()
