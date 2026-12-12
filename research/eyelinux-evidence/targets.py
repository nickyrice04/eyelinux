#!/usr/bin/env python3
"""Check source attribution and print external observations, never a parity score."""
import argparse
import csv
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
UNITS = {
    "tok/s": {"decode", "prefill", "aggregate_decode"},
    "chunks/s": {"stream_rate"},
    "fps": {"fps", "generated_fps"},
    "points": {"score", "single", "multi"},
    "s": {"ttft", "cached_ttft", "first_delta", "time", "export"},
    "min": {"time", "runtime"},
    "GB/s": {"copy", "read", "write", "bandwidth"},
    "MB/s": {"copy", "read", "write"},
    "W": {"power"}, "Wh": {"energy_min", "energy_max"}, "GB": {"peak_memory"}
}


def table(name):
    path = ROOT / name
    with path.open(encoding="utf-8", newline="") as f:
        for line, row in enumerate(csv.DictReader(f), 2):
            if None in row or not all(v and v.strip() == v for v in row.values()):
                raise ValueError(f"{name}:{line}: missing, extra or blank field")
            yield row


def catalog():
    sources = {}
    for s in table("sources.csv"):
        if s["id"] in sources or not s["url"].startswith("https://"):
            raise ValueError(f"Duplicate or unlinked source {s['id']}")
        sources[s["id"]] = s

    rows, used, seen = [], set(), set()
    for r in table("results.csv"):
        key = tuple(v for k, v in r.items() if k != "value")
        v = float(r["value"])
        if key in seen or not (math.isfinite(v) and v > 0):
            raise ValueError(f"Duplicate measurement or invalid value {r}")
        if r["metric"] not in UNITS.get(r["unit"], set()) or r["power"] not in {"AC", "battery", "unknown"}:
            raise ValueError(f"Unexpected metric, unit or power {r}")
        seen.add(key)
        used.add(r["source"])
        s = sources[r["source"]]
        hardware = tuple(s[k] for k in ("chip", "inches", "gpu_cores", "ram_gb"))
        match = "exact" if hardware == ("M5 Max", "16", "40", "128") else "other"
        if s["evidence"] == "transcript":
            minutes, seconds = map(int, r["location"].split(":"))
            if minutes < 0 or not 0 <= seconds < 60:
                raise ValueError("Invalid video timestamp")
            s = dict(s, url=f"{s['url']}&t={minutes * 60 + seconds}s")
        rows.append({"match": match, **r, **s})
    if set(sources) != used or not rows:
        raise ValueError("Empty data or unused sources")
    return rows


def main():
    rows = catalog()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--topic", choices=sorted({r["topic"] for r in rows}))
    parser.add_argument("--all", action="store_true", help="include other and incomplete configurations")
    parser.add_argument("--check", action="store_true", help="validate both tables without printing results")
    parser.add_argument("--csv", action="store_true", help="print full joined CSV")
    options = parser.parse_args()
    if options.check:
        print(f"{len(rows)} observations, {sum(r['match'] == 'exact' for r in rows)} hardware matches,"
              f" {len({r['id'] for r in rows})} sources")
        return
    selected = [r for r in rows if (options.all or r["match"] == "exact")
                and (not options.topic or options.topic == r["topic"])]
    if options.csv:
        writer = csv.DictWriter(sys.stdout, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(selected)
    else:
        for r in selected:
            print("{match:5} {id:9} {software} | {workload} | {metric} {value} {unit} | "
                  "{power}/{mode} | {settings}".format(**r))


if __name__ == "__main__":
    main()
