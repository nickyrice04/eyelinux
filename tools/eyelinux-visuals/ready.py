# SPDX-License-Identifier: MIT
"""Bounded, read-only Hyprland probe for the post-login splash bridge."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import time


def resume_pose(theme):
    """Return the last contiguous PNG read by Plymouth in this boot's tmpfs.

    ExecStartPre sets access times to 1s. The unused five duplicate frames
    must still have that value. Reject missing, preloaded or ambiguous data.
    This is a decode boundary, not evidence of a physical screen refresh.
    """
    try:
        consumed = [(theme / f"frame-{n}.png").stat().st_atime_ns != 1_000_000_000
                    for n in range(201)]
    except OSError:
        return 0
    count = sum(consumed)
    if count > 196 or not all(consumed[:count]):
        return 0
    return max(0, count - 1)


def positive(value):
    return type(value) in (int, float) and 0 < value < math.inf


def desktop(layers, screen):
    """Return only the mapped wallpaper/bar geometry, or None during startup."""
    try:
        levels = layers[screen]["levels"]
        geometry = {}
        for level, items in levels.items():
            for item in items:
                name = item.get("namespace")
                if name not in ("omarchy-background", "omarchy-bar"):
                    continue
                if not all(positive(item[k]) for k in ("w", "h")):
                    continue
                # BackgroundIntro.qml uses the same namespace for its startup
                # overlay and theme cover. Never spend the zoom behind either.
                if name == "omarchy-background" and level != "0":
                    return None
                if not positive(item.get("alpha", 1)):
                    continue
                if name in geometry:
                    return None  # Remapping a panel. Wait for one stable pair.
                geometry[name] = (item["w"], item["h"])
        return geometry if len(geometry) == 2 else None
    except (TypeError, AttributeError, KeyError):
        return None


def visible(layers, screen):
    return desktop(layers, screen) is not None


def bar_state(layers, screen):
    """Let Focus sit over the bar only when no other prompt is mapped."""
    levels = layers.get(screen, {}).get("levels", {})
    allowed = {"omarchy-bar", "omarchy-dock", "omarchy-notifications",
               "omarchy-background", "eyelinux-handoff"}
    for level in ("2", "3"):
        for item in levels.get(level, []):
            if item.get("namespace") not in allowed:
                return "interrupted"
    if any(item.get("namespace") == "omarchy-bar" and positive(item.get("w"))
           and positive(item.get("h")) for item in levels.get("2", [])):
        return "mapped"
    return "pending"


def wait(screen, notify=None):
    if not screen:
        return 1
    previous = None
    announced = False
    deadline = time.monotonic() + 5
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            r = subprocess.run(["hyprctl", "-j", "layers"], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, check=True, timeout=min(.3, remaining))
            layers = json.loads(r.stdout)
            state = bar_state(layers, screen)
            if state == "interrupted":
                return 2
            if notify and not announced and state == "mapped":
                notify()
                announced = True
            current = desktop(layers, screen) if state == "mapped" else None
            if current and current == previous and time.monotonic() < deadline:
                return 0
            previous = current
        except (TypeError, AttributeError, ValueError, subprocess.SubprocessError):
            previous = None
        except OSError:
            return 1
        time.sleep(max(0, min(.12, deadline - time.monotonic())))
    return 1


if __name__ == "__main__":
    if os.getenv("EYELINUX_FOCUS") == "1":
        print("resume", resume_pose(Path(__file__).parent / "theme"), flush=True)
    sys.exit(wait(sys.argv[1], lambda: print("bar", flush=True)) if len(sys.argv) == 2 else 2)
