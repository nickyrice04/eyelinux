#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Owner-only local response code from explicitly scoped, read-only HID queries."""
import ctypes
from pathlib import Path
import plistlib
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from response import Response, require


def registry(*args):
    return plistlib.loads(subprocess.check_output(
        ['/usr/sbin/ioreg', '-arl', *args], stderr=subprocess.DEVNULL, timeout=8))


def capture(devices, services, natural):
    pads = [d for d in devices if d.get('Product') == 'Apple Internal Keyboard / Trackpad'
            and d.get('HIDPointerAccelerationType') == 'HIDTrackpadAcceleration']
    require(len(pads) == 1, 'Expected just the built-in trackpad')
    pad = pads[0]
    require(pad.get('HIDPointerReportRate') == 120 and pad.get('HIDPointerResolution') == 400 << 16,
            'Pointer report mode changed')
    prefs = pad['MultitouchPreferences']
    expected = {'Clicking': False, 'TrackpadScroll': True, 'TrackpadRightClick': True,
                'TrackpadCornerSecondaryClick': 0, 'TrackpadThreeFingerDrag': False,
                'Dragging': False, 'TrackpadHandResting': True}
    require(natural == '0' and all(prefs.get(k) == v for k, v in expected.items()),
            'Mac click or scrolling preferences changed. Review the trial first.')
    properties = [s['HIDEventServiceProperties'] for s in services
                  if 'HIDTrackpadAcceleration' in s.get('HIDEventServiceProperties', {})]
    indices = {p['HIDTrackpadAcceleration'] for p in properties}
    require(len(indices) == 1 and all(p.get('HIDPointerAccelerationMultiplier', 65536) == 65536
                                         for p in [pad, *properties]),
            'Unresolved acceleration index or multiplier')
    curves = [c for c in pad['HIDAccelCurves'] if c['HIDAccelIndex'] in indices]
    require(len(curves) == 1 and not curves[0].get('HIDAccelGainQuartic'),
            'Expected one directly selected linear, quadratic or cubic curve')
    row = curves[0]
    result = Response(*(row.get('HIDAccel' + field, 0) / 65536 for field in
                        ('GainLinear', 'GainParabolic', 'GainCubic',
                         'TangentSpeedLinear', 'TangentSpeedParabolicRoot')))
    compressed = Response.decode(result.encode())
    error = max(abs(compressed.velocity(v) / result.velocity(v) - 1) for v in range(1, 1009))
    require(error < .005, 'Response precision loss exceeds the allowed range')
    return compressed, error


def main():
    require(sys.platform == 'darwin', 'Use this on macOS')
    cg = ctypes.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    cg.CGMainDisplayID.restype = ctypes.c_uint32
    panel = cg.CGMainDisplayID()
    require(panel and cg.CGDisplayIsBuiltin(panel) == 1 and cg.CGDisplayPixelsWide(panel) == 1728,
            'Expected the 1728-point internal display as primary')
    natural = subprocess.check_output(['/usr/bin/defaults', 'read', '-g', 'com.apple.swipescrolldirection'],
                                      text=True, timeout=5).strip()
    response, error = capture(registry('-c', 'AppleMultitouchDevice'),
                              registry('-k', 'HIDEventServiceProperties', '-d', '1'), natural)
    print('Eyelinux  •  Private trackpad trial')
    print('Copy the following local code by hand for the Linux curve trial.')
    print('Keep it out of chat, logs and Git. It contains only tuning values and a checksum.')
    print(response.encode())
    print('120 Hz · 400 counts/inch · 1728 logical points · physical click · natural scroll off')
    print(f'Code rounding changes the continuous model by at most {error:.3%} at integer speeds.')
    print('This is a model. Check actual pointer travel on both systems.')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyError, OSError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc) if isinstance(exc, ValueError) else 'Local profile unavailable')
