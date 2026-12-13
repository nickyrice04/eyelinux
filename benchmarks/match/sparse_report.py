#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Independent prompts per first reader. Repeats and controls check each prompt."""
import argparse
import json
import re
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sparse import STAGES, MODES, MANIFEST, INVENTORY_SHA, digest, inventory, order, request
from windows import read, need, report, describe


def validate(rows, documents=False):
    head, *cases, done = rows
    steps, positions = (6,311) if documents else (5,128)
    need(head['type']=='setup' and head['revision']==MANIFEST['revision'] and head['padded']
         and head.get('documents',False) is documents and head['page_bytes']==16384 and len(cases)==33 and
         done==dict(type='complete', prompts=32, passes=96, verified_tokens=96*steps),
         'incomplete sparse protocol')
    need(len({r['request_sha256'] for r in cases})==33, 'repeated demand')
    if documents:
        need(head.get('inventory_sha256')==INVENTORY_SHA, 'inventory digest mismatch')
    expected = ['ordinary']+[m for r in range(8) for m in order(r)]
    grouped = {m:[] for m in MODES}
    previous = 0
    for i, (m, case) in enumerate(zip(expected, cases)):
        need(case['index']==i and case['mode']==m and case['verified'] is True and
             case['tokens']==steps and
             case['type']=='case' and set(case['stages'])==set(STAGES), 'bad case or order')
        if documents:
            need(case['source_sha256']==digest(inventory(i)) and
                 case['prompt_tokens']==positions and re.fullmatch('[0-9a-f]{64}',case['request_sha256'])
                 and all(type(case[k]) is bool for k in ('exact','stopped')) and
                 (case['stopped'] or not case['exact']), 'changed inventory or invalid score')
        else:
            need(case['request_sha256']==digest([request(i)]), 'wrong scatter request')
        n, resident = case['bulk_pages'], case['resident']
        need(0 < n <= 6*(positions-1)*16 and 0 <= resident <= n, 'bad residency count')
        result = dict(pages=n, resident_pct=100*resident/n)
        for k in STAGES:
            t = case['stages'][k]
            gap = 6_000_000_000 if i and k=='first' else 0
            need(previous+gap <= t['begin_ns'] < t['end_ns'] and
                 0 < t['bulk_us']/1000 <= t['first_ms'] <= (t['end_ns']-t['begin_ns'])/1e6
                 and t['major']>=0 and t['read_bytes']>=0 and t['other_us']>0, 'invalid time or IO')
            previous = t['end_ns']
            result[k+'_ms'] = t['first_ms']
            result[k+'_bulk_us'] = t['bulk_us']
            result[k+'_other_us'] = t['other_us']
            result[k+'_MB'] = t['read_bytes']/1e6
            result[k+'_major'] = t['major']
        result['first_minus_repeat_ms'] = result['first_ms']-result['repeat_ms']
        if i:  # Discard the unscored initial warmup.
            grouped[m].append(result)
    result = dict(checked=done, modes={m:{k:describe([r[k] for r in items]) for k in items[0]}
                                       for m, items in grouped.items()})
    if documents:
        result['answers'] = {k:sum(r[k] for r in cases[1:]) for k in ('exact','stopped')}
    return result


def summarize(folder):
    jobs = set(report(folder))
    need(jobs in ({'sparse'}, {'inventory'}), 'wrong measurement plan')
    name, = jobs
    return validate(read(folder/(name+'.out')), name=='inventory')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    print(json.dumps(summarize(p.parse_args().folder), indent=2, allow_nan=False))
