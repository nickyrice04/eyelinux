#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""J716c ALS-to-backlight control. Read-only unless started explicitly with --apply."""
import argparse
import json
import math
from pathlib import Path
import time


def target(lux):
    if not math.isfinite(lux) or not 0 <= lux <= 200000:
        raise ValueError("invalid lux")
    # Initial comfort curve, fractions of the panel range. Interpolate in log illuminance.
    knots = [(0, .07), (5, .12), (50, .28), (300, .50), (1500, .71), (12000, .95)]
    for (a, lo), (b, hi) in zip(knots, knots[1:]):
        if lux <= b:
            return lo + (hi - lo) * math.log((1 + lux) / (1 + a)) / math.log((1 + b) / (1 + a))
    return knots[-1][1]


class Control:
    def __init__(self):
        self.smooth = None
        self.hold_until = 0
        self.last = None
        self.samples = 0

    def step(self, now, lux, actual, maximum):
        if maximum <= 0 or not 0 <= actual <= maximum:
            raise ValueError("invalid backlight")
        goal = target(lux)
        self.smooth = goal if self.smooth is None else .8 * self.smooth + .2 * goal
        self.samples += 1
        if self.last is not None and actual != self.last:
            self.hold_until = now + 300
        self.last = actual
        gap = self.smooth - actual / maximum
        if self.samples >= 3 and now >= self.hold_until and abs(gap) > .035:
            self.last = round(actual + maximum * max(-.02, min(.04, gap)))
        return self.last


def run(root, apply, seconds):
    sensors = [d for d in (root / "bus/iio/devices").glob("iio:device*")
               if (d / "name").read_text().strip() == "aop-sensors-als"]
    if len(sensors) != 1:
        raise ValueError("expected one calibrated AOP light sensor")
    light = root / "class/backlight/apple-panel-bl"
    maximum = int((light / "max_brightness").read_text())
    brightness = light / "brightness"
    policy = Control()
    initial = int(brightness.read_text())
    end = time.monotonic() + seconds
    try:
        while time.monotonic() < end:
            lux = float((sensors[0] / "in_illuminance_input").read_text())
            actual = int(brightness.read_text())
            if not apply:
                policy.last = actual
            suggested = policy.step(time.monotonic(), lux, actual, maximum)
            if apply and suggested != actual and int(brightness.read_text()) == actual:
                brightness.write_text(str(suggested))
            print(json.dumps(dict(lux=lux, current=actual, target=suggested, apply=apply)), flush=True)
            time.sleep(1)
    finally:
        # Never undo a manual change or another controller's choice.
        if apply and policy.hold_until == 0 and int(brightness.read_text()) == policy.last:
            brightness.write_text(str(initial))


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--seconds", type=int, choices=range(1, 301), default=45, metavar="1..300")
    options = ap.parse_args()
    run(Path("/sys"), options.apply, options.seconds)
