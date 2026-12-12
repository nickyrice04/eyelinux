# SPDX-License-Identifier: MIT
"""Offline tests requiring the existing MLX environment. No model needed."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parent))
from network import mx, Decoder, causal, residual, per_stream


class Layers(unittest.TestCase):
    def stream_fixture(self):
        model = Decoder.__new__(Decoder)
        model.types = ["linear_attention"]
        model.w, model.quant_groups = {}, {}
        data = mx.arange(4*8192, dtype=mx.float32).reshape(4, 8192)
        rows = mx.arange(1, 5, dtype=mx.float32)[:, None]
        for prefix, sign in (("attn.", 1), ("mlp.", -1)):
            path = prefix+"block_inject_weight"
            model.quant_groups[path] = 64
            weights = sign * rows * ((data % 31 - 15) / 512 + 1/4096)
            packed = mx.quantize(weights.astype(mx.bfloat16), group_size=64, bits=8)
            for suffix, value in zip((".weight", ".scales", ".biases"), packed):
                model.w[path+suffix] = value
        return model

    def test_padded_stream_gate(self):
        model = self.stream_fixture()
        x = ((mx.arange(8192, dtype=mx.float32) % 17 - 8) / 8).astype(mx.bfloat16).reshape(1, 1, -1)
        original = model.w.copy()
        model._prepare_gates()
        for key, value in original.items():
            self.assertIs(model.w[key], value)
            gate, field = key.rsplit(".", 1)
            wide = model.w[gate+".wide."+field]
            self.assertTrue(mx.array_equal(wide, mx.concatenate([value, value])).item())
        gate = "attn.block_inject_weight"
        self.assertEqual(model.quant_groups[gate+".wide"], 64)
        self.assertTrue(mx.array_equal(model.project(gate, x),
                                       model.project(gate+".wide", x)[..., :4]).item())
        model.w["attn.hc_norm.weight"] = mx.ones((8192,), mx.bfloat16)
        model.w["attn.input_mix_weight_down.weight"] = mx.zeros((8, 8192), mx.bfloat16)
        model.w["attn.input_mix_weight_up.weight"] = mx.zeros((8192, 8), mx.bfloat16)
        with patch.object(model, "project", wraps=model.project) as project:
            for batch, length in ((1, 1), (2, 1), (1, 2)):
                inputs = mx.broadcast_to(x, (batch, length, 8192))
                model.pad_decode = False
                _, expected = model.read_streams("attn.", inputs)
                self.assertEqual(project.call_args.args[0], gate)
                model.pad_decode = True
                _, actual = model.read_streams("attn.", inputs)
                self.assertEqual(project.call_args.args[0], gate+".wide" if batch*length == 1 else gate)
                self.assertEqual(actual.shape, (batch, length, 4))
                self.assertTrue(mx.array_equal(expected, actual).item())

    def test_invalid_stream_gate(self):
        model = self.stream_fixture()
        del model.quant_groups["mlp.block_inject_weight"]
        with self.assertRaisesRegex(ValueError, "number of stream gates"):
            model._prepare_gates()
        for field in ("weight", "scales", "biases"):
            model = self.stream_fixture()
            key = "attn.block_inject_weight."+field
            model.w[key] = model.w[key][:3]
            with self.assertRaisesRegex(ValueError, "stream gate shape"):
                model._prepare_gates()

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
