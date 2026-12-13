# SPDX-License-Identifier: MIT
"""Eager, text-only MLX decoder for the pinned oQ8e Qwen4. No model-defined code."""
import json
from pathlib import Path
import sys

import mlx.core as mx
import mlx.nn as nn
from mlx_lm.models.gated_delta import gated_delta_update
import numpy as np

from checkpoint import inspect, Lexicon, PREFIX, SHARDS
from codec import ngrams, SIZES, OFFSETS


def residual(x, y, gains):
    return x + (y[..., None, :] * gains[..., None]).flatten(-2)


def per_stream(x, gain):
    groups = x.reshape(*x.shape[:-1], 4, 2048)
    return mx.fast.rms_norm(groups, None, 1e-6).flatten(-2) * gain


def causal(x, taps, previous, dilation=1):
    # The small PLE convolution is dilated. Keep actual timesteps in the history.
    width = (taps.shape[1] - 1) * dilation
    if previous is None:
        previous = mx.zeros((x.shape[0], width, x.shape[-1]), dtype=x.dtype)
    padded = mx.concatenate([previous, x], axis=1)
    if dilation == 1:
        y = mx.conv1d(padded, taps, groups=x.shape[-1])
    else:
        y = sum(padded[:, i*dilation:i*dilation+x.shape[1]] * taps[:, i, 0]
                for i in range(taps.shape[1]))
    return nn.silu(y), mx.contiguous(padded[:, -width:])


