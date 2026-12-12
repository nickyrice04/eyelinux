#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Stream eight expert slices in MLX layout to a local pipe. No model-defined code."""
from pathlib import Path
import argparse
import json
import os
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "qwen4"))
from checkpoint import inspect

EXPERTS = (0, 1, 27, 88, 131, 165, 214, 255)


def plan(table, quant):
    for op, rows, cols in (("up", 512, 2048), ("gate", 512, 2048), ("down", 2048, 512)):
        key = "language_model.model.layers.0.mlp.switch_mlp." + op + "_proj"
        q = quant.get(key, quant)
        if (q["mode"], q["bits"], q["group_size"]) != ("affine", 8, 64):
            raise ValueError("expected group-64 8-bit affine quantization")
        for name, dtype, width, size in (("weight", "U32", cols//4, 4),
                                         ("scales", "BF16", cols//64, 2),
                                         ("biases", "BF16", cols//64, 2)):
            item = table[key + "." + name]
            if item["shape"] != [256, rows, width] or item["dtype"] != dtype:
                raise ValueError("unexpected tensor dimensions or precision")
            count = rows * width * size
            yield item["file"], item["start"], count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("model", type=Path)
    folder = parser.parse_args().model.resolve(strict=True)
    if not stat.S_ISFIFO(os.fstat(sys.stdout.fileno()).st_mode):
        parser.error("raw weights must only go to the local test pipe")
    table = inspect(folder)
    q = json.loads((folder / "config.json").read_bytes())["quantization"]
    for file, offset, count in list(plan(table, q)):
        with (folder/file).open("rb", buffering=0) as src:
            for e in EXPERTS:
                data = os.pread(src.fileno(), count, offset + count*e)
                if len(data) != count:
                    raise ValueError("short tensor read")
                sys.stdout.buffer.write(data)


if __name__ == "__main__":
    main()
