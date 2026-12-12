from pathlib import Path
import tempfile
import unittest
import backlight
import peripherals
import survey


class Lab(unittest.TestCase):
    def test_calibration_unique(self):
        node = {"CalibrationData": bytes(range(193))}
        self.assertEqual(peripherals.calibration([{"IORegistryEntryChildren": [node]}]), bytes(range(193)))
        for case in ([], [node, node], [{"CalibrationData": b"x"}], [{"CalibrationData": bytes(193)}]):
            with self.assertRaises(ValueError):
                peripherals.calibration(case)

    def test_firmware_pin(self):
        with self.assertRaises(ValueError):
            peripherals.firmware(b"not our package")

    def test_curve(self):
        values = [backlight.target(i) for i in (0, 5, 50, 300, 900, 12000, 200000)]
        self.assertEqual(values, sorted(values))
        for bad in (-1, float("nan"), float("inf"), 1e9):
            with self.assertRaises(ValueError):
                backlight.target(bad)

    def test_override_and_limits(self):
        policy = backlight.Control()
        self.assertEqual([policy.step(i, 50000, 300, 600) for i in range(3)], [300, 300, 324])
        self.assertEqual(policy.step(3, 50000, 200, 600), 200)
        self.assertEqual(policy.step(300, 50000, 200, 600), 200)
        self.assertEqual(policy.step(304, 50000, 200, 600), 224)

    def test_power(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work)
            d = root / "class/hwmon/hwmon2"
            d.mkdir(parents=True)
            for i, v in enumerate(["SMC PDBR", "Total System Power", "other"]):
                (d / f"power{i}_label").write_text(v)
            self.assertEqual(set(survey.rails(root)), {"PDBR", "PSTR"})
            self.assertFalse(survey.inventory(root)["cleanup_mask"])
            self.assertEqual(survey.summary([1, 1, 4])["mean"], 2)
