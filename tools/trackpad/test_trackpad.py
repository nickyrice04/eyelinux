# SPDX-License-Identifier: MIT
"""Fixtures only. No live input, device, settings or host-specific tuning."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mac
import meter
from response import Response
import trial


class Model(unittest.TestCase):
    def setUp(self):
        self.curve = Response(1.1, .55, .08, 6, 17)

    def test_private_code(self):
        code = self.curve.encode()
        self.assertEqual(Response.decode(code.lower()), self.curve)
        for invalid in (code[1:], '', '0' * 10, 'a' * 10, '!"', ' '):
            with self.assertRaises(ValueError):
                Response.decode(invalid)

    def test_monotone_and_continuous(self):
        self.assertEqual(self.curve.velocity(0), 0)
        for knee in (6, 17):
            centre = knee * 120 * 25.4 / 67
            f = self.curve.velocity
            self.assertAlmostEqual(f(centre + .001) - f(centre), f(centre) - f(centre - .001))
        for speed in range(1008):
            self.assertGreater(self.curve.velocity(speed+1), self.curve.velocity(speed))

    def test_table_in_device_units(self):
        for res in (60, 100, 150):
            motion, scroll = self.curve.custom(res, 1728)
            entries = [float(s) for s in motion.split(' ')[1:]]
            self.assertEqual(len(entries), 65)
            self.assertAlmostEqual(entries[0], 5.25 * res / 1000)
            self.assertAlmostEqual(entries[17], self.curve.velocity(84), places=6)
            self.assertAlmostEqual(float(scroll.split()[-1]) * res * 25.4, .9 * .2968 * 1000, places=3)

    def test_refuse_bad_scales(self):
        for res, width in ((0, 1700), (50, 99999), (float('nan'), 1800)):
            with self.assertRaises(ValueError):
                self.curve.custom(res, width)

    def test_capture_prefers_exact_curve(self):
        prefs = dict(Clicking=False, TrackpadScroll=True, TrackpadRightClick=True,
                     TrackpadCornerSecondaryClick=0, TrackpadThreeFingerDrag=False,
                     Dragging=False, TrackpadHandResting=True)
        curve = dict(HIDAccelIndex=1, HIDAccelGainLinear=65536, HIDAccelGainParabolic=32768,
                     HIDAccelTangentSpeedLinear=6*65536, HIDAccelTangentSpeedParabolicRoot=16*65536)
        pad = dict(Product='Apple Internal Keyboard / Trackpad', HIDAccelCurves=[curve],
                   HIDPointerAccelerationType='HIDTrackpadAcceleration', HIDPointerReportRate=120,
                   HIDPointerResolution=400*65536, MultitouchPreferences=prefs)
        service = dict(HIDEventServiceProperties={'HIDTrackpadAcceleration': 1})
        other = dict(HIDEventServiceProperties={'HIDTrackpadAcceleration': 2})
        result, error = mac.capture([pad], [service], '0')
        self.assertEqual(error, 0)
        self.assertAlmostEqual(result.low, 1.)
        for pads, services, direction in (([], [service], '0'), ([pad], [service], '1'),
                                           ([pad], [other], '0'), ([pad], [service, other], '0')):
            with self.assertRaises(ValueError):
                mac.capture(pads, services, direction)

    def test_endpoint_comparison(self):
        self.assertAlmostEqual(meter.travel((52, 80), (252, 80), 2000), 10)
        for point in ((0, 80), (100, 106), (1999, 80), (52, 80)):
            with self.assertRaises(ValueError):
                meter.travel((52, 80), point, 2000)


class Session(unittest.TestCase):
    def test_haptics_only_allowlisted_scalars(self):
        data = {'haptic_press': 'Y\n', 'haptic_deep_threshold': '350\n',
                'haptic_private': '111', 'haptic_deep_waveform': 'unrecognized'}
        def fake_read(path):
            if path.name not in data:
                raise FileNotFoundError
            return data[path.name]
        with patch.object(Path, 'read_text', fake_read):
            self.assertEqual(trial.feedback(), {'press': 'Y', 'deep_threshold': '350'})

    def setUp(self):
        self.pointers = [dict(name=trial.PAD, scrollFactor=-1)]
        self.screen = dict(name='eDP-1', width=3456, height=2234, scale=2)
        self.settings = dict.fromkeys(trial.OPTIONS, False)
        self.settings.update(accel_profile='adaptive', scroll_points='', scroll_method='',
                             sensitivity=-.25, follow_mouse=0)
        self.settings['touchpad.scroll_factor'] = .26
        self.commands = []
        self.wrong = False
        self.active = False
        stub = patch.object(trial, 'ipc', self.mock)
        stub.start()
        self.addCleanup(stub.stop)

    def mock(self, op, *args, raw=False):
        if op == 'eval':
            self.assertTrue(raw)
            self.commands.append(args[0])
            self.active = args[0].startswith('local owner=')
            return
        if op == 'getoption':
            key = args[0].removeprefix('input.')
            if key == 'touchpad.clickfinger_behavior' and self.active and not self.wrong:
                return {'bool': True}
            return {'bool': self.settings[key]}
        return {'version': {'tag': 'v0.57.2'}, 'monitors': [self.screen], 'configerrors': [],
                'devices': {'mice': self.pointers}}[op]

    def test_preflight_does_not_write(self):
        self.assertEqual(trial.preflight()[0], (1728,1117))
        self.assertFalse(self.commands)

    def test_reject_mouse_force_click_and_external_display(self):
        for name in ('apple-mtp-multi-touch-force-click', 'fake', "foo'"):
            self.pointers[0]['name'] = name
            with self.assertRaises(ValueError):
                trial.preflight()
        self.pointers[0]['name'] = trial.PAD
        self.screen['name'] = 'DP-1'
        with self.assertRaises(ValueError):
            trial.preflight()
        self.assertFalse(self.commands)

    def test_underlying_profile_and_scope_unchanged(self):
        self.settings['accel_profile'] = 'custom 1 0 1'
        with self.assertRaises(ValueError):
            trial.preflight()
        self.settings['accel_profile'] = 'adaptive'
        with self.assertRaises(KeyboardInterrupt):
            with trial.temporary({'touchpad.clickfinger_behavior': True}):
                raise KeyboardInterrupt
        self.assertIn('hl.timer', self.commands[0])
        self.assertIn('undo()', self.commands[1])
        self.assertFalse(self.active)
        for immutable in trial.SCOPE:
            self.assertNotIn(immutable, self.commands[0])

    def test_wrong_readback_reverts(self):
        self.wrong = True
        with self.assertRaisesRegex(ValueError, 'readback'):
            with trial.temporary({'touchpad.clickfinger_behavior': True}):
                self.fail()
        self.assertFalse(self.active)

    def test_no_config_or_script_injection(self):
        for fields in ({'sensitivity': 0}, {'accel_profile': '"); os.execute("x")'},
                       {'touchpad.clickfinger_behavior': 'true'}):
            with self.assertRaises(ValueError):
                trial.scripts(fields)
