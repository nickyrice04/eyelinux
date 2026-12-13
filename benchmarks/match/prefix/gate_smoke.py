#!/usr/bin/env python3
"""One bounded, untimed integration check of the energy-controller handshake."""

import importlib.util
import io
import json
from pathlib import Path
import signal
import subprocess
import sys


spec = importlib.util.spec_from_file_location("report", Path(__file__).with_name("report.py"))
report = importlib.util.module_from_spec(spec)
spec.loader.exec_module(report)


def timeout(_signum, _frame):
    raise TimeoutError("gate test timed out")


def check(executable, fixture):
    result = []
    with subprocess.Popen([executable, fixture, "reuse", "1", "--gate"], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as child:
        def receive(name):
            line = child.stdout.readline(4097)
            if not line or len(line) > 4096 or json.loads(line)["event"] != name:
                raise ValueError(f"missing {name} marker")
            result.append(line)

        def respond(text):
            child.stdin.write(text + "\n")
            child.stdin.flush()

        signal.signal(signal.SIGALRM, timeout)
        signal.alarm(45)
        try:
            receive("ready")
            respond("go")
            receive("start")
            receive("end")
            receive("group")
            respond("done")
            receive("complete")
            if child.stdout.readline() or child.wait():
                raise ValueError("extra output or child failure")
        finally:
            signal.alarm(0)
            if child.poll() is None:
                child.kill()
    text = "".join(result)
    header, _ = report.read_run(io.StringIO(text))
    if header["mode"] != "reuse" or header["groups"] != 1:
        raise ValueError("wrong test configuration")
    return text


if __name__ == "__main__":
    if len(sys.argv) != 4:
        sys.exit("usage: gate_smoke.py llama-prefix fixture.gguf fresh-output.jsonl")
    data = check(sys.argv[1], sys.argv[2])
    with open(sys.argv[3], "x", encoding="utf-8") as out:
        out.write(data)
    print("Passed bounded reuse handshake and reference validation.")
