# SPDX-License-Identifier: MIT
"""Sustained inference energy from total system power, including prompt and host work."""
import json
from pathlib import Path
import subprocess
import sys
import threading
import time


def linux_sensor(root=Path("/sys/class/hwmon")):
    for label in sorted(root.glob("hwmon*/power*_label")):
        if label.read_text().strip() in {"Total System Power", "SMC PSTR"}:
            return label.with_name(label.name.replace("_label", "_input"))
    raise RuntimeError("no PSTR total system sensor")


def integrate(samples, duration, tokens):
    if duration < 10 or tokens < 1 or len(samples) < 10:
        raise ValueError("insufficient energy window")
    if samples[0][0] > 1 or duration - samples[-1][0] > 1:
        raise ValueError("incomplete energy window")
    if any(not (0 < w < 500 and 0 <= t <= duration) for t, w in samples):
        raise ValueError("invalid power sample")
    area = samples[0][0] * samples[0][1] + (duration - samples[-1][0]) * samples[-1][1]
    for (t, w), (t1, w1) in zip(samples, samples[1:]):
        if not 0 < t1 - t <= 1:
            raise ValueError("power telemetry gap")
        area += .5 * (w + w1) * (t1 - t)
    if len(set(w for t, w in samples)) < 3:
        raise ValueError("stale sensor")
    return dict(total_W=round(area / duration, 3), J_per_output_token=round(area / tokens, 6),
                output_tokens=tokens, seconds=round(duration, 4), samples=len(samples))


def sustained(step, duration, smcread):
    """Repeat full requests. Reject any drift or incomplete time series."""
    if sys.platform == "darwin":
        if not smcread:
            raise ValueError("pass the path to the project smcread binary")
        def read():
            row = subprocess.check_output([str(smcread.resolve()), "PSTR"], timeout=1)
            return float(json.loads(row)["PSTR"])
    else:
        sensor = linux_sensor()

        def read():
            return int(sensor.read_text()) / 1e6

    reference = step()
    samples, errors = [], []
    stop = threading.Event()

    def sampler():
        try:
            while not stop.is_set():
                watts = read()
                samples.append((time.monotonic() - start, watts))
                stop.wait(.25)
        except Exception as exc:
            errors.append(exc)

    tokens = 0
    worker = threading.Thread(target=sampler)
    start = time.monotonic()
    worker.start()
    try:
        while time.monotonic() - start < duration and not errors:
            result = step()
            if result["output_sha256"] != reference["output_sha256"]:
                raise ValueError("output changed in sustained run")
            tokens += result["tokens_per_lane"] * result["batch"]
    finally:
        elapsed = time.monotonic() - start
        stop.set()
        worker.join()
    if errors:
        raise errors[0]
    return integrate([(t, w) for t, w in samples if t <= elapsed], elapsed, tokens)
