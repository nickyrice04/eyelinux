#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One opt-in 60-second on-battery observation, without changing idle policy."""
import argparse
import os
from pathlib import Path
import re
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from journey import BIN, CLIP, Discharge, HERE, LIMIT, OUT, STAGE
from prepare import ready, file_hash
from desktop import inspect_power, metadata
from linux import exclusive
from measure import interrupted
from study import browser, build, mixed, section, rounded
from windows import need, read, verify, window
import json

TYPES = ('quiet', 'build', 'mixed', 'web', 'video')


def commands(kind, mac):
    if kind == 'quiet':
        return []
    if kind == 'build':
        return [(t, 25, [sys.executable, '-I', '-B', HERE/'compile.py']) for t in (0,30)]
    if kind == 'mixed':
        return [(0, 53, [BIN/'pace', '45', '1', 'default', '4'])]
    need(kind in ('web', 'video'), 'unsupported workload')
    return [(0, 59.8, [STAGE/'browser', STAGE/'web/work.html', kind, '55'] if mac else
             [sys.executable, '-I', '-B', HERE/'webkit_linux.py', kind])]


class Panel(Discharge):
    def check_sample(self, sample):
        super().check_sample(sample)
        if not self.latest:
            self.initial = sample['brightness']
        need(abs(sample['brightness']-self.initial) < .01, 'brightness changed')


def summarize(root):
    events, samples = read(root/'events.jsonl'), read(root/'samples.jsonl')
    need(events[0]['event'] == 'open' and events[0]['interval'] == 1
         and events[0]['ceiling'] == LIMIT and events[-1]['event'] == 'close'
         and not any(r['event'] in ('failed','skipped','abort') for r in events),
         'aborted or incomplete period')
    before, after = [r for r in events if r['event'] == 'env']
    begin, = [r for r in events if r['event'] == 'begin']
    end, = [r for r in events if r['event'] == 'finish']
    name, t = begin['name'], begin['t']
    mac = 'kernel' not in before
    need(name in TYPES and begin['protocol'] == 'battery60' and 60 <= end['t']-t < 61
         and before['ac'] is False and after['ac'] is False and before['mode'] is not None
         and all(before.get(k) == after.get(k) for k in
                 ('os','mode','build','kernel','governor','clusters','limits_mhz','page_size')),
         'source, schedule or policy changed')
    need(begin.get('clip') == (CLIP if name == 'video' else None), 'wrong clip')
    verify(samples, 1, LIMIT, expected_ac=0)
    for r in samples:
        inspect_power(r, 0)
        need((r.get('guard') == 'ilinux-thermald') != mac and 0 < r['dt'] < 3,
             'wrong or missing guard')
    need(max(r['brightness'] for r in samples)-min(r['brightness'] for r in samples) < .01,
         'panel changed')
    todo = commands(name, mac)
    jobs = [r for r in events if r['event'] == 'done']
    launch = [r for r in events if r['event'] == 'launch']
    need([j['name'] for j in launch] == [j['name'] for j in jobs] ==
         [f'part{i}' for i in range(len(todo))], 'wrong job sequence')
    result = dict(protocol='battery60', os='macos' if mac else 'linux', kind=name,
                  total=section(samples, t, t+60), work=[])
    if name in ('quiet', 'web', 'video'):
        result['middle_W'] = window(samples, t+8, t+48)['system_W']
    for (offset, limit,_), start, job in zip(todo,launch,jobs):
        need(t+offset <= job['start'] == start['t'] < t+offset+1 and
             job['start'] < job['end'] <= t+offset+limit+.1 and job['code'] == 0, 'slot overrun')
        data = read(root/(job['name']+'.out'))
        if name == 'build':
            result['work'].append(build(data, job, mac))
        elif name == 'mixed':
            result['work'].append(mixed(data, job, samples, mac))
        else:
            result['work'].append(browser(data, name, 55))
    return rounded(result)


def run(kind, label):
    need(sys.platform in ('linux','darwin') and os.geteuid() != 0, 'ordinary desktop account required')
    need(re.fullmatch('[a-zA-Z0-9_-]{1,50}', label), 'fresh simple label required')
    mac = sys.platform == 'darwin'
    meter = ([STAGE/'meter', '1000', '0', '--desktop'] if mac else
             [sys.executable, '-I', '-B', HERE.parent/'linux_meter.py', '--count', '0',
              '--interval-ms', '1000', '--desktop'])
    root = OUT/'raw'/label
    with exclusive(), interrupted():
        before = metadata(0)
        if kind in ('web','video'):
            ready()
        if kind == 'video':
            clip = STAGE/'web/sample.mp4'
            need(not clip.is_symlink() and clip.is_file() and file_hash(clip) == CLIP, 'clip mismatch')
        if kind == 'mixed':
            need((BIN/'pace').is_file(), 'full GPU build required')
        with Panel(root, meter, ceiling=LIMIT, interval_ms=1000, deadline=time.time()+83) as s:
            s.mark('env', **before)
            need(s.latest['capacity_pct'] >= 50 and s.latest['TCMb'] < 65, 'cool and charge first')
            s.wait(8)
            need(s.latest['TCMb'] < 65, 'too warm')
            t = s.mark('begin', name=kind, protocol='battery60', clip=CLIP if kind=='video' else None)
            for i,(offset, limit, argv) in enumerate(commands(kind, mac)):
                s.until(t+offset)
                need(s.latest['TCMb'] < 70, 'too warm')
                s.slot(f'part{i}', argv, t+offset+limit)
            s.until(t+60)
            s.mark('finish')
            s.wait(2)
            s.mark('env', **metadata(0))
            s.poll(0)
        return summarize(root)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind', choices=(*TYPES,'report'))
    p.add_argument('label', help='fresh label or, for report, a private period directory')
    args = p.parse_args()
    os.umask(0o077)
    data = summarize(Path(args.label)) if args.kind == 'report' else run(args.kind, args.label)
    print(json.dumps(data, indent=2, allow_nan=False))
