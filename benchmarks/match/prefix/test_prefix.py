#!/usr/bin/env python3
"""CPU-only deterministic reference and invalid-result tests."""

import hashlib
import importlib.util
import io
import json
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location("report", Path(__file__).with_name("report.py"))
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def run(mode="whole", count=1, backend="Metal", start=1000000):
    header = {**report.EXPECTED, "event": "ready", "backend": backend, "mode": mode,
              "groups": count, "commit": "61881b1f7", "ggml_version": "0.18.1", "ggml_commit": "unknown"}
    records = [header]
    modes = report.MODES if mode == "all" else (mode,)
    clock = start
    for name in modes:
        for label in ("start", "end"):
            records.append({"event": label, "mode": name, "groups": count, "monotonic_ns": clock})
            clock += 100000000 * count
        for index in range(count):
            records.append({
                "event": "group", "mode": name, "index": index, "duration_ns": 90000000,
                "first_ns": [10000000, 2000000, 3000000, 4000000],
                "total_ns": [30000000, 16000000, 17000000, 18000000],
                "output_sha256": report.EXPECTED["output_sha256"],
            })
    records.append({"event": "complete", "checked_ids": 20 * len(modes) * count})
    return records


def read(rows):
    return report.read_run(io.StringIO("".join(json.dumps(r) + "\n" for r in rows)))


class PrefixTests(unittest.TestCase):
    def test_regenerate_inputs(self):
        # Independent xorshift32 implementation, without the C++ model runtime.
        state = report.EXPECTED["seed"]
        values = [1]
        while len(values) < 1050 + 29 * 4:
            for bits in (13, -17, 5):
                state ^= (state << bits & 0xffffffff) if bits > 0 else (state >> -bits)
            token = 259 + state % (128256 - 259)
            if token not in values:
                values.append(token)
        expanded = []
        for start in range(1050, len(values), 29):
            expanded.extend(values[:1050] + values[start:start + 29])
        self.assertEqual(len(expanded), 4316)
        self.assertEqual(len(set(expanded)), 1166)
        digest = hashlib.sha256(struct.pack("<4316I", *expanded)).hexdigest()
        self.assertEqual(digest, report.EXPECTED["input_sha256"])

    def test_all_and_metrics(self):
        summary = report.summarize([read(run("all", 8))])
        self.assertEqual(len(summary["strata"]), 1)
        bucket = summary["strata"][0]
        self.assertEqual(bucket["schedule"], "serial")
        self.assertEqual(set(bucket["modes"]), set(report.MODES))
        for values in bucket["modes"].values():
            self.assertEqual(values["checked_ids"], 160)
            self.assertEqual(values["groups"], 8)
            self.assertEqual(values["group_median_ms"], 90)
            self.assertEqual(values["initial_first_token_median_ms"], 10)
            self.assertEqual(values["followup_first_token_median_ms"], 3)
            self.assertEqual(values["after_first_per_token_median_ms"], 3.5)

    def test_separation(self):
        summary = report.summarize([read(run("all")), read(run("whole")), read(run("reuse")),
                                    read(run("whole", 8)), read(run("whole", backend="Vulkan"))])
        self.assertEqual(len(summary["strata"]), 4)
        self.assertEqual(sum(len(r["modes"]) for r in summary["strata"]), 7)

    def test_corruption(self):
        for index, field, value in (
            (0, "seed", 1), (0, "build", 1), (0, "commit", "unknown"), (0, "offloaded", 16),
            (0, "backend", "CPU"), (0, "groups", True), (0, "groups", 9), (0, "flash_attention", 0),
            (0, "input_sha256", "a" * 64), (0, "output_sha256", "b" * 64),
            (0, "fixture_sha256", "c" * 64), (0, "path", "unwanted"), (1, "groups", 2),
            (1, "mode", "split"), (2, "monotonic_ns", 1), (2, "monotonic_ns", 2000000),
            (3, "index", 1), (3, "first_ns", [1, 2, 3]), (3, "first_ns", [True, 1, 2, 3]),
            (3, "first_ns", [float("nan")] * 4), (3, "first_ns", [99000000] * 4),
            (3, "total_ns", [-1] * 4), (3, "duration_ns", 100), (3, "output_sha256", "0" * 64),
            (4, "checked_ids", 19),
        ):
            with self.subTest(field=field, index=index, value=value):
                records = run()
                records[index][field] = value
                with self.assertRaises(ValueError):
                    read(records)

    def test_partial_extra_or_replayed_jobs(self):
        rows = run()
        for invalid in ([], rows[:-1], rows + rows, rows[:3] + rows[4:], rows[::-1]):
            with self.assertRaises(ValueError):
                read(invalid)
        with self.assertRaisesRegex(ValueError, "duplicate job"):
            report.summarize([read(rows), read(rows)])
        with self.assertRaisesRegex(ValueError, "duplicate JSON"):
            report.read_run(io.StringIO('{"event":"ready","event":"ready"}\n'))


if __name__ == "__main__":
    unittest.main()
