# SPDX-License-Identifier: MIT
from pathlib import Path
import hashlib
import json
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checkpoint


class Files(unittest.TestCase):
    def test_readers(self):
        for val in (-1, 0, True, "4", 1.5, 9, 8):
            with self.assertRaises(ValueError):
                checkpoint.Lexicon(Path("."), {}, prefill_readers=val)
        for mode in ("ram", "pread"):
            with self.assertRaises(ValueError):
                checkpoint.Lexicon(Path("."), {}, mode, native=Path("."), prefill_readers=4)
        from unittest.mock import Mock
        lex = checkpoint.Lexicon.__new__(checkpoint.Lexicon)
        lex.handle, lex.prefill_readers, lex.fast = object(), 8, Mock()
        lex.gather([0]*255)
        lex.gather([0]*256)
        lex.fast.gather.assert_called_once_with(lex.handle, [0]*255)
        lex.fast.parallel.assert_called_once_with(lex.handle, [0]*256, 8)

    def test_storage(self):
        class Tiny(checkpoint.Lexicon):
            shards = 2
            rows_per_shard = 3

        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            table = {}
            for i in range(2):
                contents = bytearray(b"padding")
                name = str(i)
                for j, (field, cols, dtype) in enumerate((
                        ("weight", 32, "U32"), ("scales", 4, "BF16"), ("biases", 4, "BF16"))):
                    table[checkpoint.SHARDS + name + "." + field] = dict(
                        file=name, start=len(contents), dtype=dtype, shape=[3, cols])
                    for r in range(3):
                        contents.extend(bytes([10*j+3*i+r]) * cols * checkpoint.WIDTH[dtype])
                (root/name).write_bytes(contents)
            order = [5, 0, 2, 3, 0, 1]
            for mode in ("mmap", "random", "ram", "pread"):
                if mode == "random" and not hasattr(checkpoint.mmap, "MADV_RANDOM"):
                    with self.assertRaises(ValueError):
                        Tiny(root, table, mode)
                    continue
                lex = Tiny(root, table, mode)
                try:
                    actual = lex.gather(order)
                    for j, width in enumerate((128, 8, 8)):
                        self.assertEqual(actual[j], b"".join(bytes([10*j+k])*width for k in order))
                    for idx in (-1, 6):
                        with self.assertRaises(ValueError):
                            lex.gather([idx])
                finally:
                    lex.close()
                self.assertFalse(lex.parts or lex.maps)
            with self.assertRaises(ValueError):
                Tiny(root, table, "unknown")

    def test_fingerprint(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "file"
            path.write_bytes(b"abc")
            checkpoint.check_file(path, {"bytes": 3, "git_blob": hashlib.sha1(b"blob 3\0abc").hexdigest()})
            checkpoint.check_file(path, {"bytes": 3, "sha256": hashlib.sha256(b"abc").hexdigest()})
            for spec in (dict(bytes=2), dict(bytes=3, sha256="x"), dict(bytes=3, git_blob="x")):
                with self.assertRaises(ValueError):
                    checkpoint.check_file(path, spec)

    def test_payload(self):
        with tempfile.TemporaryDirectory() as work:
            path = Path(work) / "fixture"
            for a, b, good in [(0, 4, True), (0, 8, False), (1, 5, False), (0, 2, False)]:
                meta = json.dumps({"w": dict(dtype="U32", shape=[1], data_offsets=[a,b])}).encode()
                path.write_bytes(struct.pack("<Q", len(meta)) + meta + bytes(4))
                if good:
                    self.assertEqual(checkpoint.directory(path)["w"]["start"], len(meta) + 8)
                else:
                    with self.assertRaises(ValueError):
                        checkpoint.directory(path)
            with self.assertRaises(ValueError):
                checkpoint.unique([("w", 1), ("w", 2)])

    def test_manifest(self):
        rows = checkpoint.MANIFEST["files"]
        self.assertEqual(len(rows), 22)
        self.assertEqual(sum(x["bytes"] for x in rows.values()), 62059263408)
        self.assertEqual(sum(k.endswith(".safetensors") for k in rows), 13)
        self.assertTrue(all(k.endswith((".json", ".model", ".safetensors")) for k in rows))


if __name__ == "__main__":
    unittest.main()
