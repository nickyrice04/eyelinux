# SPDX-License-Identifier: MIT
"""Compare Aurora GPU admission limits, host memory pressure and idle time on Linux."""
import argparse
import json
from pathlib import Path
import statistics
import struct
import sys
import time


# Byte counts from the pinned oQ8e checkpoint. Optional offline check below.
OQ8E = {"all": 62_053_446_266, "text": 37_193_812_506, "ngram": 23_040_516_096}
LEDGER = ("user_committed", "user_resident", "kernel_resident", "limit", "client_limit",
          "refused", "user_kept", "held_limit", "user_unreclaimable", "unreclaimable_limit",
          "client_unreclaimable_limit")
QUALITY = ("valid", "stale", "unsupported", "unavailable")
RUNTIME = ("active", "suspended", "suspending", "resuming", "unsupported", "error")


def payloads(table, prefix):
    totals = dict.fromkeys(OQ8E, 0)
    for name, row in table.items():
        start, end = row["data_offsets"]
        totals["all"] += end - start
        if name.startswith(prefix):
            totals["ngram"] += end - start
        elif name.startswith("language_model.") and ".indexer." not in name:
            totals["text"] += end - start
    return totals


def verify_layout(folder):
    # Reuse the project's size/index/header checks. Never import from the checkpoint.
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmarks/eyelinux/qwen4"))
    try:
        import checkpoint
        return payloads(checkpoint.inspect(folder), checkpoint.SHARDS) == OQ8E
    finally:
        sys.path.pop(0)


def read(path):
    try:
        return path.read_text(encoding="ascii").strip()
    except (OSError, UnicodeError):
        return ""


def number(value):
    if value and len(value) <= 20 and value.isascii() and value.isdecimal():
        n = int(value)
        if n < 1 << 64:
            return n
    return None


def fields(content):
    """Ambiguous rows are missing. The caller selects allowed keys and values."""
    result = {}
    for line in content.splitlines():
        pair = line.split()
        if pair:
            result[pair[0]] = pair[1] if len(pair) == 2 and pair[0] not in result else None
    return result


def allowance(memory):
    """Bounds for one fresh DRM client, following Aurora memacct.rs.

    Device accounting includes kernel bytes. Limits set to zero are disabled.
    An unknown limit or missing required usage makes the estimate unavailable.
    """
    limits = {}
    for key, charges in (("limit", ("user_committed", "kernel_resident")),
                         ("unreclaimable_limit", ("user_unreclaimable", "kernel_resident")),
                         ("client_limit", ()), ("client_unreclaimable_limit", ())):
        cap = memory.get(key)
        if cap is None:
            return {"status": "incomplete"}
        if cap:
            if any(memory.get(k) is None for k in charges):
                return {"status": "incomplete"}
            limits[key] = max(0, cap - sum(memory[k] for k in charges))
    if not limits:
        return {"status": "no_admission_limit"}
    free = min(limits.values())
    return {"status": "bounded", "bytes": free,
            "binding": [k for k, value in limits.items() if value == free],
            "after_all_bytes": free - OQ8E["all"],
            "after_text_bytes": free - OQ8E["text"]}


def gpu_device(root):
    devices = [p for p in root.glob("sys/class/drm/renderD*/device")
               if (p / "gpu_memory").is_file() or (p / "agx_stats").is_file()]
    return devices[0] if len(devices) == 1 else None


def gpu_snapshot(gpu):
    if gpu is None:
        return {}
    raw = fields(read(gpu / "gpu_memory"))
    memory = {k: number(raw.get(k)) for k in LEDGER}
    stats = fields(read(gpu / "agx_stats"))
    pm = gpu / "power"
    status = read(pm / "runtime_status")
    pstate = stats.get("pstate_status")
    return {
        "memory": memory,
        "new_client_unreclaimable": allowance(memory),
        "idle_off_delay_ms": number(read(gpu / "idle_off_delay_ms")),
        "runtime_status": status if status in RUNTIME else None,
        "active_ms": number(read(pm / "runtime_active_time")),
        "suspended_ms": number(read(pm / "runtime_suspended_time")),
        "busy_ns": number(stats.get("busy_ns")),
        "pstate_status": pstate if pstate in QUALITY else None,
        "achieved_hz": number(stats.get("achieved_frequency_hz")) if pstate == "valid" else None,
    }


