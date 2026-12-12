# SPDX-License-Identifier: MIT
"""No binary model needed. Validate checkpoint interpretation before GPU replay."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract import EXPERTS, plan


class Layout(unittest.TestCase):
    def setUp(self):
        self.q = {"mode": "affine", "bits": 8, "group_size": 64}
        self.table = {}
        self.keys = []
        for name, out, k in [("up", 512, 2048), ("gate", 512, 2048), ("down", 2048, 512)]:
            key = f"language_model.model.layers.0.mlp.switch_mlp.{name}_proj"
            self.keys.append(key)
            for kind in ("weight", "scales", "biases"):
                self.table[f"{key}.{kind}"] = dict(file=name, start=len(self.table),
                    shape=[256, out, k//(4 if kind == "weight" else 64)],
                    dtype="U32" if kind == "weight" else "BF16")

    def test_offsets(self):
        self.assertEqual(len(set(EXPERTS)), 8)
        self.assertTrue(min(EXPERTS) == 0 and max(EXPERTS) == 255)
        rows = list(plan(self.table, self.q))
        self.assertEqual([r[1] for r in rows], list(range(9)))
        self.assertEqual([r[2] for r in rows], [1048576, 32768, 32768]*3)
        self.assertEqual(sum(r[2] for r in rows)*len(EXPERTS), 26738688)

    def test_layout_failure(self):
        for key in self.keys:
            for changes in [{"group_size": 32}, {"bits": 4}, {"mode": "mxfp8"}]:
                with self.assertRaises(ValueError):
                    list(plan(self.table, {**self.q, key: {**self.q, **changes}}))
            for kind in ["biases", "scales", "weight"]:
                tensor = self.table[key + "." + kind]
                for changes in [{"dtype": "F16"}, {"shape": tensor["shape"][::-1]}]:
                    with self.assertRaises(ValueError):
                        list(plan({**self.table, key + "." + kind: {**tensor, **changes}}, self.q))


if __name__ == "__main__":
    unittest.main()
