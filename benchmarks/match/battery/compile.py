#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""A small serial edit/build/test cycle. Never run the disk or layout executables."""
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
from tempfile import TemporaryDirectory
import time

HERE = Path(__file__).resolve().parent
BENCH = HERE.parents[1]
SOURCES = (BENCH/'src/cpubench.c', BENCH/'src/membench.c',
           BENCH/'src/storbench.c', HERE.parent/'layout.c')
TESTS = ['stream_'+kind for kind in ('copy', 'scale', 'add', 'triad')]


def now():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def build():
    mac = sys.platform == 'darwin'
    if os.geteuid() == 0 or sys.platform not in ('darwin', 'linux'):
        raise SystemExit('Use an ordinary Mac or Linux account')
    compiler = 'clang' if mac else 'cc'
    cpu = '-mcpu=apple-m4' if mac else '-mcpu=native'
    temp = BENCH.parent/'build/match/tmp'
    if not temp.is_dir() or temp.is_symlink():
        raise SystemExit('Prepare match scratch first')
    env = dict(os.environ, TMPDIR=str(temp), CLANG_MODULE_CACHE_PATH=str(temp.parent/'clang-cache'))
    hashes = {src.name: hashlib.sha256(src.read_bytes()).hexdigest() for src in SOURCES}
    with TemporaryDirectory(dir=temp) as d:
        start = now()
        laps = []
        for src in SOURCES:
            t = now()
            target = Path(d)/src.stem
            sp.run([compiler, '-O3', cpu, '-pthread', src, '-o', target],
                   cwd=d, env=env, timeout=6, check=True)
            if not os.access(target, os.X_OK):
                raise ValueError('no executable')
            laps.append(now()-t)
        test = now()
        output = sp.check_output([Path(d)/'membench', 'stream', '-t', '1', '-m', '8', '-r', '3'],
                                 cwd=d, env=env, timeout=2)
        end = now()
        cases = [json.loads(row) for row in output.splitlines()]
        if ([x['test'] for x in cases] != TESTS
                or not all(x['threads'] == 1 and x['array_MiB'] == 8 and x['reps'] == 2 and
                           0 < x['worst'] <= x['median'] <= x['best'] for x in cases)):
            raise ValueError('unexpected STREAM results')
    print(json.dumps(dict(type='build', compiler=compiler, cpu=cpu, sources=hashes,
                          begin_ns=start, lap_ns=laps, test_ns=test, end_ns=end, checks=TESTS)))


if __name__ == '__main__':
    os.umask(0o077)
    build()
