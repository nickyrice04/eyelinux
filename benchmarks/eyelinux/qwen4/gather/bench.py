#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare Qwen4 gather paths on identical rows. Existing mappings may have warm pages."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import resource
import statistics
import sys
import sysconfig
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from checkpoint import inspect, Lexicon
from lexbench import positions


def synthetic():
    # Retain all shard transitions and nonzero field offsets on a small, synthetic table.
    rows = 128
    obj = Lexicon.__new__(Lexicon)
    obj.mode, obj.maps, obj.parts = "mmap", {}, []
    obj.rows_per_shard, obj.handle = rows, None
    for i in range(128):
        fields = []
        for j, width in enumerate((128, 8, 8)):
            content = hashlib.shake_256(bytes([i, j])).digest(width * rows + 5)
            fields.append((content, 5, width))
        obj.parts.append(fields)
    return obj, rows


def checks(fast):
    lex, rows = synthetic()
    h = fast.bind(lex.parts, rows)
    ids = [0, rows-1, rows, 128*rows-1, rows, 0]
    got = fast.gather(h, ids)
    for i, plane in enumerate(got):
        expected = bytearray()
        for index in ids:
            data, start, width = lex.parts[index // rows][i]
            offset = start + index % rows * width
            expected.extend(data[offset:offset+width])
        if expected != plane or not isinstance(plane, bytearray):
            raise ValueError("shard boundary or order mismatch")
    if fast.gather(h, []) != [b"", b"", b""]:
        raise ValueError("invalid empty result")
    def reject(fn, *args):
        try:
            fn(*args)
        except (ValueError, TypeError, OverflowError, BufferError):
            return
        raise ValueError("invalid input accepted")
    for item in (-1, rows*128, True, 2**80, "0"):
        reject(fast.gather, h, [0, item])
        reject(fast.parallel, h, ids + [item], 4)
    for width in (0, 9, True, 2**80, -1, "2", 1.5):
        reject(fast.parallel, h, ids, width)
    reject(fast.parallel, h, tuple(ids), 2)
    shuffled = [(1237*i+5) % (128*rows) for i in range(4099)]
    for selected in ([], ids[:1], ids, ids*3+[0], shuffled):
        want = lex.gather(selected)
        for width in (1, 2, 3, 4, 7, 8):
            if fast.parallel(h, selected, width) != want:
                raise ValueError("parallel shard boundary or order mismatch")
    reject(fast.bind, lex.parts[:-1], rows)
    reject(fast.bind, lex.parts, 0)
    reject(fast.bind, lex.parts, rows+1)
    for bad in [(b"", -1, 8), (b"", 0, 9), (bytearray(8192), 0, 8)]:
        lex.parts[-1][-1] = bad
        reject(fast.bind, lex.parts, rows)


def compare(fast, lex, ids, rows, reps, readers=1):
    start = time.perf_counter_ns()
    handle = fast.bind(lex.parts, rows)
    bind_us = (time.perf_counter_ns() - start) / 1000
    def control():
        return lex.gather(ids)
    def native():
        return fast.gather(handle, ids) if readers == 1 else fast.parallel(handle, ids, readers)
    try:
        before = resource.getrusage(resource.RUSAGE_SELF)
        start = time.perf_counter_ns()
        baseline = control()
        first_us = (time.perf_counter_ns() - start) / 1000
        after = resource.getrusage(resource.RUSAGE_SELF)
        if native() != baseline:
            raise ValueError("warmup disagrees")
        times = {"python": [], "native": []}
        for rep in range(reps):
            for key in (("native", "python") if rep % 2 else ("python", "native")):
                start = time.perf_counter_ns()
                result = control() if key == "python" else native()
                elapsed = time.perf_counter_ns() - start
                if result != baseline:
                    raise ValueError("gather mismatch")
                times[key].append(elapsed / 1000)
                del result
        medians = {k: statistics.median(t) for k, t in times.items()}
        return dict(bind_us=bind_us, first_python_us=first_us,
                    first_minor_faults=after.ru_minflt-before.ru_minflt,
                    first_major_faults=after.ru_majflt-before.ru_majflt,
                    median_us=medians, samples_us=times,
                    output_sha256=hashlib.sha256(b"".join(baseline)).hexdigest(),
                    speedup=medians["python"] / medians["native"])
    finally:
        del handle


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("build_dir", type=Path)
    p.add_argument("--model", type=Path, help="local verified oQ8e directory, otherwise synthetic")
    p.add_argument("--tokens", type=int, default=128)
    p.add_argument("--batch", type=int, default=1)
    p.add_argument("--reps", type=int, default=20)
    p.add_argument("--readers", type=int, choices=range(1, 9), default=1,
                   help="native workers, including the caller, on already accessed rows")
    p.add_argument("--hint", choices=("default", "random"), default="default")
    args = p.parse_args()
    if not 1 <= args.tokens <= 2048 or not 1 <= args.batch <= 16 or not 1 <= args.reps <= 100:
        p.error("need 1..2048 tokens, 1..16 lanes, 1..100 repetitions")
    if not args.model and args.hint != "default":
        p.error("advice requires file-backed mappings")
    root = args.build_dir.resolve(strict=True)
    if args.model and root.is_relative_to(args.model.resolve()):
        p.error("build outside the model directory")
    extension = root / ("eye_gather" + sysconfig.get_config_var("EXT_SUFFIX"))
    if extension.is_symlink() or not extension.is_file():
        p.error("expected the locally built extension")
    spec = importlib.util.spec_from_file_location("eye_gather", extension)
    fast = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fast)
    checks(fast)
    if args.model:
        table = inspect(args.model)
        ids = positions(args.model, table, args.batch, args.tokens)
        mode = "random" if args.hint == "random" else "mmap"
        lex, rows = Lexicon(args.model, table, mode), Lexicon.rows_per_shard
    else:
        lex, rows = synthetic()
        ids = [(i*8867 + 53) % (128*rows) for i in range(args.tokens * args.batch * 16)]
    try:
        report = compare(fast, lex, ids, rows, args.reps, args.readers)
    finally:
        lex.close()
    print(json.dumps(dict(bench="gather", dataset="oq8e" if args.model else "synthetic",
                          platform=platform.system(), release=platform.release(), python=platform.python_version(),
                          tokens=args.tokens, batch=args.batch, hint=args.hint, rows=len(ids), readers=args.readers,
                          logical_bytes=len(ids)*144, **report), allow_nan=False))


if __name__ == "__main__":
    main()
