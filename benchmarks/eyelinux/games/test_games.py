# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from compare_games import compare, MATCH, unique


def trial():
    return dict(game="fixture", game_version="1.0", scenario="loop A", preset="High",
                rt="off", scaling="native", framegen="off", sync_and_cap="off",
                power_mode="performance", meter="PSTR", frame_source="present intervals",
                resolution=[1920, 1080], power_source="AC", brightness_nits=180,
                os_version="macOS A", driver_version="Metal A", runtime_version="native A",
                frame_ms=[10] * 1000,
                power_samples=[[i / 2, [20, 21, 20, 19][i % 4]] for i in range(21)])


class Games(unittest.TestCase):
    def test_energy_and_tails(self):
        b = dict(trial(), os_version="Linux B", runtime_version="Proton B", driver_version="Mesa B",
                 frame_ms=[19] * 490 + [69] * 10)
        report = compare(trial(), b)
        self.assertEqual(report["reference"]["fps"], 100)
        self.assertEqual(report["candidate"]["total_W"], 20)
        self.assertEqual(report["candidate"]["p95_ms"], 19)
        self.assertEqual(report["candidate"]["p99_ms"], 69)
        self.assertAlmostEqual(report["candidate"]["low_1pct_fps"], 1000 / 69)
        self.assertEqual(report["candidate_over_reference"]["fps"], .5)
        self.assertEqual(report["candidate_over_reference"]["J_per_frame"], 2)

    def test_every_setting(self):
        for key in MATCH:
            b = trial()
            b[key] = {"resolution": [1280, 720], "power_source": "battery",
                      "brightness_nits": 100}.get(key, "different")
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                compare(trial(), b)

    def test_reject(self):
        for patch in (dict(frame_ms=[float("nan")] * 1000), dict(frame_ms=[True] * 1000),
                      dict(power_samples=trial()["power_samples"][:-4]), dict(driver_version=""),
                      dict(power_samples=[[i, 30] for i in range(11)]), dict(extra=1),
                      dict(frame_ms=[10.5] * 1000), dict(power_samples=[[0, 1]] * 20)):
            with self.assertRaises(ValueError):
                compare(trial(), dict(trial(), **patch))
        with self.assertRaises(ValueError):
            json.loads('{"rt":"on","rt":"off"}', object_pairs_hook=unique)


if __name__ == "__main__":
    unittest.main()
