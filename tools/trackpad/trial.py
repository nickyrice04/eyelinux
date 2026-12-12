#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Run one isolated, bounded Hyprland trackpad comparison, without config files."""
import argparse
from contextlib import contextmanager
import fcntl
import getpass
import json
import os
from pathlib import Path
import re
import secrets
import select
import stat
import struct
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from response import Response, require

PAD = 'apple-mtp-multi-touch'
CLICKS = {'touchpad.natural_scroll': False, 'touchpad.clickfinger_behavior': True,
          'touchpad.tap_to_click': False, 'touchpad.tap_and_drag': False,
          'touchpad.drag_3fg': 0, 'touchpad.drag_lock': 0, 'scroll_method': '2fg'}
CURVE = ('accel_profile', 'scroll_points')
SCOPE = ('sensitivity', 'touchpad.scroll_factor', 'follow_mouse',
         'touchpad.disable_while_typing', 'force_no_accel')
OPTIONS = (*CLICKS, *CURVE, *SCOPE)


def ipc(*args, raw=False):
    cmd = ['/usr/bin/hyprctl', *([] if raw else ['-j']), *args]
    result = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=3, text=True, check=True)
    if raw:
        require(result.stdout.strip() == 'ok', 'Hyprland declined the trial operation')
        return
    try:
        return json.loads(result.stdout)
    except json.JSONDecodeError:
        raise ValueError('Hyprland did not return JSON') from None


def option(key):
    row = ipc('getoption', 'input.' + key)
    values = [row[k] for k in ('int', 'bool', 'float', 'str') if k in row]
    require(len(values) == 1, 'Unrecognized option ' + key)
    return values[0]


def feedback(root=Path('/sys/module/hid_magicmouse/parameters')):
    """Read only the public driver controls. Pressure units are Linux-specific."""
    values = {}
    for key in ('press', 'press_threshold', 'release_threshold', 'deep_threshold',
                'deep_release_threshold', 'strength', 'deep_strength', 'deep_waveform'):
        try:
            text = (root / ('haptic_' + key)).read_text().strip()
        except OSError:
            continue
        if re.fullmatch(r'[YN]|[0-9]{1,5}', text):
            values[key] = text
    return values


def preflight():
    version = ipc('version')
    require(any(re.fullmatch(r'v?0\.57\.\d+', str(version.get(k, ''))) for k in ('version', 'tag')),
            'Review the trial against this Hyprland release')
    require(not ipc('configerrors'), 'Resolve existing Hyprland errors first')
    pointers = ipc('devices')['mice']
    require(len(pointers) == 1 and pointers[0]['name'] == PAD,
            'Use only the Apple MTP multi-touch pointer')
    require(pointers[0].get('scrollFactor') == -1, 'Device-specific scroll factor overrides the trial')
    screens = ipc('monitors')
    require(len(screens) == 1 and screens[0]['name'].startswith('eDP-') and
            screens[0]['width'] == 3456 and screens[0].get('transform', 0) == 0,
            'Use the native internal display alone')
    screen = screens[0]
    size = (screen['width'] / screen['scale'], screen['height'] / screen['scale'])
    settings = {key: option(key) for key in OPTIONS}
    require(not settings['force_no_accel'] and settings['accel_profile'] in ('', '[[EMPTY]]', 'adaptive')
            and settings['scroll_points'] in ('', '[[EMPTY]]'), 'Unexpected existing acceleration profile')
    return size, settings