def host_snapshot(root):
    proc = root / "proc"
    vm = fields(read(proc / "vmstat"))
    counters = {k: number(vm.get(k)) for k in ("pgmajfault", "workingset_refault_file")}
    for line in read(proc / "stat").splitlines():
        row = line.split()
        if len(row) >= 2 and row[0] in ("ctxt", "intr"):
            counters[row[0]] = number(row[1])
    for line in read(proc / "pressure/memory").splitlines():
        if line.startswith("some "):
            totals = [item[6:] for item in line.split() if item.startswith("total=")]
            counters["stall_us"] = number(totals[0]) if len(totals) == 1 else None
    panel = root / "sys/class/backlight/apple-panel-bl/brightness"
    external = [read(p) for p in root.glob("sys/class/power_supply/*/online")]
    counters["brightness"] = number(read(panel))
    counters["external"] = "1" in external if external and set(external) <= {"0", "1"} else None
    return counters


def total_power(root):
    labels = ("Total System Power", "SMC PSTR", "PSTR")
    paths = [p.with_name(p.name.replace("_label", "_input"))
             for p in root.glob("sys/class/hwmon/hwmon*/power*_label")
             if read(p.parent / "name") == "macsmc_hwmon" and read(p) in labels]
    return paths[0] if len(paths) == 1 else None


def delta(before, after, key):
    left, right = before.get(key), after.get(key)
    if left is not None and right is not None and right >= left:
        return right - left
    return None


def report(host, gpu, watts, seconds):
    start, end = gpu
    result = {
        "seconds": round(seconds, 3),
        "pstr_samples": len(watts),
        "pstr_median_w": round(statistics.median(watts), 3) if watts else None,
        "brightness": [h["brightness"] for h in host],
        "external": [h["external"] for h in host],
        "gpu_start": start,
        "gpu_end": end,
        "gpu_refusals": delta(start.get("memory", {}), end.get("memory", {}), "refused"),
        "gpu_busy_ns": delta(start, end, "busy_ns"),
        "gpu_runtime_active_ms": None,
        "gpu_runtime_suspended_ms": None,
        "host_delta": {k: delta(*host, k) for k in
                       ("ctxt", "intr", "stall_us", "pgmajfault", "workingset_refault_file")},
    }
    if all(s.get("runtime_status") in RUNTIME[:4] for s in gpu):
        for key in ("active_ms", "suspended_ms"):
            result["gpu_runtime_" + key] = delta(start, end, key)
    return result


def sample(root, seconds):
    power, device = total_power(root), gpu_device(root)
    watts = []
    host_start, gpu_start = host_snapshot(root), gpu_snapshot(device)
    start = time.monotonic()
    for i in range(seconds):
        time.sleep(max(0, start + i + 0.5 - time.monotonic()))
        if power:
            value = number(read(power))
            if value is not None:
                watts.append(value / 1_000_000)
    time.sleep(max(0, start + seconds - time.monotonic()))
    gpu_end, host_end = gpu_snapshot(device), host_snapshot(root)
    return report((host_start, host_end), (gpu_start, gpu_end), watts, time.monotonic() - start)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=20)
    parser.add_argument("--verify-layout", type=Path, metavar="MODEL",
                        help="check pinned tensor byte counts offline and exit")
    args = parser.parse_args()
    if args.verify_layout:
        try:
            matched = verify_layout(args.verify_layout)
        except (OSError, ValueError, KeyError, IndexError, TypeError, OverflowError, struct.error):
            matched = False
        if not matched:
            parser.error("could not validate pinned oQ8e layout")
        print(json.dumps(OQ8E, sort_keys=True))
        return
    if not sys.platform.startswith("linux"):
        parser.error("hardware sampling requires Linux")
    if not 1 <= args.seconds <= 120:
        parser.error("choose 1 to 120 seconds")
    print(json.dumps(sample(Path("/"), args.seconds), sort_keys=True))


if __name__ == "__main__":
    main()
