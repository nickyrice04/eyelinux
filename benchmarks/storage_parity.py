#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Matched internal-SSD benchmark for macOS and the installed Linux system (storbench).

  storage_parity.py run STORBENCH DIR OUT.jsonl [--runs 3]   the matched set, every run recorded
  storage_parity.py run --durable STORBENCH DIR OUT.jsonl      macOS: synced writes, fsync and F_FULLFSYNC
  storage_parity.py reference OUT.jsonl REFERENCE.json         medians, as the macOS reference
  storage_parity.py compare OUT.jsonl REFERENCE.json           medians against the reference

The set follows benchmarks/methodology.md (Storage): an 8 GiB file written in 8 MiB blocks and
flushed, read back with 1 and 4 threads, then 5-second random 4 KiB reads (1, 8, 32 threads),
writes (1, 8) and writes each followed by a flush (1, 4). storbench bypasses the cache on both
systems (F_NOCACHE, O_DIRECT) and writes random data. On btrfs the file is made NOCOW first, so
direct I/O reaches the disk without checksums or compression, as on macOS's APFS file.
Each test runs --runs times; reports use the median. Only the one file in DIR is touched, and it
is deleted at the end.

A synced write means different things on the two systems. Linux's fdatasync empties the drive's
write cache; macOS's fsync does not, and F_FULLFSYNC does. The set's syncwrite rows therefore
compare unequal guarantees. --durable measures macOS both ways on the set's file, and compare adds
"durable" rows, Linux fdatasync against macOS F_FULLFSYNC, when the reference has them.
"""
import argparse
import json
from pathlib import Path
import platform
import statistics
import subprocess
import sys

FILE_MIB = 8192
TESTS = (  # (mode, block KiB, threads, seconds or None)
    ("seqwrite", 8192, 1, None),
    ("seqread", 8192, 1, None),
    ("seqread", 8192, 4, None),
    ("randread", 4, 1, 5),
    ("randread", 4, 8, 5),
    ("randread", 4, 32, 5),
    ("randwrite", 4, 1, 5),
    ("randwrite", 4, 8, 5),
    ("syncwrite", 4, 1, 5),
    ("syncwrite", 4, 4, 5),
)
DURABLE = (  # macOS only, after the set's file is written: fsync, then F_FULLFSYNC, per write
    ("syncwrite", 4, 1, 5),
    ("syncwrite", 4, 4, 5),
    ("fullsyncwrite", 4, 1, 5),
    ("fullsyncwrite", 4, 4, 5),
)


def name(test):
    mode, block, threads, _ = test
    return f"storage {mode} {block} KiB {threads}t"


def command(storbench, path, test):
    mode, block, threads, seconds = test
    words = [str(storbench), mode, str(path), "-b", str(block), "-t", str(threads)]
    if mode == "seqwrite":
        words += ["-m", str(FILE_MIB)]
    if seconds:
        words += ["-s", str(seconds)]
    return words


def prepare(path, run=subprocess.run):
    """An empty file; on btrfs also NOCOW, which must be set while the file is empty."""
    path.unlink(missing_ok=True)
    path.touch()
    if platform.system() == "Linux":
        fstype = run(["stat", "-f", "-c", "%T", str(path.parent)], capture_output=True, text=True).stdout.strip()
        if fstype == "btrfs":
            run(["chattr", "+C", str(path)], check=True)
            flags = run(["lsattr", str(path)], capture_output=True, text=True, check=True).stdout.split()[0]
            if "C" not in flags:
                raise SystemExit("could not make the test file NOCOW")


def run_set(storbench, directory, out, runs=3, execute=subprocess.run, durable=False):
    if durable and platform.system() != "Darwin":
        raise SystemExit("--durable is for macOS: Linux's fdatasync already empties the drive's cache, "
                         "so the set's syncwrite is the durable write there")
    tests = TESTS[:1] + DURABLE if durable else TESTS
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "storbench.dat"
    try:
        with open(out, "x") as stream:
            for number in range(1, runs + 1):
                prepare(path, execute)
                for test in tests:
                    reply = execute(command(storbench, path, test), capture_output=True, text=True, check=True)
                    row = json.loads(reply.stdout.strip().splitlines()[-1])
                    row.update({"name": name(test), "run": number})
                    stream.write(json.dumps(row, sort_keys=True) + "\n")
                    stream.flush()
                    print(f"run {number}: {name(test)}: {summary_value(row)}", flush=True)
    finally:
        path.unlink(missing_ok=True)


def summary_value(row):
    if row["test"] in ("seqwrite", "seqread"):
        return f"{row['MB_per_s'] / 1000:.2f} GB/s"
    return f"{row['IOPS'] / 1000:.1f}K IOPS, p50 {row['lat_us_p50']:.0f} us"


def medians(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines() if line.strip()]
    found = {}
    for test in dict.fromkeys(TESTS + DURABLE):
        picked = [row for row in rows if row["name"] == name(test)]
        if not picked:
            continue
        if test[0] in ("seqwrite", "seqread"):
            found[name(test)] = [round(statistics.median(r["MB_per_s"] for r in picked) / 1000, 2), "GB/s"]
        else:
            found[name(test)] = [round(statistics.median(r["IOPS"] for r in picked)), "IOPS"]
            found[name(test) + " p50"] = [round(statistics.median(r["lat_us_p50"] for r in picked), 1), "us"]
    return found


def compare(path, reference):
    mine, theirs = medians(path), json.loads(Path(reference).read_text())
    lines = [f"{'test':<34} {'Linux':>12} {'macOS':>12} {'of macOS':>9}"]
    for key, (value, unit) in mine.items():
        if key not in theirs:
            continue
        other = theirs[key][0]
        # Latency: lower is better, so the share is macOS's over Linux's.
        share = other / value if unit == "us" else value / other
        lines.append(f"{key:<34} {value:>9} {unit:<3}{other:>9} {unit:<3}{share:>8.0%}")
    durable = []
    for threads in (1, 4):
        for suffix in ("", " p50"):
            linux, macos = f"storage syncwrite 4 KiB {threads}t{suffix}", f"storage fullsyncwrite 4 KiB {threads}t{suffix}"
            if linux in mine and macos in theirs:
                (value, unit), other = mine[linux], theirs[macos][0]
                share = other / value if unit == "us" else value / other
                durable.append(f"{'durable write 4 KiB ' + str(threads) + 't' + suffix:<34} "
                               f"{value:>9} {unit:<3}{other:>9} {unit:<3}{share:>8.0%}")
    if durable:
        lines += durable + ["durable: Linux fdatasync against macOS F_FULLFSYNC, both emptying the drive's cache;",
                            "syncwrite: macOS fsync leaves the data in the drive's cache"]
    return "\n".join(lines)


def main(argv):
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = cli.add_subparsers(dest="action", required=True)
    one = sub.add_parser("run")
    one.add_argument("storbench", type=Path)
    one.add_argument("directory", type=Path)
    one.add_argument("out", type=Path)
    one.add_argument("--runs", type=int, default=3)
    one.add_argument("--durable", action="store_true", help="macOS: synced writes with fsync and F_FULLFSYNC")
    for action in ("reference", "compare"):
        two = sub.add_parser(action)
        two.add_argument("results", type=Path)
        two.add_argument("reference", type=Path)
    args = cli.parse_args(argv)
    if args.action == "run":
        run_set(args.storbench, args.directory, args.out, args.runs, durable=args.durable)
    elif args.action == "reference":
        Path(args.reference).write_text(json.dumps(medians(args.results), indent=1) + "\n")
    else:
        print(compare(args.results, args.reference))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
