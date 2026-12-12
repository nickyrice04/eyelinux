# SPDX-License-Identifier: MIT
"""Prefix ownership, branch isolation and exact BPE boundaries, without an MLX dependency."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from branch import MANIFEST, Prefix, digest, fixture, prepare


class Codec:
    @staticmethod
    def chat(text):
        return [1, *text.replace("z\n", "!").encode(), 2]


class BranchTests(unittest.TestCase):
    def setUp(self):
        self.net = SimpleNamespace(budget=9)
        self.prefix = Prefix(self.net, (1, 2), (("gdn", (3, 4)), ("kv", (5, 6)), ("ple", 7)))

    def test_continuations_do_not_alias(self):
        self.prefix.restore(self.net, [1, 2, 8], 2)
        self.net.history[0].append(8)
        self.net.cache.clear()
        self.prefix.restore(self.net, [1, 2, 9], 2)
        self.assertEqual(self.net.history, [[1, 2]])
        self.assertEqual(self.net.cache, {"gdn": (3, 4), "kv": (5, 6), "ple": 7})

    def test_no_false_hit(self):
        for row, split in (([1, 3, 4], 2), ([1, 2, 3], 1), ([1, 2], 2), ([1, 2]*5, 2)):
            with self.assertRaises(ValueError):
                self.prefix.restore(self.net, row, split)
        with self.assertRaises(ValueError):
            self.prefix.restore(SimpleNamespace(budget=9), [1, 2, 3], 2)
        self.assertFalse(hasattr(self.net, "history"))

    def test_cross_boundary_merge(self):
        rows, shared = prepare(Codec(), "az", ["why", "when"], 20, 2)
        self.assertEqual(shared, [1, ord("a")])
        self.assertEqual(rows[0], Codec.chat("az\n\nwhy"))

    def test_validate_request_before_prefill(self):
        for doc, questions in (("", ["a", "b"]), ("a", ["q"]), ("a", ["q", " "]),
                               ("long text", ["q", "r"])):
            with self.assertRaises(ValueError):
                prepare(Codec(), doc, questions, 10, 3)

    def test_expected_answers_are_unique_and_in_document(self):
        doc, questions, answers = fixture()
        self.assertEqual(len(set(answers)), len(questions))
        for question, answer in zip(questions, answers):
            self.assertIn(f"Device {question.split('device ')[1][:3]} | code {answer[2:-2]} |", doc)


class RecordedTrials(unittest.TestCase):
    def test_matched_tasks(self):
        folder = Path(__file__).resolve().parents[2] / "results/macos-2026-12-12-eyelinux"
        outputs = None
        inputs = None
        for name, modes in (("branch", 3), ("branch-energy", 2)):
            lines = (folder / (name + ".jsonl")).read_text().splitlines()
            header, *rows, end = map(json.loads, lines)
            self.assertTrue(end["finished"])
            self.assertEqual(header["revision"], MANIFEST["revision"])
            self.assertEqual(header["fixture_sha256"], digest(fixture()))
            self.assertEqual(len(rows), modes * header["reps"])
            env = {k: header[k] for k in ("os", "power", "mode")}
            for row in rows:
                self.assertEqual(row["environment"], env)
                if modes == 2:
                    self.assertEqual(row["output_sha256"], digest(outputs))
                    self.assertEqual(row["output_tokens"], row["groups"] * 20)
                    self.assertAlmostEqual(row["joules_per_group"],
                                           row["total_W"] * row["seconds"] / row["groups"], delta=.02)
                    continue
                self.assertTrue(row["matches_whole"])
                self.assertEqual(row["processed_input"], 1166 if row["mode"] == "reuse" else 4316)
                trials = row["trials"]
                self.assertEqual(len(trials), 4)
                self.assertTrue(all(d["stopped"] and d["tokens_per_lane"] == 5 for d in trials))
                inputs = inputs or [d["input_sha256"] for d in trials]
                outputs = outputs or [d["output_sha256"] for d in trials]
                self.assertEqual(inputs, [d["input_sha256"] for d in trials])
                self.assertEqual(outputs, [d["output_sha256"] for d in trials])


if __name__ == "__main__":
    unittest.main()
