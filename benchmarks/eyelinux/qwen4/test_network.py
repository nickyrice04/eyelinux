# SPDX-License-Identifier: MIT
"""Offline tests requiring the existing MLX environment. No model needed."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parent))
from network import mx, Decoder, causal, residual, per_stream


class Layers(unittest.TestCase):
    def test_grouped_norm(self):
        x = mx.broadcast_to(mx.arange(1, 5, dtype=mx.float32)[:, None], (4, 2048)).reshape(1, 1, -1)
        y = per_stream(x, mx.ones((8192,)))
        self.assertTrue(mx.allclose(y, mx.ones_like(x)).item())
        added = residual(x, mx.ones((1, 1, 2048)), mx.array([[[1., 2., 3., 4.]]]))
        self.assertTrue(mx.allclose(added, 2*x).item())

    def test_dilated_history(self):
        x = mx.random.normal((2, 13, 16))
        taps = mx.random.normal((16, 4, 1))
        for d in (1, 3):
            whole, end = causal(x, taps, None, d)
            for pos in (1, 6, 12):
                a, ctx = causal(x[:, :pos], taps, None, d)
                b, carry = causal(x[:, pos:], taps, ctx, d)
                self.assertTrue(mx.allclose(mx.concatenate([a, b], axis=1), whole, atol=1e-5).item())
                self.assertTrue(mx.allclose(carry, end).item())

    def test_expert_selection(self):
        decoder = Decoder.__new__(Decoder)
        decoder.w = {}
        decoder.quant_groups = {"x": 64, "y": 64}
        for key in ("x","y"):
            arr = mx.random.normal((16, 128, 128))
            for name, mat in zip(("weight", "scales", "biases"), mx.quantize(arr, group_size=64, bits=8)):
                decoder.w[key+"."+name] = mat
        ids = mx.broadcast_to(mx.arange(8), (2, 5, 8))
        x = mx.random.normal((2, 5, 1, 1, 128))
        a = decoder.project("x", x, ids)
        b = decoder.project("y", a, ids)
        self.assertEqual(b.shape, (2, 5, 8, 1, 128))
        self.assertTrue(mx.isfinite(b).all().item())

    def test_empty_context(self):
        model = Decoder.__new__(Decoder)
        model.budget = 2048
        model.reset()
        for rows in ([[]], [[0]*2049], [[2], [2,3]], [[248320]]):
            with self.assertRaises(ValueError):
                model.forward(rows)


if __name__ == "__main__":
    unittest.main()
