#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Compare like-sized observation windows. No automatic verdict about the OS."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from short import summarize
from windows import need, read
from study import rounded

REFERENCE = HERE.parents[1]/'results/macos-2026-12-13-battery/summary.json'


def metrics(item):
    row = dict(whole_J=item['total']['system_J'], peak_C=item['total']['peak_C'])
    if item['kind'] in ('quiet','web','video'):
        row['middle_W'] = item['middle_W']
    elif item['kind'] == 'mixed':
        work, = item['work']
        for key in ('work_system_W','blocks_s','response_us_p99','late_or_skipped_pct',
                    'wakeup_us_p99','gpu_host_us_p99'):
            row[key] = work[key]
    elif item['kind'] == 'build':
        row['build_test_s'] = median(v['total_s'] for v in item['work'])
    else:
        raise ValueError('unsupported comparison')
    return row


def compare(items, mac):
    need(mac['protocol'] == 1 and mac['seconds'] == 5400 and mac['source'] == 'battery',
         'wrong reference')
    need(len(items) >= 2, 'repeat each condition in at least two fresh periods')
    kind = items[0]['kind']
    need(all(x['protocol'] == 'battery60' and x['kind'] == kind and x['os'] == 'linux'
             for x in items), 'expected one Linux condition')
    panel = [x['total']['brightness_median'] for x in items]
    need(max(panel)-min(panel) < .01, 'brightness varied between Linux observations')
    rows = [metrics(x) for x in items]
    ref = mac['reference60'][kind]
    need(set(ref) == set(rows[0]), 'reference measures differ')
    result = dict(kind=kind, periods=len(items), brightness=median(panel), measures={})
    for key in ref:
        values = [row[key] for row in rows]
        result['measures'][key] = dict(mac_median=ref[key]['median'], mac_n=ref[key]['n'],
                                       linux_median=median(values), linux_range=[min(values),max(values)],
                                       linux_minus_mac=median(values)-ref[key]['median'])
    if kind in ('web','video'):
        key = 'callbacks_s' if kind == 'web' else 'frame_callbacks_s'
        result['delivery'] = {key:dict(mac_full_visit=mac['work'][kind][key],
                                       linux_short_visits=[x['work'][0][key] for x in items])}
    return rounded(result)


def run(roots):
    labels, conditions, items = set(), set(), []
    for root in roots:
        item = summarize(root)
        events = read(root/'events.jsonl')
        begin, = [r['t'] for r in events if r['event'] == 'begin']
        need(begin not in labels, 'duplicate trial')
        labels.add(begin)
        env = next(r for r in events if r['event'] == 'env')
        conditions.add(json.dumps([env.get(k) for k in
                                   ('kernel','governor','limits_mhz','page_size','mode')]))
        items.append(item)
    need(len(conditions) == 1, 'different Linux configuration')
    return compare(items, json.loads(REFERENCE.read_text()))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folders', type=Path, nargs='+')
    print(json.dumps(run(p.parse_args().folders), indent=2, allow_nan=False))
