#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bounded jobs with live, fail-closed read-only telemetry and synchronized markers."""
import json
import os
import contextlib
import math
from pathlib import Path
import re
import selectors
import signal
import subprocess as sp
import time


@contextlib.contextmanager
def interrupted():
    """Let finally blocks drain launched process groups on normal termination."""
    def terminate(signum, frame):
        raise SystemExit(128+signum)
    old={sig:signal.signal(sig,terminate) for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGHUP)}
    try:
        yield
    finally:
        for sig,handler in old.items():
            signal.signal(sig,handler)


def clock():
    # Python's time.monotonic() on Darwin uses a different origin!
    return time.clock_gettime(time.CLOCK_MONOTONIC)


def stop_process(child):
    if child and child.poll() is None:
        # Only our child, started in its own session. Stop descendants on timeout.
        try:
            os.killpg(child.pid, signal.SIGTERM)
            child.wait(timeout=2)
        except sp.TimeoutExpired:
            os.killpg(child.pid, signal.SIGKILL)
            child.wait(timeout=3)
        except ProcessLookupError:
            child.wait(timeout=3)


def qualified_thermal(sample):
    if sample.get("guard")=="ilinux-thermald":
        return (type(sample.get("daemon_C")) in (int,float) and 0 < sample["daemon_C"] < 85
                and type(sample.get("cap_mhz")) in (int,float) and 0 < sample["cap_mhz"] < 6000)
    return type(sample.get("thermal")) is int and sample["thermal"] in (0, 1)


def check(sample, limit, *, expected_ac=1):
    for key, low, high in (("TCMb", 0, limit), ("PSTR", 0, 250), ("dt", 0, 3.0)):
        v = sample.get(key)
        if type(v) not in (float, int) or not low < v < high:
            raise RuntimeError(f"guard {key}={v}")
    if (expected_ac not in (0,1) or type(sample.get("ac")) is not int
            or sample["ac"] != expected_ac):
        raise RuntimeError("power source unknown or changed")
    if not qualified_thermal(sample):
        raise RuntimeError("thermal state unknown, serious or critical")
    if not math.isfinite(sample["t"]) or abs(clock() - sample["t"]) > 2.5:
        raise RuntimeError("stale sample or wrong clock")


