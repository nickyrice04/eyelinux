#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Deterministic MLX MoE fixture. No pretrained parameters, tokenizer or downloads."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import struct


def tensors(bits, layers=6):
    # Use exactly representable binary fractions. Router stays at 8 bits in both cases.
    def norm(key, width=512):
        yield key + ".weight", "F16", [width], struct.pack("<e", 1.0) * width

    def linear(key, rows, cols, depth=0, b=bits):
        prefix = ([depth] if depth else []) + [rows]
        packed = prefix + [cols * b // 32]
        blocks = prefix + [cols // 64]
        n = math.prod(blocks)
        seed = ("eyelinux-moe-v1/" + key).encode()
        yield key + ".weight", "U32", packed, hashlib.shake_256(seed).digest(math.prod(packed) * 4)
        yield key + ".scales", "F16", blocks, struct.pack("<e", 2 ** (-b - 3)) * n
        yield key + ".biases", "F16", blocks, struct.pack("<e", -(2**b - 1) * 2 ** (-b - 4)) * n

    yield from linear("model.embed_tokens", 4096, 512)
    for i in range(layers):
        base = f"model.layers.{i}."
        for name in ("input_layernorm", "post_attention_layernorm"):
            yield from norm(base + name)
        for name in ("q_norm", "k_norm"):
            yield from norm(base + "self_attn." + name, 64)
        for name, rows in (("q", 512), ("k", 128), ("v", 128), ("o", 512)):
            yield from linear(base + "self_attn." + name + "_proj", rows, 512)
        yield from linear(base + "mlp.gate", 16, 512, b=8)
        for name in ("up", "gate", "down"):
            rows, cols = (512, 384) if name == "down" else (384, 512)
            yield from linear(base + "mlp.switch_mlp." + name + "_proj", rows, cols, 16)
    yield from norm("model.norm")
    yield from linear("lm_head", 4096, 512)


def generate(folder, bits):
    if bits not in (4, 8):
        raise ValueError("expected 4 or 8 bits")
    folder.mkdir(parents=True, exist_ok=False)
    config = dict(model_type="qwen3_moe", hidden_size=512, intermediate_size=1024,
                  num_hidden_layers=6, num_attention_heads=8, num_key_value_heads=2,
                  num_experts=16, num_experts_per_tok=2, decoder_sparse_step=1,
                  mlp_only_layers=[], moe_intermediate_size=384, rms_norm_eps=1e-6,
                  vocab_size=4096, head_dim=64, rope_theta=1000000.0,
                  tie_word_embeddings=False, max_position_embeddings=8192, norm_topk_prob=True,
                  quantization=dict(bits=bits, group_size=64, mode="affine"))
    (folder / "config.json").write_text(json.dumps(config, sort_keys=True) + "\n")
    data = bytearray()
    header = {}
    parameters = 0
    for name, dtype, shape, buf in tensors(bits):
        header[name] = dict(dtype=dtype, shape=shape, data_offsets=[len(data), len(data) + len(buf)])
        if name.endswith(".weight"):
            width = 8 if name.endswith("mlp.gate.weight") else bits
            parameters += math.prod(shape) * (32 // width if dtype == "U32" else 1)
        data.extend(buf)
    encoded = json.dumps(header, separators=(",", ":")).encode()
    encoded += b" " * (-len(encoded) % 8)
    with (folder / "model.safetensors").open("xb") as output:
        output.write(struct.pack("<Q", len(encoded)))
        output.write(encoded)
        output.write(data)
    return dict(bench="fixture", bits=bits, parameters=parameters, payload_bytes=len(data),
                payload_sha256=hashlib.sha256(data).hexdigest())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--bits", type=int, required=True, choices=(4, 8))
    args = parser.parse_args()
    print(json.dumps(generate(args.folder, args.bits)))
