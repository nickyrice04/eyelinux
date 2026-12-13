#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate grouped Qwen4 measurements. The first group is always a warmup."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows import describe, need, read, report, window
from branches import batches, schedule

OUTPUT = '46fe6046fb82a88bc7ef4c80b7160b724a69abea59efee3481daa70ed1a6b811'
DOCUMENT = 'c2113c8092375b7b76ca3940c7332301ca43553a0d2769e4b2dfe0e4d650da9e'


def analyze(folder):
    need(list(report(folder)) == ['branches'], 'expected the trained branch plan')
    meter = read(folder/'samples.jsonl')
    config, warm, *rows, end = read(folder/'branches.out')
    rounds = config['rounds']
    priority=config.get('priority',False)
    need(config['type'] == 'config' and config['fixture'] == DOCUMENT and
         rounds in ((8,) if priority else (1, 3, 6)) and warm['scope'] == 'warm'
         and warm['output_sha256']==OUTPUT, 'fixture or warmup')
    sequence=[(i,w) for i in range(rounds) for w in schedule(i,priority)]
    need([(row['scope'],row['lanes']) for row in rows]==sequence and
         end == dict(type='complete', groups=len(rows),
         verified_tokens=20*len(rows), verified_stops=4*len(rows)), 'incomplete or reordered')
    groups = {w:[] for w in schedule(0,priority)}
    seen = set()
    previous = warm['ended_ns']
    for r in rows:
        width, rep = r['lanes'], r['scope']
        need(r['type'] == 'batch' and width in groups and rep in range(rounds) and
             (width, rep) not in seen and r['started_ns'] >= previous + 6_000_000_000,
             'improper group, repeat or overlap')
        seen.add((width, rep))
        previous = r['ended_ns']
        need(r['verified_tokens'] == 20 and r['verified_stops'] == 4 and
             r['output_sha256'] == OUTPUT, 'output drift')
        last = r['prefix_ns']
        elapsed = previous-r['started_ns']
        order = []
        sizes=batches(width)
        need(len(r['records'])==len(sizes),'missing sub-batches')
        for batch,count in zip(r['records'],sizes):
            need(len(batch['indices']) == count and 0 < last < batch['first_ns'] <
                 batch['complete_ns'] <= elapsed, 'question times')
            last = batch['complete_ns']
            order.extend(batch['indices'])
        need(order == [(i+rep) % 4 for i in range(4)], 'question coverage')
        energy = window(meter, r['started_ns']/1e9, previous/1e9, 6)
        groups[width].append(dict(
            total_ms=elapsed/1e6, shared_ms=r['prefix_ns']/1e6,
            suffixes_ms=(elapsed-r['prefix_ns'])/1e6,
            first_token_ms=r['records'][0]['first_ns']/1e6,
            first_done_ms=r['records'][0]['complete_ns']/1e6,
            mean_done_ms=sum(x['complete_ns']*len(x['indices']) for x in r['records'])/4e6,
            peak_delta_MiB=r['peak_delta']/2**20,
            system_J_6s=energy['system_J'], peak_C=energy['peak_C']))
    paired={}
    for w,rows in groups.items():
        paired[w]={}
        for k in ('total_ms','first_token_ms','first_done_ms','mean_done_ms','system_J_6s'):
            delta=[x[k]-base[k] for x,base in zip(rows,groups[1])]
            paired[w][k]=dict(**describe(delta),faster_or_lower=sum(x<0 for x in delta))
    return dict(config=config, verified=end, paired_delta_from_single=paired,
                lanes={w: {k: describe([x[k] for x in v]) for k in v[0]}
                       for w, v in groups.items()})


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    print(json.dumps(analyze(p.parse_args().folder), indent=2, allow_nan=False))
