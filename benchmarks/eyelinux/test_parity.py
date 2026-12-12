# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import tempfile
import unittest

from parity import REFERENCE, compare, read


class Parity(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.control = json.loads((REFERENCE / "native.json").read_text())
        self.gl = [dict(renderer="Apple fixture", private="never copy")]
        for test in ("draw_calls", "tex_upload", "alu", "readback", "fill_blend"):
            mac, unit = self.control["gl " + test]
            self.gl.append(dict(bench="glbench", test=test, value=mac, unit=unit, size="2592x1458"))
        self.write("gpu-gl", self.gl)

    def write(self, name, rows):
        (self.folder / (name + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in rows))

    def test_controls_and_inverted_latency(self):
        self.write("cpu", [dict(bench="cpu", kernel="fma", qos="none", threads=t, reps=5,
                                aggregate_median=2*self.control[f"cpu fma {t}t"][0], unit="GFLOP/s")
                           for t in (1, 6, 12, 18)])
        self.write("mem", [dict(bench="mem", test="stream_"+k, threads=18, array_MiB=1024,
                                reps=9, median=self.control["mem stream_"+k+" 18t"][0], unit="GB/s")
                           for k in ("add", "scale", "triad", "copy")])
        self.write("vkcompute", read(REFERENCE / "vkcompute.jsonl"))
        routed = read(REFERENCE / "routed.jsonl")
        routed[1]["median_us"] *= 2
        self.write("routed", routed)
        report = compare(self.folder)
        self.assertEqual(report["skipped"], [])
        self.assertEqual(len(report["metrics"]), 20)
        self.assertEqual(report["metrics"]["cpu fma 18t"]["linux_speed_vs_mac"], 2)
        self.assertEqual(report["slowest_relative"], "vk routed 4b 1 lanes")
        self.assertEqual(report["metrics"][report["slowest_relative"]]["linux_speed_vs_mac"], 0.5)
        self.assertNotIn("never copy", json.dumps(report))
        self.assertNotIn("power idle", json.dumps(report))

    def test_skips_partial_invalid(self):
        self.assertEqual(compare(self.folder)["skipped"], ["cpu-memory", "vulkan"])
        self.write("routed", read(REFERENCE / "routed.jsonl"))
        with self.assertRaises(FileNotFoundError):
            compare(self.folder)
        self.write("vkcompute", read(REFERENCE / "vkcompute.jsonl"))
        rows = read(REFERENCE / "routed.jsonl")
        for change in (dict(k=1024), dict(correct=False), dict(median_us=0),
                       dict(median_us=float("nan")), dict(bits=8)):
            self.write("routed", [rows[0], dict(rows[1], **change), *rows[2:]])
            with self.assertRaises(ValueError):
                compare(self.folder)

    def test_gl_controls(self):
        for change in (dict(size="800x600"), dict(unit="us"), dict(value=-1)):
            self.write("gpu-gl", [self.gl[0], dict(self.gl[1], **change), *self.gl[2:]])
            with self.assertRaises(ValueError):
                compare(self.folder)

    def test_matrix_header_pair(self):
        for ext, feature in [(True, True), (True, False), (False, False)]:
            header = dict(bench="matrix-info", extension=ext, feature=feature)
            for name in ("vkcompute", "routed"):
                self.write(name, [header, *read(REFERENCE / (name + ".jsonl"))])
            self.assertEqual(len(compare(self.folder)["metrics"]), 12)

    def test_reject_bad_matrix_headers(self):
        ok = dict(bench="matrix-info", extension=True, feature=True)
        self.write("vkcompute", [ok, *read(REFERENCE / "vkcompute.jsonl")])
        rows = read(REFERENCE / "routed.jsonl")
        for bad in (rows, [ok], [ok, ok, *rows], [rows[0], ok, *rows[1:]],
                    *([dict(ok, **change), *rows] for change in (
                        dict(feature=False), dict(extension=False), dict(extension=1),
                        dict(feature=1), dict(extra=True)))):
            self.write("routed", bad)
            with self.assertRaises(ValueError):
                compare(self.folder)
