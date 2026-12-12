"""Bounded, read-only Hyprland probe for the post-login splash bridge."""
import json
import subprocess
import sys
import time


def visible(layers, screen):
    """Require a mapped bar and background on the same output as the splash."""
    try:
        levels = layers[screen]["levels"]
        names = {item["namespace"] for items in levels.values() for item in items
                 if item.get("w",0) > 0 and item.get("h",0) > 0}
    except (TypeError, AttributeError, KeyError):
        return False
    return "omarchy-background" in names and "omarchy-bar" in names


def wait(screen):
    stable = 0
    deadline = time.monotonic()+5
    while time.monotonic() < deadline:
        try:
            r = subprocess.run(["hyprctl","-j","layers"], stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, check=True, timeout=.3)
            stable = stable+1 if visible(json.loads(r.stdout),screen) else 0
            if stable == 2:
                return 0
        except (ValueError, subprocess.SubprocessError):
            stable = 0
        except OSError:
            break
        time.sleep(.12)
    return 1


if __name__ == "__main__":
    sys.exit(wait(sys.argv[1]) if len(sys.argv)==2 else 2)
