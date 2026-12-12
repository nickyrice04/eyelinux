# SPDX-License-Identifier: MIT
"""Exercise the two loader reads independently of the firmware."""
import unittest

from early import logo_record


class LogoRecord(unittest.TestCase):
    def test_center_is_black_at_both_pixel_densities(self):
        record = logo_record()
        self.assertEqual(record[:16], b'aura_logo_256128')
        for offset, side in ((16, 256), (262160, 128)):
            rgba = record[offset:offset + side * side * 4]
            self.assertEqual(len(rgba), side * side * 4)
            self.assertEqual(rgba[3::4], bytes([255]) * (side * side))
            for channel in range(3):
                self.assertFalse(any(rgba[channel::4]))

    def test_payload_scanner_reaches_boot_lines(self):
        lines = b'boot=fixture\nchosen.bootargs=fixture\n'
        payload = logo_record() + lines
        # Aura tests for a Linux image before testing for a custom logo.
        self.assertNotEqual(payload[0x38:0x3c], b'ARM\x64')
        self.assertEqual(payload[327696:], lines)
