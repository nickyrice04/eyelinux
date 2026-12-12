# SPDX-License-Identifier: MIT
"""No EFI access, Apple code or real credentials in this suite."""
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import zlib

import lab_crypto as crypto
import private_lab as lab
import stage
import focus
import study


class PrivateTransfer(unittest.TestCase):
    def test_retry_and_portable_phrase(self):
        tty = io.StringIO()
        first = "cafe\u0301 – synthetic test"
        second = "café – synthetic test"
        with patch.object(lab.getpass, "getpass", side_effect=["", " ", "bad\tcontrol",
                          "placeholder", "does not match", first, second]):
            secret = lab.read_phrase(tty, True)
        with patch.object(lab.getpass, "getpass", return_value=second):
            self.assertEqual(lab.read_phrase(tty, False), secret)
        self.assertNotIn("placeholder", tty.getvalue())
        self.assertNotIn("synthetic test", tty.getvalue())

    def test_existing_ascii_phrase(self):
        with patch.object(lab.getpass, "getpass", return_value="test data only"):
            tty = io.StringIO()
            self.assertEqual(lab.read_phrase(tty, True), b"test data only")
            self.assertIn("longer phrase", tty.getvalue())
            self.assertEqual(lab.read_phrase(tty, False), b"test data only")

    def test_report_contains_only_fixed_counts(self):
        sample = [{"ok":True, "pseudo_code":"int allocate_secret() { wait(); wait(); commit(); }"},
                  {"ok":True, "pseudo_code":"void task() { memcpy(); }"},
                  {"ok":False, "pseudo_code":"int task() { retain(); }"}]
        self.assertEqual(study.observations(sample),
                         dict(sync=1, submission=1, movement=1, allocation=0, power=0))

    def test_vector(self):
        # AES-256-GCM, one all-zero block, zero nonce and no associated data.
        try:
            blob = crypto.cipher(bytes(16), bytes(32), bytes(12))
        except OSError as error:
            self.skipTest(f"Optional local libcrypto unavailable: {error.errno}")
        self.assertEqual(blob.hex(), "cea7403d4d606b6e074ec5d3baf39d18d0d1c8a799996bf0265b98b5d48ab919")
        self.assertEqual(crypto.cipher(blob[:-16], bytes(32), bytes(12), blob[-16:]), bytes(16))
        with self.assertRaises(ValueError):
            crypto.cipher(blob[:-16], bytes(32), bytes(12), bytes(16))

    def test_fixed_records(self):
        inputs = {"test.macho": bytes.fromhex("cffaedfe0c000001"), "fixture": b"fixture"}
        with patch.object(lab, "NAMES", tuple(inputs)), patch.object(lab, "PINS", {"fixture":lab.digest(b"fixture")}):
            stream = lab.pack(inputs)
            self.assertEqual(lab.unpack(stream), inputs)
            for wrong in (stream[:-2], stream + b"tail", zlib.compress(bytes(128))):
                with self.assertRaises(ValueError):
                    lab.unpack(wrong)
            for wrong in ({**inputs, "../extra": b"bad"}, {**inputs, "fixture": b"change"},
                          {**inputs, "test.macho": b"foreign"}):
                with self.assertRaises(ValueError):
                    lab.pack(wrong)
            with tempfile.TemporaryDirectory() as temp, patch.object(crypto, "unseal", return_value=stream):
                dest = Path(temp) / "local"
                lab.install(None, None, dest)
                self.assertEqual(dest.stat().st_mode & 0o777, 0o700)
                self.assertEqual((dest / "fixture").stat().st_mode & 0o777, 0o400)
                with self.assertRaises(ValueError):
                    lab.install(None, None, dest)

    def test_no_publish_on_failed_authentication(self):
        with tempfile.TemporaryDirectory() as temp:
            dest = Path(temp) / "local"
            with self.assertRaises(ValueError):
                lab.install(bytes(55), b"synthetic test", dest)
            self.assertFalse(dest.exists())

    def test_trial_publication_includes_lab(self):
        with tempfile.TemporaryDirectory() as temp:
            esp = Path(temp)
            (esp / "aurora").mkdir()
            files = {focus.IMAGE:b"image", focus.TRIAL:b"stage", lab.NAME:b"sealed"}
            order = []
            def write(path, data):
                order.append(str(path.relative_to(esp)))
                with path.open("xb") as out:
                    out.write(data)
            stage.arm(esp, files, write)
            self.assertEqual(order, [*files, stage.MARK])
            stage.verified(esp, files)
            (esp / lab.NAME).write_bytes(b"broken")
            with self.assertRaises(ValueError):
                stage.verified(esp, files)
            stage.cancel(esp, os.unlink)
            with self.assertRaises(ValueError):
                stage.arm(esp, files, write)
            self.assertEqual(stage.status(esp), "clear")
