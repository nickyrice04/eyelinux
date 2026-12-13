# SPDX-License-Identifier: MIT
"""Read the pinned Qwen4 data files without imports, network access or dynamic model code."""
import argparse
import hashlib
import importlib.util
import json
from math import prod
import mmap
import os
from pathlib import Path
import struct
import sysconfig

MANIFEST = json.loads(Path(__file__).with_name("oq8.json").read_text())
PREFIX = "language_model.model.layers.1.ple.ple_embedding."
SHARDS = PREFIX + "ngram_embedding.shards."
WIDTH = {"U32": 4, "BF16": 2, "F16": 2, "F32": 4, "I64": 8, "I32": 4, "U8": 1}


def check_file(p, spec, full=True):
    if p.is_symlink() or not p.is_file() or p.stat().st_size != spec["bytes"]:
        raise ValueError(f"missing or incorrect size for {p.name}")
    if full:
        if "sha256" in spec:
            check, expected = hashlib.sha256(), spec["sha256"]
        else:
            check = hashlib.sha1(f"blob {spec['bytes']}\0".encode())
            expected = spec["git_blob"]
        with p.open("rb") as stream:
            for block in iter(lambda: stream.read(4 << 20), b""):
                check.update(block)
        if check.hexdigest() != expected:
            raise ValueError("invalid hash for " + p.name)


