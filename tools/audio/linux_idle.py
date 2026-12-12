#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate one listening interval against power and the existing speaker session log."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


UNIT = "speakerguardd-v2-session.service"
STATE = re.compile(r"speakerguardd-session: granted=([01]) links=[01] carrier=[01] play=([01]) report=ok")


def read(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=5).stdout.strip()


def power(root=Path("/sys/class/power_supply")):
    flags = {p.read_text().strip() for p in root.glob("*/online")}
    if not flags or flags - {"0", "1"}:
        raise ValueError
    return "ac" if "1" in flags else "battery"


def idle_report():
    # A state line appears on change. Never print any raw journal entry or identifier.
    read("/usr/bin/systemctl", "is-active", "--quiet", "speakerguardd-v2.service")
    read("/usr/bin/systemctl", "--user", "is-active", "--quiet", UNIT)
    entry = json.loads(read("/usr/bin/journalctl", "--user", "-b", "-u", UNIT, "--invocation=0",
                            "-q", "--no-pager", "-n", "1", "--grep=^speakerguardd-session: granted=",
                            "-o", "json", "--output-fields=MESSAGE"))
    match = STATE.fullmatch(entry["MESSAGE"])
    if not match or match.groups() != ("0", "0"):
        raise ValueError
    return int(entry["__MONOTONIC_TIMESTAMP"])


def check(expected):
    before = idle_report()
    if power() != expected:
        raise ValueError
    print("Listen for 15 seconds from the same position. The microphone stays off.", flush=True)
    for _ in range(15):
        time.sleep(1)
        if power() != expected:
            raise ValueError
    if idle_report() != before:
        raise ValueError
    print(f"{expected.upper()} stable in samples. Last session report unchanged, no grant or play.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("supply", choices=("ac", "battery"))
    args = parser.parse_args()
    if sys.platform != "linux" or os.geteuid() == 0:
        sys.exit("Use the ordinary Linux desktop account.")
    try:
        check(args.supply)
    except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
        sys.exit("Skip this interval. Power, speaker state or journal evidence changed or was unavailable.")
