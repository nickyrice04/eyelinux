# SPDX-License-Identifier: MIT
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import linux_idle as idle


class Listening(unittest.TestCase):
    def test_unknown_supply_is_not_battery(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with self.assertRaises(ValueError):
                idle.power(root)
            for state, expected in (("0", "battery"), ("1", "ac")):
                folder = root / state
                folder.mkdir()
                (folder / "online").write_text(state)
                self.assertEqual(idle.power(root), expected)
            (folder / "online").write_text("unknown")
            with self.assertRaises(ValueError):
                idle.power(root)

    def test_only_released_and_idle(self):
        line = "speakerguardd-session: granted=0 links=1 carrier=1 play=0 report=ok"
        for text in (line, line.replace("granted=0", "granted=1"), line.replace("play=0", "play=1"),
                     line.replace("report=ok", "report=unwritable"), "unknown"):
            data = json.dumps({"MESSAGE": text, "__MONOTONIC_TIMESTAMP": "38", "_BOOT_ID": "private"})
            with patch.object(idle, "read", side_effect=["", "", data]):
                if text == line:
                    self.assertEqual(idle.idle_report(), 38)
                else:
                    with self.assertRaises(ValueError):
                        idle.idle_report()

    @patch.object(idle.time, "sleep")
    @patch.object(idle, "power", return_value="ac")
    @patch.object(idle, "idle_report")
    @patch("sys.stdout", new_callable=io.StringIO)
    def test_reject_even_a_brief_change(self, output, report, power, sleep):
        report.side_effect = [17, 19]
        with self.assertRaises(ValueError):
            idle.check("ac")
        report.side_effect = [19]
        power.side_effect = ["ac", "battery"]
        with self.assertRaises(ValueError):
            idle.check("ac")
        self.assertNotIn("stable", output.getvalue())
        report.side_effect = [19, 19]
        power.side_effect = None
        idle.check("ac")
        self.assertIn("stable", output.getvalue())