def unique(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate JSON field")
    return result


def directory(p):
    with p.open("rb") as f:
        n, = struct.unpack("<Q", f.read(8))
        if n > 16 << 20:
            raise ValueError("oversized header")
        head = json.loads(f.read(n), object_pairs_hook=unique)
    head.pop("__metadata__", None)
    pos = 0
    for name, item in sorted(head.items(), key=lambda x: x[1]["data_offsets"][0]):
        a, b = item["data_offsets"]
        if a != pos or any(type(i) is not int or i < 0 for i in item["shape"]):
            raise ValueError("invalid offsets or shape in " + name)
        if b - a != prod(item["shape"]) * WIDTH[item["dtype"]]:
            raise ValueError("wrong tensor length " + name)
        item["start"] = n + 8 + a
        pos = b
    if n + 8 + pos != p.stat().st_size:
        raise ValueError("incorrect payload size in " + p.name)
    return head


def inspect(folder, full=False):
    # Check all small files on every launch. Rehashing every shard is an explicit audit.
    for name, spec in MANIFEST["files"].items():
        check_file(folder / name, spec, full or not name.endswith(".safetensors"))
    index = json.loads((folder / "model.safetensors.index.json").read_bytes(), object_pairs_hook=unique)
    table = {}
    for name in sorted(set(index["weight_map"].values())):
        if name not in MANIFEST["files"] or not name.endswith(".safetensors"):
            raise ValueError("unlisted file in weight map")
        for key, row in directory(folder / name).items():
            if index["weight_map"].get(key) != name or key in table:
                raise ValueError("incorrect tensor location " + key)
            table[key] = dict(row, file=name)
    # This converter includes file headers in total_size. Each file's actual payload
    # was independently checked above.
    total = sum((folder / name).stat().st_size for name in set(index["weight_map"].values()))
    if table.keys() != index["weight_map"].keys() or total != index["metadata"]["total_size"]:
        raise ValueError("incomplete checkpoint")
    return table


class Lexicon:
    """Read only the selected affine rows. Each 128-value vector takes 144 bytes."""
    shards = 128
    rows_per_shard = 1250028

    def __init__(self, folder, table, mode="mmap", *, native=None, prefill_readers=1):
        if type(prefill_readers) is not int or not 1 <= prefill_readers <= 8:
            raise ValueError("expected 1..8 prefill readers")
        if prefill_readers > 1 and (native is None or mode not in ("mmap", "random")):
            raise ValueError("multiple readers need the native mapped gather")
        self.prefill_readers = prefill_readers
        if mode not in ("mmap", "random", "ram", "pread"):
            raise ValueError("invalid lexical storage")
        if mode == "random" and not hasattr(mmap, "MADV_RANDOM"):
            raise ValueError("MADV_RANDOM unavailable")
        self.mode = mode
        self.maps = {}
        self.parts = []
        self.handle = None
        try:
            if native is not None:
                # Load only the exact CPython binary explicitly built by the operator.
                root = Path(native).resolve(strict=True)
                if mode == "pread" or root == folder.resolve() or folder.resolve() in root.parents:
                    raise ValueError("use a trusted gather build outside the model and mmap or ram")
                path = root / ("eye_gather" + sysconfig.get_config_var("EXT_SUFFIX"))
                if path.is_symlink() or not path.is_file():
                    raise ValueError("build the gather extension with the active interpreter")
                spec = importlib.util.spec_from_file_location("eye_gather", path)
                self.fast = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(self.fast)
                if self.prefill_readers > 1 and not hasattr(self.fast, "parallel"):
                    raise ValueError("rebuild the gather extension for bounded prefill readers")
            self._open(folder, table)
            if native is not None:
                self.handle = self.fast.bind(self.parts, self.rows_per_shard)
        except BaseException:
            self.close()
            raise

    def _open(self, folder, table):
        for i in range(self.shards):
            fields = []
            for f, cols, dt in (("weight", 32, "U32"), ("scales", 4, "BF16"), ("biases", 4, "BF16")):
                info = table[SHARDS + f"{i}." + f]
                if info["shape"] != [self.rows_per_shard, cols] or info["dtype"] != dt:
                    raise ValueError("unexpected n-gram layout")
                name = info["file"]
                start, width = info["start"], WIDTH[dt]*cols
                if self.mode == "ram":
                    # Explicit control. Copy only this field, never an entire shard.
                    size = width * info["shape"][0]
                    with (folder / name).open("rb") as stream:
                        stream.seek(start)
                        data = stream.read(size)
                    if len(data) != size:
                        raise ValueError("short n-gram table")
                    start = 0
                else:
                    if name not in self.maps:
                        if self.mode == "pread":
                            self.maps[name] = (folder / name).open("rb", buffering=0)
                        else:
                            with (folder / name).open("rb") as stream:
                                self.maps[name] = mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ)
                            # Private to these read-only mappings. The decoder maps
                            # dense tensors separately, even within the same file.
                            if self.mode == "random":
                                self.maps[name].madvise(mmap.MADV_RANDOM)
                    data = self.maps[name]
                fields.append((data, start, width))
            self.parts.append(fields)

    def gather(self, indices):
        if self.handle is not None:
            if self.prefill_readers > 1 and len(indices) >= 256:
                return self.fast.parallel(self.handle, indices, self.prefill_readers)
            return self.fast.gather(self.handle, indices)
        out = [bytearray() for _ in range(3)]
        for token in indices:
            if not 0 <= token < self.rows_per_shard * self.shards:
                raise ValueError("n-gram row out of range")
            section, row = divmod(token, self.rows_per_shard)
            for buf, (data, start, width) in zip(out, self.parts[section]):
                pos = start + row * width
                if self.mode == "pread":
                    piece = os.pread(data.fileno(), width, pos)
                    if len(piece) != width:
                        raise ValueError("short n-gram row")
                    buf.extend(piece)
                else:
                    buf.extend(data[pos:pos + width])
        return out

    def close(self):
        self.handle = None
        for data in self.maps.values():
            data.close()
        self.maps.clear()
        self.parts.clear()


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--full", action="store_true", help="read and hash every weight byte")
    args = cli.parse_args()
    rows = inspect(args.folder, args.full)
    lex = Lexicon(args.folder, rows)
    lex.close()
    print(json.dumps(dict(revision=MANIFEST["revision"], tensors=len(rows), full=args.full,
                          bytes=sum(x["bytes"] for x in MANIFEST["files"].values()),
                          table_tensors=sum(k.startswith(SHARDS) for k in rows))))
