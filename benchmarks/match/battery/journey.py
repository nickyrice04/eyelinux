#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One 90-minute, guarded, screen-on discharge observation. No power policy edits."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess as sp
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from measure import Session, check, clock, interrupted, stop_process
from desktop import inspect_power, metadata
from linux import exclusive
from series import BIN, OUT, ROOT
from windows import need

STAGE = OUT/'battery90'
CLIP = '5775106d52be631455a47784ffcb86746962e91fd123a037507d003769665794'
PLAN = (('quiet', 900), ('web', 900), ('video', 900), ('build', 600),
        ('seymour', 900), ('mixed', 600), ('recovery', 600))
LIMIT = 85
TOTAL = sum(length for _, length in PLAN)


class Discharge(Session):
    def check_sample(self, sample):
        check(sample, self.limit, expected_ac=0)
        inspect_power(sample, 0)

    def until(self, target):
        while clock() < target:
            self.poll(target-clock())

    def slot(self, name, argv, until):
        # Wait on the meter pipe. A high rate of child.poll() calls adds wakeups.
        if clock() >= until-1:
            self.mark('skipped', name=name, reason='no time')
            return
        start = self.mark('launch', name=name, gate=False, tail=0)
        with (self.root/(name+'.out')).open('xb') as out, (self.root/(name+'.err')).open('xb') as err:
            try:
                self.child = sp.Popen(argv, start_new_session=True, stdin=sp.DEVNULL,
                                      stdout=out, stderr=err)
            except OSError as exc:
                self.mark('failed', name=name, errno=exc.errno)
                return
            try:
                while self.child.poll() is None and clock() < until:
                    self.poll(until-clock())
                code = self.child.poll()
                self.mark('done' if code == 0 else 'failed', name=name, start=start,
                          end=clock(), code=code)
                print(name, 'exit', code, 'temp', round(self.latest['TCMb'], 1), flush=True)
            finally:
                stop_process(self.child)
                self.child = None


def schedule(s, py, model):
    s.wait(3)
    t0 = s.mark('begin', wall=time.time())
    t = t0
    for name, seconds in PLAN:
        end = t+seconds
        s.mark('phase', name=name, start=t, budget=seconds)
        print(time.strftime('%H:%M:%S'), name, s.latest['capacity_pct'], '%', flush=True)
        if name in ('web', 'video'):
            s.slot(name, [STAGE/'browser', STAGE/'web/work.html', name, '895'], end-0.5)
        elif name == 'seymour':
            if s.latest['TCMb'] < 70:
                s.slot(name, [py, '-I', '-B', HERE/'inference.py', model, str(t)], end-1)
            else:
                s.mark('skipped', name=name, reason='warm')
        elif name in ('build', 'mixed'):
            period = 30 if name == 'build' else 60
            for i in range(seconds//period):
                tick = t+i*period
                s.until(tick)
                label = f'{name}-{i+1:02d}'
                if s.latest['TCMb'] >= 70:
                    s.mark('skipped', name=label, reason='warm')
                    continue
                argv = ([sys.executable, '-I', '-B', HERE/'compile.py'] if name == 'build'
                        else [BIN/'pace', '45', '1', 'default', '4'])
                s.slot(label, argv, tick+period-3)
        s.until(end)
        t = end
    s.mark('finish', start=t0, end=t)
    s.wait(3)


def run(label, py, model):
    need(sys.platform == 'darwin' and os.geteuid() != 0, 'ordinary Mac desktop account required')
    need(re.fullmatch('[a-zA-Z0-9_-]{1,50}', label), 'fresh simple run name required')
    with exclusive(), interrupted():
        need(not STAGE.is_symlink() and not (STAGE/'web').is_symlink(), 'unsafe staging directory')
        for p in (STAGE/'browser', STAGE/'meter', BIN/'pace', py):
            need(p.is_file() and os.access(p, os.X_OK), 'missing executable')
        need(model.is_dir(), 'missing model')
        need((STAGE/'web/work.html').read_bytes() == (HERE/'work.html').read_bytes(), 'wrong page')
        with (STAGE/'web/sample.mp4').open('rb') as f:
            need(hashlib.file_digest(f, 'sha256').hexdigest() == CLIP, 'wrong clip')
        before = metadata(0)
        need(before['percent'] >= 80, 'begin with at least 80% charge')
        with Discharge(STAGE/label, [STAGE/'meter', '1000', '0', '--desktop'],
                       interval_ms=1000, ceiling=LIMIT, deadline=time.time()+TOTAL+60) as s:
            s.mark('env', **before)
            s.mark('plan', name='battery90', source='battery', duration=TOTAL, clip=CLIP)
            need(s.latest['TCMb'] < 65, 'cool first')
            schedule(s, py, model)
            s.mark('env', **metadata(0))
            s.poll(0)
        print('Trace closed', flush=True)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('label')
    p.add_argument('--python', type=Path, required=True)
    p.add_argument('--model', type=Path, required=True)
    opt = p.parse_args()
    os.umask(0o077)
    run(opt.label, opt.python, opt.model)
