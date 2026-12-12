# SPDX-License-Identifier: MIT
"""Validate the checkpoint layout and optional offline inputs without GPU access."""
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract import EXPERTS, plan
import shaders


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


class OfflineShaders(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "verified"
        self.bundle = self.root / "build/astra-lab"
        self.bundle.mkdir(parents=True)
        # Use the actual checked-in source digests, and tiny stand-ins for
        # the four transfer files and SDK archive absent on a clean clone.
        for name in shaders.SOURCES:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes((shaders.ROOT / name).read_bytes())
        pins = {}
        for name in shaders.MODULES:
            data = name.encode()
            (self.bundle/name).write_bytes(data)
            pins[name] = hashlib.sha256(data).hexdigest()
        (self.bundle/"vulkan-headers.tar.gz").write_bytes(b"sdk")
        for change in (patch.object(shaders, "MODULES", pins),
                       patch.object(shaders, "SDK_PIN", hashlib.sha256(b"sdk").hexdigest()),
                       patch.object(shaders.shutil, "which", return_value=None)):
            change.start()
            self.addCleanup(change.stop)

    def test_verified_copy(self):
        shaders.stage(self.root, self.out)
        self.assertEqual({p.name for p in self.out.iterdir()}, set(shaders.MODULES))
        for name in shaders.MODULES:
            (self.bundle/name).write_bytes(b"changed after staging")
            self.assertEqual((self.out/name).read_bytes(), name.encode())

    def test_incomplete_or_altered_set(self):
        inputs = [self.root/name for name in shaders.SOURCES]
        inputs += list(self.bundle.iterdir())
        (self.bundle/"sha256sums").write_text(hashlib.sha256(b"other").hexdigest()+"  basic.spv\n")
        for path in inputs:
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(b"other")
                with self.assertRaises(ValueError):
                    shaders.stage(self.root, self.out)
                path.unlink()
                with self.assertRaises(FileNotFoundError):
                    shaders.stage(self.root, self.out)
                path.write_bytes(original)
                self.assertFalse(self.out.exists())

    def test_reject_symlink_and_failed_validation(self):
        path = self.bundle/"basic.spv"
        target = path.rename(self.root/"target")
        path.symlink_to(target)
        with self.assertRaises(OSError):
            shaders.stage(self.root, self.out)
        path.unlink()
        target.rename(path)
        with patch.object(shaders.shutil, "which", return_value="spirv-val"), \
                patch.object(subprocess, "run", side_effect=subprocess.CalledProcessError(1, "spirv-val")):
            with self.assertRaises(subprocess.CalledProcessError):
                shaders.stage(self.root, self.out)
        self.assertFalse(self.out.exists())


if __name__ == "__main__":
    unittest.main()
