#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Owner-operated pointer travel comparison. No events, identifiers or files."""
import ctypes as c
from pathlib import Path
import statistics
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from response import require


def reader():
    if sys.platform == 'linux':
        from trial import ipc
        displays = ipc('monitors')
        require(len(displays) == 1 and displays[0]['name'].startswith('eDP-'),
                'Use just the laptop display')
        panel = displays[0]

        def endpoint():
            point = ipc('cursorpos')
            return point['x'] - panel['x'], point['y'] - panel['y']

        return endpoint, panel['width'] / panel['scale']
    require(sys.platform == 'darwin', 'Expected macOS or Linux')

    class Point(c.Structure):
        _fields_ = [('x', c.c_double), ('y', c.c_double)]

    cg = c.CDLL('/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics')
    cf = c.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    cg.CGMainDisplayID.restype = c.c_uint32
    cg.CGEventCreate.restype = c.c_void_p
    cg.CGEventGetLocation.restype = Point
    cg.CGEventGetLocation.argtypes = [c.c_void_p]
    cf.CFRelease.argtypes = [c.c_void_p]
    panel = cg.CGMainDisplayID()
    require(panel and cg.CGDisplayIsBuiltin(panel) == 1, 'Use the built-in display as primary')

    def endpoint():
        event = cg.CGEventCreate(None)
        require(event, 'Cursor position unavailable')
        try:
            point = cg.CGEventGetLocation(event)
            return point.x, point.y
        finally:
            cf.CFRelease(event)

    return endpoint, cg.CGDisplayPixelsWide(panel)


def travel(start, end, width):
    dx = end[0] - start[0]
    require(5 < start[0] < end[0] < width - 5 and abs(end[1] - start[1]) < dx / 5,
            'Repeat the run without drifting or touching an edge')
    return 100 * dx / width


def main():
    require(sys.stdin.isatty(), 'Run in a separate owner Terminal')
    endpoint, width = reader()
    print('Measure a 20 mm horizontal stroke with a ruler. Keep your finger off the pad while typing.')
    print('Only the two endpoints per stroke are sampled. No data is saved.')
    for cue in ('slow, about one second', 'quick, about a tenth of a second'):
        widths = []
        for repeat in range(3):
            input(f'{cue} ({repeat+1}/3) · Place the pointer left of centre. Press Return and wait. ')
            time.sleep(.6)
            start = endpoint()
            input('Move 20 mm right, lift, then press Return. ')
            widths.append(travel(start, endpoint(), width))
        print(f'{cue} · median {statistics.median(widths):.1f}% of display width '
              f'· range {min(widths):.1f}–{max(widths):.1f}%')


if __name__ == '__main__':
    try:
        main()
    except (ValueError, KeyboardInterrupt, EOFError, KeyError, OSError) as exc:
        sys.exit(str(exc) if isinstance(exc, ValueError) else 'Meter stopped.')
