#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Unprivileged, read-only J716c desktop survey. Output uses only selected, non-identifying fields."""
import argparse
import json
from pathlib import Path
import platform
import re
import shutil
import statistics
import subprocess
import time


def read(path):
    try:
        return path.read_text().strip()
    except OSError:
        return ""


def number(path):
    try:
        return int(read(path))
    except ValueError:
        return None


def counter(root):
    result = {}
    for path in root.glob("devices/system/cpu/cpu[0-9]*/cpuidle/state*/time"):
        name = path.parent.name
        value = number(path)
        if value is not None:
            result[name] = result.get(name, 0) + value
    return result


def rails(root):
    names = {"Total System Power": "PSTR", "AC Input Power": "PDTR", "Heatpipe Power": "PHPC"}
    out = {}
    for p in root.glob("class/hwmon/hwmon*/power*_label"):
        name = read(p)
        key = names.get(name, name.removeprefix("SMC "))
        if re.fullmatch("P[A-Z0-9]{3}", key):
            out[key] = p.with_name(p.name.replace("_label", "_input"))
    return out


def summary(data):
    if not data:
        return {}
    return dict(n=len(data), mean=round(statistics.mean(data), 3),
                median=round(statistics.median(data), 3),
                low=round(min(data), 3), high=round(max(data), 3))


def disabled(system, kind, expected):
    # Resolve overrides in the same order as systemd, including drop-ins in /run.
    if system != Path("/"):
        return False
    try:
        lines = subprocess.check_output(["systemd-analyze", "cat-config", "systemd/" + kind + ".conf"],
                                        text=True, timeout=8, stderr=subprocess.DEVNULL).splitlines()
    except (OSError, subprocess.SubprocessError):
        return False
    values = {}
    section = ""
    for line in lines:
        line = line.strip()
        if line.startswith("["):
            section = line
        if section == ("[Sleep]" if kind == "sleep" else "[Login]") and "=" in line:
            k, v = line.split("=", 1)
            values[k.strip()] = v.strip()
    return all(values.get(k) == v for k, v in expected.items())


def inventory(system=Path("/")):
    root = system / "sys"
    fw = system / "usr/lib/firmware/apple"
    modules = system / "usr/lib/modules"
    cleanup = system / "etc/systemd/system/linux-modules-cleanup.service"
    backlight = root / "class/backlight/apple-panel-bl"
    policies = root / "devices/system/cpu/cpufreq"
    return dict(
        power=[read(s) for s in sorted(root.glob("class/power_supply/*/status"))],
        external=[number(s) for s in sorted(root.glob("class/power_supply/*/online"))],
        governors=sorted({read(p) for p in policies.glob("policy*/scaling_governor")}),
        idle=read(root / "devices/system/cpu/cpuidle/current_driver"),
        panel=[number(backlight / "brightness"), number(backlight / "max_brightness")],
        sleep_off=disabled(system, "sleep", {"AllowSuspend": "no"}),
        lid_off=disabled(system, "logind", {k: "ignore" for k in (
            "HandleLidSwitch", "HandleLidSwitchExternalPower", "HandleLidSwitchDocked")}),
        sleep_modes=read(root / "power/mem_sleep"), sleep_tests=read(root / "power/pm_test"),
        cleanup_mask=cleanup.is_symlink() and str(cleanup.readlink()) == "/dev/null",
        modules=[(modules / f"7.3.0-1-{v}-ARCH/modules.dep").is_file() for v in (51, 58)],
        avd_file=(fw / "avd-fw-v5-t2.bin").is_file(), als_file=(fw / "aop-als-cal.bin").is_file(),
        avd_bound=any((d / "driver").is_symlink() for d in root.glob("bus/platform/devices/*.avd")),
        als_input=any((d / "in_illuminance_input").exists() and read(d / "name") == "aop-sensors-als"
                      for d in root.glob("bus/iio/devices/iio:device*")),
        ane_nodes=len(list(root.glob("class/accel/accel[0-9]*"))),
        tools={p: bool(shutil.which(p)) for p in ("cc", "glslangValidator", "spirv-val", "vulkaninfo",
               "vainfo", "llama-bench", "llama-server", "FEXInterpreter", "muvm", "wine", "steam")})


def vulkan():
    if not shutil.which("vulkaninfo"):
        return {"status": "unavailable"}
    try:
        result = subprocess.run(["vulkaninfo"], capture_output=True, timeout=25, text=True,
                                errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return {"status": "unavailable"}
    if result.returncode:
        return {"status": "error"}
    return dict(status="listed", cooperative_matrix_extension="VK_KHR_cooperative_matrix " in result.stdout,
                matrix_feature=bool(re.search(r"\bcooperativeMatrix\s*=\s*true", result.stdout)),
                apple_gpu=bool(re.search(r"deviceName\s*=.*Apple", result.stdout)),
                software_present="llvmpipe" in result.stdout.lower())


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--seconds", type=int, default=65, choices=range(5, 181), metavar="5..180")
    args = ap.parse_args()
    if platform.system() != "Linux":
        ap.error("run on Linux")
    env = inventory()
    print(json.dumps(dict(bench="survey", kernel=platform.release(), **env)), flush=True)
    root = Path("/sys")
    sensors = rails(root)
    start = time.monotonic()
    before = counter(root)
    samples = {k: [] for k in sensors}
    for i in range(args.seconds):
        for name, p in sensors.items():
            micro = number(p)
            if micro is not None:
                samples[name].append(micro / 1e6)
        time.sleep(max(0, start + i + 1 - time.monotonic()))
    after = counter(root)
    elapsed = time.monotonic() - start
    power = {k: summary(v) for k, v in samples.items()}
    final = inventory()
    changed = [k for k in ("panel", "power", "external", "governors") if final[k] != env[k]]
    states = {k: round((v - before[k]) / 1e6 / elapsed, 2)
              for k, v in after.items() if k in before and v >= before[k]}
    print(json.dumps(dict(bench="idle", seconds=round(elapsed, 3), changed=changed,
                          mean_cores_per_idle_state=states, watts=power)))
    # Vulkan probing can wake the GPU, so it follows the idle interval.
    print(json.dumps(dict(bench="vulkan", **vulkan())))


if __name__ == "__main__":
    main()
