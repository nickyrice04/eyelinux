#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Recheck exact model digests and aggregate paired submission intervals."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows import read, need, window, report, describe
from stride import IN, OUT, STEPS, order


def summarize(folder):
    need(set(report(folder)) == {'stride'}, 'wrong measurement plan')
    samples = read(folder/'samples.jsonl')
    setup, warm, *cases, end = read(folder/'stride.out')
    n = setup['rounds']
    need(setup['type']=='setup' and setup['pad_decode'] and warm['rep']==-1 and
         n in (1, 3, 6) and end==dict(type='complete', cases=6*n, tokens=6*n*64), 'incomplete test')
    need([(r['rep'],r['stride']) for r in cases]==[(i,j) for i in range(n) for j in order(i)],
         'unbalanced or reordered cases')
    prev = warm['end_ns']
    grouped = {v: [] for v in STEPS}
    for r in cases:
        k = r['stride']
        need(r['type']=='case' and r['input_sha256']==IN and r['output_sha256']==OUT and
             r['tokens_per_lane']==64 and r['prompt_tokens']==128 and r['batch']==1 and
             r['async_calls_per_step']==((setup['layers']-1)//k if k else 0), 'case mismatch')
        a, b = r['begin_ns']/1e9, r['end_ns']/1e9
        need(prev/1e9+6<a<b and abs(r['end_to_end_s']-(b-a)) < .05, 'time alignment')
        t = window(samples, a, b, 6)
        grouped[k].append(dict(decode_tps=r['decode_aggregate_tps'], first_ms=r['first_token_ms'],
                               system_J_6s=t['system_J'], total_s=b-a, peak_C=t['peak_C'],
                               peak_delta_MiB=r['peak_delta']/2**20))
        prev = r['end_ns']
    results = {}
    for k, items in grouped.items():
        metrics = {s:describe([r[s] for r in items]) for s in items[0]}
        for v, ref in ((0,'sync'),(4,'default')):
            ratios = [x['decode_tps']/base['decode_tps'] for x,base in zip(items,grouped[v])]
            metrics['ratio_to_'+ref] = dict(median=median(ratios), wins=sum(x>1 for x in ratios),
                                           low=min(ratios), high=max(ratios))
        results[k] = metrics
    return dict(setup=setup, checked=end, strides=results)


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    print(json.dumps(summarize(p.parse_args().folder), indent=2, allow_nan=False))