def point_scale():
    """Read only the X-axis metadata for the named trackpad. Never stream events."""
    candidates = []
    for dev in Path('/sys/class/input').glob('event*'):
        if (re.fullmatch('event[0-9]+', dev.name) and
                (dev/'device/name').read_text().strip() == 'Apple MTP multi-touch'):
            candidates.append(dev)
    require(len(candidates) == 1, 'Expected one internal touchpad event node')
    dev = candidates[0]
    try:
        fd = os.open(Path('/dev/input') / dev.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except PermissionError:
        return None
    try:
        info = os.fstat(fd)
        require(stat.S_ISCHR(info.st_mode) and
                (dev/'dev').read_text().strip() == f'{os.major(info.st_rdev)}:{os.minor(info.st_rdev)}',
                'Input device changed')
        # ARM64 EVIOCGABS(ABS_MT_POSITION_X), struct input_absinfo.
        resolution = struct.unpack('=6i', fcntl.ioctl(fd, 0x80184575, bytes(24)))[5]
        require(50 <= resolution <= 160, 'Unexpected horizontal axis resolution')
        return resolution
    finally:
        os.close(fd)


def scripts(changes):
    require(changes and changes.keys() <= (CLICKS.keys() | set(CURVE)), 'Option outside trial')
    owner = secrets.token_hex(8)
    fields = []
    for name, value in changes.items():
        if name in CLICKS:
            require(value == CLICKS[name], 'Invalid input toggle')
        else:
            require(isinstance(value, str) and re.fullmatch(r'(custom )?[0-9. ]+', value),
                    'Unexpected curve characters')
        fields.append(f'["{name}"]={json.dumps(value)}')
    body = ' '.join(line.strip() for line in (HERE/'restore.lua').read_text().splitlines()
                    if not line.strip().startswith('--'))
    start = 'local owner="' + owner + '" local trial={' + ','.join(fields) + '} ' + body
    finish = ('if eyelinux_trackpad and eyelinux_trackpad.key == "' + owner +
              '" then eyelinux_trackpad.undo() end')
    return start, finish


@contextmanager
def temporary(target):
    size, original = preflight()
    changes = {k: v for k, v in target.items() if original[k] != v}
    require(changes, 'The selected settings already match')
    start, finish = scripts(changes)
    try:
        ipc('eval', start, raw=True)
        require(all(option(k) == v for k, v in changes.items()), 'Trial readback failed')
        yield size
    finally:
        try:
            ipc('eval', finish, raw=True)
            require(all(option(k) == original[k] for k in changes), 'Input changed during trial')
        except (ValueError, OSError, subprocess.SubprocessError):
            print('Could not verify restoration. Stop here. The compositor timer expires at 100 s.',
                  file=sys.stderr)
            raise
        print('Previous input values verified.')


def wait(prompt, seconds):
    print(prompt, flush=True)
    ready, _, _ = select.select([sys.stdin], [], [], seconds)
    if not ready or not sys.stdin.readline():
        raise ValueError('Input trial ended')
    time.sleep(.4)  # allow disable-while-typing to clear


def ruler_scale():
    # Match two independent response slopes. An ignored custom profile
    # should not pass both runs at the same physical speed.
    scales = []
    for factor in (.08, .16):
        with temporary({'accel_profile': f'custom 1 0 {factor}',
                        'scroll_points': '1 0 0.1'}) as (width, height):
            wait('Place the pointer in the left third of the screen and press Return.', 32)
            start = ipc('cursorpos')
            wait('Move one finger 20 mm right along a ruler, lift and press Return. Avoid edges.', 32)
            end = ipc('cursorpos')
            require(all(4 < pos['x'] < width-4 and 4 < pos['y'] < height-4 for pos in (start, end))
                    and abs(end['y'] - start['y']) < 20, 'Repeat without touching edges or drifting')
            scales.append((end['x'] - start['x']) / (factor * 20))
    require(min(scales) >= 50 and max(scales) <= 160 and max(scales) / min(scales) <= 1.08,
            'Strokes disagree or custom acceleration unsupported. No curve trial.')
    return sum(scales) / len(scales)


def run(mode):
    require(sys.platform == 'linux' and os.uname().machine == 'aarch64' and os.getuid() != 0,
            'Use your normal Linux ARM64 desktop account')
    size, state = preflight()
    print('Apple MTP touchpad · built-in panel · supported Hyprland release')
    print('Current input settings', {k: state[k] for k in (*SCOPE, *CLICKS)})
    if mode == 'check':
        print('Linux haptic settings (read only)', feedback() or 'unavailable')
        return
    require(sys.stdin.isatty() and sys.stdout.isatty(), 'Run in a separate local Terminal')
    print('No file changes. Keep external pointers disconnected. Avoid other settings changes.')
    print('Return ends each trial. A second rollback timer runs inside the compositor.')
    if mode == 'clicks':
        target = CLICKS
        task = 'Test two-finger right click, drag, typing and two-finger scroll.'
    else:
        response = Response.decode(getpass.getpass('Private Mac response code (hidden): '))
        units = point_scale()
        if units is None:
            print('Axis metadata unavailable. Use a ruler for two short flat-profile tests.')
            wait('Press Return to begin, or Ctrl-C to stop.', 60)
            units = ruler_scale()
        target = dict(zip(CURVE, response.custom(units, size[0])))
        task = 'Compare small target acquisition, fast travel, reversal and scrolling.'
    wait('Press Return to try the temporary settings, or Ctrl-C to stop.', 60)
    with temporary(target):
        wait(task + ' Press Return to restore within 75 seconds.', 75)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('check', 'clicks', 'curve'))
    try:
        run(parser.parse_args().mode)
    except (KeyboardInterrupt, EOFError):
        sys.exit('Trial interrupted.')
    except (ValueError, OSError, KeyError, TypeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc) if isinstance(exc, ValueError) else 'Cannot verify this session. Stop here.')
