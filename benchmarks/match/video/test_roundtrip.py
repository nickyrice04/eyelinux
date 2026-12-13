# SPDX-License-Identifier: MIT
"""Offline H.264 packet and frame accounting tests without platform libraries."""
import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location("roundtrip", Path(__file__).with_name("roundtrip.py"))
rt = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rt)

SPS = b"\x00\x00\x00\x01\x67\x64\x01"
PPS = b"\x00\x00\x00\x01\x68\x10"
IDR = b"\x00\x00\x01\x65\x20"
PRED = b"\x00\x00\x01\x41\x10"
SYNC = SPS + PPS + IDR


class RoundtripTest(unittest.TestCase):
    def test_annex_b_to_avcc(self):
        config, stats = rt.inspect([SYNC] + [PRED] * 29 + [SYNC])
        self.assertEqual(stats, dict(idr_frames=2, max_gop=30))
        self.assertEqual(config, {7: SPS[4:], 8: PPS[4:]})
        self.assertEqual(rt.avcc(rt.units(SYNC)), struct.pack(">I", 2) + IDR[3:])
        self.assertEqual(rt.avcc(rt.units(PRED)), struct.pack(">I", 2) + PRED[3:])

    def test_bad_streams(self):
        for packets in ([SPS + IDR], [PPS + IDR], [SPS + PPS], [SPS + PPS + PRED],
                        [SYNC, SPS + b"Z" + PPS + IDR], [SYNC] + [PRED] * 30,
                        [b"?" + SYNC], [b"\0\0\1"]):
            with self.assertRaises(ValueError):
                rt.inspect(packets)

    def test_mismatch(self):
        frames = [b"\x01" * 32, b"\x02" * 32]
        self.assertIsNone(rt.frame_result(frames, None)["ok"])
        self.assertTrue(rt.frame_result(frames, frames)["ok"])
        mismatch = rt.frame_result(frames, list(reversed(frames)))
        self.assertFalse(mismatch["ok"])
        self.assertEqual(mismatch["matched"], 0)
        self.assertEqual(mismatch["first_mismatch"], 0)
        with self.assertRaises(ValueError):
            rt.frame_result(frames, frames[:1])

    def test_bridge_abi_sizes(self):
        self.assertEqual(rt.av.Packet.data.offset, 24)
        self.assertEqual(rt.av.Packet.size.offset, 32)
        self.assertEqual(rt.av.Image.width.offset, 104)
        self.assertEqual(rt.av.Image.format.offset, 116)
        self.assertEqual(rt.av.Frame59.pict_type.offset, 124)
        self.assertEqual(rt.av.Frame60.pict_type.offset, 120)
        self.assertEqual(rt.av.Frame59.pts.offset, 136)
        self.assertEqual(rt.av.Frame60.pts.offset, 136)


if __name__ == "__main__":
    unittest.main()
