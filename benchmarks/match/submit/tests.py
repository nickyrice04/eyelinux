#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""No GPU required. Exercise the harness with a deliberately corruptible CPU backend."""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SOURCE = Path(__file__).resolve().parent
sys.path.insert(0, str(SOURCE))
import offline
import report


def mock(fault=None):
    env = os.environ.copy()
    env.pop("SUBMIT_FAULT", None)
    if fault:
        env["SUBMIT_FAULT"] = fault
    return subprocess.run([str(MOCK), "--smoke"], capture_output=True, env=env, timeout=30)


class SubmissionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        run = mock()
        if run.returncode:
            raise ValueError(run.stderr.decode())
        cls.rows = list(map(json.loads, run.stdout.splitlines()))

    def test_smoke_and_oracle(self):
        meta, cases = report.validate(self.rows)
        result = report.summarize(meta, cases)
        self.assertEqual(result["kind"], "correctness_only")
        self.assertNotIn("sizes_bytes", result)
        self.assertEqual(result["verified_samples"], 54)
        self.assertEqual(report.expected_check(4096, 0), 2003823035)
        self.assertEqual(report.expected_check(4194304, 5), 2080521419)
        for group in cases.values():
            for trace in group.values():
                self.assertEqual(sorted(r["pos"] for r in trace), [0, 0, 1, 1, 2, 2])

    def test_mock_catches_stale_and_corrupt_writes(self):
        for fault in ("prefix", "input", "guard", "stage", "output"):
            with self.subTest(fault=fault):
                run = mock(fault)
                self.assertEqual(run.returncode, 2)
                self.assertIn(b"differs", run.stderr)
                self.assertNotIn(b'"type":"complete"', run.stdout)

    def test_invalid_records(self):
        for idx, change in (
            (0, {"fixture_sha256": "a" * 64}), (0, {"clock": "unknown"}),
            (0, {"backend": "vulkan", "memory_flags": 2}), (0, {"ns_per_tick": float("nan")}),
            (1, {"prefixes": [0, 5]}), (2, {"check": 0}), (3, {"mode": "batch"}),
            (2, {"round": 1}), (2, {"host_ns": 1}), (2, {"submit_ns": -1}),
            (2, {"wait_ns": True}), (2, {"gpu_span_ns": 42}), (2, {"extra": 42}),
            (-1, {"mismatches": 1}), (-1, {"mismatches": False}), (-1, {"samples": 42}),
        ):
            with self.subTest(change=change):
                rows = copy.deepcopy(self.rows)
                rows[idx].update(change)
                with self.assertRaises(ValueError):
                    report.validate(rows)
        for damage in (self.rows[1:], self.rows[:-1], self.rows[:4] + self.rows[5:], self.rows * 2):
            with self.assertRaises(ValueError):
                report.validate(damage)
        with self.assertRaisesRegex(ValueError, "duplicate"):
            report.object_pairs([("a", 1), ("a", 2)])

    def test_gpu_coverage(self):
        rows = copy.deepcopy(self.rows)
        rows[0].update(backend="vulkan", queries=True, timestamps=True,
                       memory_flags=15, valid_bits=64, ns_per_tick=1.0)
        for r in rows[2:-1]:
            r.update(gpu_span_ns=10, gpu_sum_ns=10)
        report.validate(rows)
        rows[4]["gpu_span_ns"] = 7  # batch is one command buffer
        with self.assertRaisesRegex(ValueError, "batch"):
            report.validate(rows)
        del rows[4]["gpu_span_ns"], rows[4]["gpu_sum_ns"]
        with self.assertRaisesRegex(ValueError, "coverage"):
            report.validate(rows)
        rows[0].update(backend="metal", queries=False, device="unified",
                       valid_bits=0, memory_flags=0, ns_per_tick=0)
        report.validate(rows)  # automatic Metal timestamps may be absent

    def test_quantiles_and_paired(self):
        self.assertEqual(report.quantiles(range(1, 101)), {"p50": 50, "p95": 95, "p99": 99})
        self.assertEqual(report.quantiles(range(1, 7))["p50"], 3)
        self.assertIsNone(report.quantiles([]))
        gain = report.paired([{"host_ns": 15000}] * 6, [{"host_ns": 5000}] * 6)
        self.assertEqual(gain["candidate_wins"], 6)
        self.assertEqual(gain["six_round_block_speedup"]["p50"], 3)
        self.assertEqual(gain["paired_host_saved_us"]["p50"], 10)

    def test_complete_trace_shape(self):
        # A parser fixture built from the CPU mock. No measured results are saved.
        rows = [dict(self.rows[0], backend="metal", device="unified", timestamps=True,
                     rounds=600, warmups=12), self.rows[1]]
        for index, size in enumerate(report.SIZES):
            for trial in range(600):
                for pos in range(3):
                    template = self.rows[2 + index * 18 + (trial % 6) * 3 + pos]
                    rows.append(dict(template, round=trial, check=report.expected_check(size, trial),
                                     gpu_span_ns=2, gpu_sum_ns=2))
        rows.append(dict(self.rows[-1], samples=5400))
        with tempfile.TemporaryDirectory(dir=MOCK.parent) as scratch:
            path = Path(scratch) / "parser-test.jsonl"
            path.write_text("".join(json.dumps(r) + "\n" for r in rows))
            result = report.summarize(*report.validate(report.read_rows(path)))
            self.assertEqual(result["verified_samples"], 5400)
            self.assertEqual(result["sizes_bytes"]["4194304"]["final"]["gpu_samples"], 600)
        rows[-2]["check"] ^= 1
        with self.assertRaisesRegex(ValueError, "fingerprint"):
            report.validate(rows)

    def test_comparison_guards(self):
        meta, cases = report.validate(self.rows)
        # Simulate validated per-mode groups solely to exercise summary math.
        host = dict(meta, backend="metal", device="unified", rounds=600, warmups=12)
        metal = report.summarize(host, cases)
        vk = report.summarize(dict(host, backend="vulkan"), cases)
        comparison = report.compare(metal, vk)
        self.assertEqual(comparison["4096"]["batch"]["p95"], 1)
        repeat = copy.deepcopy(metal)
        repeat["sizes_bytes"]["4096"]["final"]["host_us"]["p50"] = 0.001
        groups = report.repeats([metal, repeat])["sizes_bytes"]["4096"]
        self.assertEqual(groups["candidate_faster_runs"]["many_to_final"]["p50"], 1)
        self.assertEqual(groups["final"]["p50"]["host_us"], [0.004, 0.001])
        with self.assertRaises(ValueError):
            report.repeats([metal, vk])
        for unsafe in (report.summarize(meta, cases), metal, dict(vk, kind="vulkan_timestamp_pass")):
            with self.assertRaises(ValueError):
                report.compare(metal, unsafe)

    def test_offline_pins(self):
        for source in ("step.inc", "chain.comp"):
            self.assertGreater(len(offline.checked(SOURCE / source)), 0)
        with tempfile.TemporaryDirectory(dir=MOCK.parent) as scratch:
            path = Path(scratch)
            (path / "chain.spv").write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "wrong hash"):
                offline.stage(SOURCE, path, path)
            (path / "step.inc").symlink_to(SOURCE / "step.inc")
            with self.assertRaises(OSError):
                offline.checked(path / "step.inc")


if __name__ == "__main__":
    MOCK = Path(sys.argv.pop(1)).resolve()
    unittest.main()