class Decoder:
    """Keep the text weights in MLX and memory map only the relevant n-gram rows."""
    def __init__(self, folder, *, mode="mmap", submit_every=4, native=None, pad_decode=None,
                 prefill_readers=1):
        self.submit_every = submit_every
        folder = Path(folder)
        metadata = inspect(folder)
        args = json.loads((folder / "config.json").read_bytes())
        self.quant = args["quantization"]
        self.types = args["text_config"]["layer_types"]
        self.budget = args["text_config"]["indexer_budget"]
        self.lex = Lexicon(folder, metadata, mode, native=native, prefill_readers=prefill_readers)
        self.w = {}
        self.quant_groups = {}
        # The model, layout and precision are pinned by the manifest. Filter first
        # so the vision backbone, prediction module and lexical table stay lazy.
        names = {key for key in metadata if key.startswith("language_model.") and
                 not key.startswith(SHARDS) and ".indexer." not in key}
        for name in sorted({metadata[k]["file"] for k in names}):
            shard = mx.load(str(folder / name))
            keep = {k: v for k, v in shard.items() if k in names}
            for key, t in keep.items():
                if key.endswith(("hc_norm.weight", ".q_norm.weight", ".k_norm.weight",
                                 "norm_conv.weight", "norm_query.weight", "norm_key.weight")):
                    t = t + 1
                elif key.endswith("conv1d.weight") and t.shape[1] == 1:
                    t = t.swapaxes(1, 2)
                elif key.endswith(".scales"):
                    path = key[:-7]
                    q = self.quant.get(path, self.quant)
                    if q["mode"] != "affine" or q["bits"] != 8:
                        raise ValueError("unsupported quantization")
                    self.quant_groups[path] = q["group_size"]
                self.w[key] = t
            mx.eval([self.w[k] for k in keep])
            del keep, shard
        if set(self.w) != names:
            raise ValueError("missing decoder tensors")
        self.pad_decode = sys.platform == "darwin" if pad_decode is None else pad_decode
        if self.pad_decode:
            self._prepare_gates()
        self.multipliers = self.w[PREFIX+"layer_multipliers"].tolist()
        self.scale = self.w[PREFIX+"ngram_embedding.weight_scale"].item()
        if (list(SIZES) != self.w[PREFIX+"ngram_heads_vocab_sizes"].tolist() or
                list(OFFSETS) != self.w[PREFIX+"ngram_heads_offsets"].tolist()):
            raise ValueError("n-gram sizes or offsets changed")
        self.reset()

    def _prepare_gates(self):
        # A four-row affine matvec is unexpectedly costly on the tested Metal
        # backend. Duplicate complete rows, including their quantization terms,
        # once at load. The four real outputs are the only ones ever consumed.
        gates = [k for k in self.quant_groups if k.endswith(".block_inject_weight")]
        if len(gates) != 2*len(self.types):
            raise ValueError("unexpected number of stream gates")
        extra = {}
        for path in gates:
            wide = path + ".wide"
            self.quant_groups[wide] = self.quant_groups[path]
            for field in (".weight", ".scales", ".biases"):
                t = self.w[path + field]
                if t.ndim != 2 or t.shape[0] != 4:
                    raise ValueError("unexpected stream gate shape")
                extra[wide + field] = mx.tile(t, (2, 1))
        mx.eval(extra)
        self.w.update(extra)

    def reset(self):
        self.history = []
        self.cache = {}

    def project(self, path, x, experts=None):
        w = self.w[path+".weight"]
        if path not in self.quant_groups:
            if experts is not None:
                raise ValueError("expected packed expert")
            return x @ w.T
        scales, biases = self.w[path+".scales"], self.w[path+".biases"]
        group = self.quant_groups[path]
        if experts is None:
            return mx.quantized_matmul(x, w, scales, biases, group_size=group, bits=8)
        return mx.gather_qmm(x, w, scales, biases, rhs_indices=experts, group_size=group, bits=8)

    def embed(self, ids):
        stem = "language_model.model.embed_tokens"
        data = [self.w[stem+"."+k][ids] for k in ("weight", "scales", "biases")]
        return mx.dequantize(*data, group_size=self.quant_groups[stem], bits=8)

    def lexical(self, sequences):
        positions = []
        for i, ids in enumerate(sequences):
            prev = self.history[i][-2:] if self.history else ()
            for row in ngrams(ids, self.multipliers, prev):
                positions.extend(row)
        w, s, b = self.lex.gather(positions)
        def packed(data, dtype):
            return mx.array(np.frombuffer(data, dtype=dtype).reshape(len(positions), -1))
        gains = packed(s, "<u2").view(mx.bfloat16) * self.scale
        zeros = packed(b, "<u2").view(mx.bfloat16) * self.scale
        return mx.dequantize(packed(w, "<u4"), gains, zeros, group_size=32, bits=8).reshape(
            len(sequences), len(sequences[0]), 2048)

    def inject_lexical(self, p, x, lex):
        def norm(name, tensor):
            return per_stream(tensor, self.w[p + "norm_" + name + ".weight"])
        key = norm("key", self.project(p + "key_proj", lex))
        scores = (key * norm("query", x)).reshape(*x.shape[:2], 4, 2048).sum(-1) / 2048**.5
        gates = mx.sigmoid(mx.sign(scores) * mx.sqrt(mx.maximum(mx.abs(scores), 1e-6)))
        values = self.project(p + "value_proj", lex)
        weighted = (values[..., None, :] * gates[..., None]).flatten(-2)
        delta, self.cache[p] = causal(norm("conv", weighted), self.w[p + "conv1d.weight"],
                                      self.cache.get(p), dilation=3)
        return x + (weighted + delta)

    def read_streams(self, p, x, last=False):
        norm = per_stream(x, self.w[p+"hc_norm.weight"])
        hidden = nn.silu(self.project(p+"input_mix_weight_down", norm) * .25)
        mixed = norm * mx.sigmoid(self.project(p+"input_mix_weight_up", hidden))
        y = mixed.reshape(*mixed.shape[:2], 4, 2048).mean(axis=-2)
        if last:
            return y
        gate = p+"block_inject_weight"
        if self.pad_decode and norm.shape[:2] == (1, 1):
            scores = self.project(gate+".wide", norm)[..., :4]
        else:
            scores = self.project(gate, norm)
        return y, 2 * mx.sigmoid(.25 * scores)

    def gdn(self, p, x):
        batch, n = x.shape[:2]
        conv, state = self.cache.get(p, (None, None))
        combined, conv = causal(self.project(p+"in_proj_qkv", x), self.w[p+"conv1d.weight"], conv)
        q, k, v = [a.reshape(batch, n, -1, 128) for a in mx.split(combined, [2048, 4096], axis=-1)]
        # Gated DeltaNet consumes unit-length keys and queries divided by sqrt(d).
        # RMSNorm uses mean squares, so convert the epsilon and both factors here.
        q = mx.fast.rms_norm(q, None, 1e-6/128) / 128
        k = mx.fast.rms_norm(k, None, 1e-6/128) * (128**-.5)
        y, state = gated_delta_update(q, k, v, self.project(p+"in_proj_a", x),
                                      self.project(p+"in_proj_b", x), self.w[p+"A_log"],
                                      self.w[p+"dt_bias"], state)
        self.cache[p] = conv, state
        y = mx.fast.rms_norm(y, self.w[p+"norm.weight"], 1e-6).flatten(-2)
        gate = mx.sigmoid(self.project(p+"in_proj_z", x).astype(mx.float32))
        return self.project(p+"out_proj", (y * gate).astype(x.dtype))

    def attend(self, p, x, start):
        # Every causal key is eligible while the entire prefix fits the selection budget.
        # No dense fallback is allowed past that boundary.
        batch, n = x.shape[:2]
        q, gate = mx.split(self.project(p+"q_proj", x).reshape(batch, n, 16, 512), 2, axis=-1)
        k = self.project(p+"k_proj", x).reshape(batch, n, 2, 256)
        v = self.project(p+"v_proj", x).reshape(batch, n, 2, 256).swapaxes(1, 2)
        def rotated(a, name):
            a = mx.fast.rms_norm(a, self.w[p+name+"_norm.weight"], 1e-6)
            return mx.fast.rope(a.swapaxes(1, 2), 64, traditional=False, base=1e7, scale=1., offset=start)
        q, k = rotated(q, "q"), rotated(k, "k")
        if start:
            old_k, old_v = self.cache[p]
            k, v = mx.concatenate([old_k, k], axis=2), mx.concatenate([old_v, v], axis=2)
        self.cache[p] = k, v
        y = mx.fast.scaled_dot_product_attention(q, k, v, scale=1/16, mask="causal" if n > 1 else None)
        return self.project(p+"o_proj", (y.swapaxes(1, 2) * mx.sigmoid(gate)).flatten(-2))

    def experts(self, p, x):
        scores = self.project(p+"gate", x.astype(mx.float32))
        ids = mx.argpartition(-scores, kth=7, axis=-1)[..., :8]
        weights = mx.softmax(mx.take_along_axis(scores, ids, axis=-1), axis=-1)
        def mlp(stem, a, indices=None):
            value = self.project(stem+"up_proj", a, indices)
            value *= nn.silu(self.project(stem+"gate_proj", a, indices))
            return self.project(stem+"down_proj", value, indices)
        shared = mlp(p+"shared_expert.", x) * mx.sigmoid(self.project(p+"shared_expert_gate", x))
        routed = mlp(p+"switch_mlp.", x[..., None, None, :], ids).squeeze(-2)
        return shared + (routed * weights[..., None]).sum(-2).astype(x.dtype)

    def forward(self, batch):
        n = len(batch[0])
        pos = len(self.history[0]) if self.history else 0
        if (n == 0 or any(len(row) != n for row in batch) or pos+n > self.budget
                or (self.history and len(batch) != len(self.history))
                or any(not 0 <= token < 248320 for row in batch for token in row)):
            raise ValueError("need equal unpadded rows and at most 2048 total positions")
        lex = self.lexical(batch)
        x = mx.tile(self.embed(mx.array(batch, mx.int32)), (1, 1, 4))
        for i, kind in enumerate(self.types):
            p = f"language_model.model.layers.{i}."
            if i == 1:
                x = self.inject_lexical(p+"ple.", x, lex)
            y, gain = self.read_streams(p+"attn_hyper_connection.", x)
            if kind == "linear_attention":
                y = self.gdn(p+"linear_attn.", y)
            else:
                y = self.attend(p+"self_attn.", y, pos)
            x = residual(x, y, gain)
            y, gain = self.read_streams(p+"mlp_hyper_connection.", x)
            x = residual(x, self.experts(p+"mlp.", y), gain)
            if n == 1 and self.submit_every and (i+1) % self.submit_every == 0 and i+1 < len(self.types):
                # Start independent GPU work while Python constructs subsequent layers.
                mx.async_eval(x)
        y = self.read_streams("language_model.model.hyper_connection_mixer.", x[:, -1:], last=True)
        self.history = [(self.history[i] if pos else []) + row for i, row in enumerate(batch)]
        return self.project("language_model.lm_head", y[:, 0, :])
