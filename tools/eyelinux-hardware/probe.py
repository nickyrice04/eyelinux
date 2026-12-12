# SPDX-License-Identifier: MIT
"""Compare Aurora GPU admission limits, host memory pressure and idle time on Linux."""
import argparse
import json
import os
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
             for hwmon in root.glob("sys/class/hwmon/hwmon*")
             if read(hwmon / "name") == "macsmc_hwmon"
             for p in hwmon.glob("power*_label") if read(p) in labels]
    return paths[0] if len(paths) == 1 and paths[0].is_file() else None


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


def switches(path):
    # Do not keep names, identifiers, paths or command lines in the report.
    try:
        data = fields((path / "status").read_bytes().decode("ascii", "replace"))
    except OSError:
        return {}
    return {key: number(data.get(key + "_ctxt_switches:"))
            for key in ("voluntary", "nonvoluntary")}


def tasks(root, pid):
    """Counters by thread and start tick. Discard partial or oversized samples."""
    result = {}
    try:
        with os.scandir(root / "proc" / str(pid) / "task") as entries:
            for entry in entries:
                if len(result) == 256:
                    return {}
                task = Path(entry.path)
                # Field 22 of stat is the start time. A task name may contain ')'.
                fields_after_comm = (task / "stat").read_bytes().rsplit(b") ", 1)[1].split()
                start = number(fields_after_comm[19].decode("ascii"))
                counts = switches(task)
                if start is None or not counts or None in counts.values():
                    return {}
                result[(task.name, start)] = counts
    except (OSError, IndexError, UnicodeError):
        return {}
    return result


def task_delta(before, after):
    if not before or before.keys() != after.keys():
        return None
    result = {"threads": len(before)}
    for key in ("voluntary", "nonvoluntary"):
        changes = [delta(before[t], after[t], key) for t in before]
        if None in changes:
            return None
        result[key] = sum(changes)
    return result


def sample(root, seconds, *, endpoints_only=False, task_pid=None, power=None):
    if endpoints_only:
        power = None
    elif power is None:
        power = total_power(root)
    device = gpu_device(root)
    watts = []
    sleeps = 0
    if task_pid is not None:
        before = tasks(root, task_pid)
    host_start, gpu_start = host_snapshot(root), gpu_snapshot(device)
    own = root / "proc/self"
    own_start = switches(own)
    start = time.monotonic()
    if power is not None:
        for i in range(seconds):
            remaining = start + i + 0.5 - time.monotonic()
            if remaining <= 0:
                continue  # Missed deadlines must not cause burst reads or sleep(0).
            time.sleep(remaining)
            sleeps += 1
            if time.monotonic() >= start + i + 1:
                continue
            raw = read(power)
            if not raw:
                break  # A removed or unreadable sensor cannot justify another wake.
            value = number(raw)
            if value is not None:
                watts.append(value / 1_000_000)
    remaining = start + seconds - time.monotonic()
    if remaining > 0:
        time.sleep(remaining)
        sleeps += 1
    own_end = switches(own)
    gpu_end, host_end = gpu_snapshot(device), host_snapshot(root)
    row = report((host_start, host_end), (gpu_start, gpu_end), watts, time.monotonic() - start)
    row["pstr_mode"] = "off" if endpoints_only else ("1Hz" if power else "unavailable")
    row["probe_sleeps"] = sleeps
    row["probe_voluntary_switches"] = delta(own_start, own_end, "voluntary")
    if task_pid is not None:
        row["task_switches"] = task_delta(before, tasks(root, task_pid))
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seconds", type=int, default=20)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--verify-layout", type=Path, metavar="MODEL",
                       help="check pinned tensor byte counts offline and exit")
    modes.add_argument("--endpoints-only", action="store_true",
                       help="read counters only at the endpoints, without SMC power polling")
    modes.add_argument("--compare-idle", action="store_true",
                       help="compare three equal windows with PSTR sampling on, off, then on")
    parser.add_argument("--task-pid", type=int, help="also count switches for a selected process")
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
    if args.task_pid is not None and args.task_pid < 1:
        parser.error("choose a positive process ID")
    root = Path("/")
    power = total_power(root) if args.compare_idle else None
    if args.compare_idle and power is None:
        parser.error("no unique PSTR rail to compare, use --endpoints-only")
    windows = (False, True, False) if args.compare_idle else (args.endpoints_only,)
    # Printing to the desktop during an A/B/A run could itself wake the compositor.
    rows = [sample(root, args.seconds, endpoints_only=off, task_pid=args.task_pid, power=power)
            for off in windows]
    for row in rows:
        print(json.dumps(row, sort_keys=True))


if __name__ == "__main__":
    main()