class Session:
    """One directory for one run. All traces, timing, stdout, stderr stay private."""

    def __init__(self, folder, sampler, *, deadline=None, ceiling=85, interval_ms=500):
        self.root = Path(folder)
        self.root.mkdir(mode=0o700, parents=True, exist_ok=False)
        self.sampler = list(map(str, sampler))
        self.limit = min(ceiling, 90)
        self.interval = interval_ms / 1000
        self.deadline = deadline
        self.child = None
        self.latest = {}
        self.meter = None
        self.selected = selectors.DefaultSelector()
        self.log = (self.root / "events.jsonl").open("x", buffering=1)
        self.sensor = (self.root / "samples.jsonl").open("x", buffering=1)
        self.buffers = {}
        self.markers = {}

    def mark(self, event, **kw):
        t = clock()
        self.log.write(json.dumps(dict(event=event, t=t, **kw), allow_nan=False) + "\n")
        return t

    def __enter__(self):
        try:
            self.meter = sp.Popen(self.sampler, stdout=sp.PIPE, start_new_session=True, bufsize=0)
            self.track(self.meter.stdout, "sampler")
            self.mark("open", interval=self.interval, ceiling=self.limit)
            self.poll(3.5)
            if not self.latest:
                raise RuntimeError("no initial telemetry")
            return self
        except BaseException:
            self.close()
            raise

    def track(self, pipe, name):
        self.selected.register(pipe, selectors.EVENT_READ, name)
        self.buffers[name] = b""

    def check_sample(self, sample):
        check(sample, self.limit)

    def poll(self, timeout):
        if self.deadline and time.time() >= self.deadline:
            raise RuntimeError("time budget reached")
        for key, _ in self.selected.select(max(0, min(timeout, 3.5))):
            chunk = os.read(key.fd, 65536)
            tag = key.data
            if not chunk:
                self.selected.unregister(key.fileobj)
                if tag == "sampler":
                    raise RuntimeError("meter stopped")
                if self.buffers[tag]:
                    raise RuntimeError("incomplete worker output")
                continue
            lines = (self.buffers[tag] + chunk).split(b"\n")
            self.buffers[tag] = lines.pop()
            for line in lines:
                msg = json.loads(line)
                if tag == "sampler":
                    self.sensor.write(line.decode() + "\n")
                    self.check_sample(msg)
                    if self.latest and not 0 < msg["t"]-self.latest["t"] <= 2*self.interval+.05:
                        raise RuntimeError("lost or out-of-order telemetry")
                    self.latest = msg
                else:
                    self.worker_output.write(line + b"\n")
                    if "event" in msg:
                        event = msg["event"]
                        self.markers[event] = self.mark("worker", name=self.name, phase=event)
        if self.latest and clock() - self.latest["t"] > max(2.5, 2.5 * self.interval):
            raise RuntimeError("meter unresponsive")

    def wait(self, duration):
        end = clock() + duration
        while clock() < end:
            self.poll(end - clock())

    def cool(self, threshold=62, minimum=3.0, timeout=150):
        start = clock()
        while clock() < start + minimum or self.latest["TCMb"] > threshold:
            if clock() - start >= timeout:
                raise RuntimeError("cooldown timeout")
            self.poll(1)

    def wait_for(self, event, until):
        while event not in self.markers:
            if clock() >= until:
                raise RuntimeError("worker did not reach " + event)
            if self.child.poll() is not None:
                # A producer can exit with several pipe buffers pending.
                # Read the complete result, including any final failure.
                if self.child.stdout not in self.selected.get_map():
                    raise RuntimeError("worker exited before " + event)
                self.poll(0.01)
                continue
            self.poll(min(1, until - clock()))
        return self.markers[event]

    def job(self, name, argv, *, tail=0, timeout=90, gate=False, env=None):
        """Run one explicitly selected binary. Optional line gate excludes loading and teardown."""
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", name):
            raise ValueError("invalid job name")
        start = clock()
        if self.deadline and time.time() + tail + timeout + 5 >= self.deadline:
            raise RuntimeError("insufficient budget for another job")
        self.name, self.markers = name, {}
        self.mark("launch", name=name, gate=gate, tail=tail)
        with (self.root/(name+".out")).open("xb") as out, (self.root/(name+".err")).open("xb") as err:
            self.worker_output = out
            self.child = sp.Popen(argv, start_new_session=True, bufsize=0, env=env,
                                  stdin=sp.PIPE if gate else sp.DEVNULL,
                                  stdout=sp.PIPE if gate else out, stderr=err)
            try:
                if gate:
                    self.track(self.child.stdout, "worker")
                    self.wait_for("ready", start + timeout)
                    self.wait(6.0)
                    self.child.stdin.write(b"go\n")
                    begin = self.wait_for("start", start + timeout)
                    end = self.wait_for("end", start + timeout)
                    self.wait(max(0, end + tail - clock()))
                    self.child.stdin.write(b"done\n")
                    self.wait_for("complete", end + tail + 10)
                else:
                    begin = start
                while self.child.poll() is None:
                    if clock() - start > timeout + tail:
                        raise RuntimeError("job timeout")
                    try:
                        self.child.wait(timeout=0.025)
                    except sp.TimeoutExpired:
                        self.poll(0)
                if self.child.returncode:
                    raise RuntimeError(f"{name} returned {self.child.returncode}")
                if not gate:
                    end = clock()
                    self.wait(tail)
                self.mark("done", name=name, start=begin, end=end, tail=tail)
                print(f"{name} {end-begin:.3f}s, now {self.latest['TCMb']:.1f}C",flush=True)
                self.wait(self.interval * 1.2)
            finally:
                stop_process(self.child)
                if gate:
                    try:
                        self.selected.unregister(self.child.stdout)
                    except KeyError:
                        pass
                    self.child.stdin.close()
                    self.child.stdout.close()
                self.child = None

    def close(self):
        stop_process(self.child)
        stop_process(self.meter)
        self.selected.close()
        if self.meter:
            self.meter.stdout.close()
        self.log.close()
        self.sensor.close()

    def __exit__(self, kind, value, traceback):
        try:
            self.mark("abort" if kind else "close", reason=str(value) if value else None)
        finally:
            self.close()
