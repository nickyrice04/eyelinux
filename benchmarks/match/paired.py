#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Review repeated, declared Linux A/B runs. No commands or settings are changed."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from readout import extract, PLANS
from windows import need, read

ORDER='ABBABAAB'


def collect(plan,folder):
    data=extract(plan,folder)
    need(data['system']=='linux','Linux runs only')
    events=read(folder/'events.jsonl')
    env=next(e for e in events if e['event']=='env')
    mode=next(e for e in events if e['event']=='plan')
    samples=read(folder/'samples.jsonl')
    begin=next(e['start'] for e in events if e['event']=='done')
    temp=next(r['TCMb'] for r in samples if r['t']>=begin)
    d=data['diagnostics']
    for k in ('requested_mhz','cap_mhz'):
        need(k not in d or d[k][0]==d[k][-1],k+' moved during a run')
    need(d.get('screen_asleep',[0])[-1]==0,'sleep during control')
    # No address, host or workload text is needed to pair runs.
    conditions={k:v for k,v in env.items() if k not in ('t','event')}
    conditions.update(gpu_stats=mode['gpu_stats'],interval=d['interval_ms'],
                      cap=d.get('cap_mhz'),request=d.get('requested_mhz'))
    return dict(begin=events[0]['t'],end=events[-1]['t'],temp=temp,conditions=conditions,
                diagnostics=d,metrics=data['metrics'])


def paired(rows):
    need(len(rows) in (4,8),'provide four ABBA runs or eight ABBA BAAB runs')
    ref=rows[0]
    need(all(a['begin']<a['end']<b['begin']<b['end'] for a,b in zip(rows,rows[1:])),
         'repeated, overlapping or reordered intervals')
    need(all(r['conditions']==ref['conditions'] and r['metrics'].keys()==ref['metrics'].keys()
             for r in rows),'different CPU limits, policy, sampling, runtime or metric set')
    flags=[]
    if len(rows)<8:
        flags.append('Only two pairs. Repeat with the mirrored block before relying on direction.')
    if max(r['temp'] for r in rows)-min(r['temp'] for r in rows)>3:
        flags.append('Starting temperatures span more than 3 °C.')
    for key in ('brightness','actual_brightness','screen_asleep'):
        if not all(key in r['diagnostics'] for r in rows):
            if key!='actual_brightness':
                flags.append('No complete '+key+' control. Review panel state separately.')
            continue
        vals=[v for r in rows for v in r['diagnostics'][key]]
        if max(vals)-min(vals)>.02:
            flags.append('Panel readings shifted for '+key+'.')
    labels=ORDER[:len(rows)]
    pairs=[]
    for i in range(0,len(rows),2):
        a,b=rows[i:i+2]
        pairs.append((a,b) if labels[i]=='A' else (b,a))
    results={}
    for k,base in ref['metrics'].items():
        need(all(all(r['metrics'][k][f]==base[f] for f in ('unit','prefer','n')) for r in rows),
             'different metric definitions or sample counts')
        values=[(a['metrics'][k]['median'],b['metrics'][k]['median']) for a,b in pairs]
        diffs=[b-a for a,b in values]
        entry=dict(unit=base['unit'],A=median(a for a,b in values),B=median(b for a,b in values),
                   B_minus_A=median(diffs),pair_deltas=diffs)
        if base['prefer']!='context':
            entry.update(prefer=base['prefer'],wins=sum((x<0 if base['prefer']=='lower' else x>0)
                                                        for x in diffs),ties=diffs.count(0))
        results[k]=entry
    return dict(order=labels,pairs=len(pairs),cautions=flags,results=results)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',choices=PLANS)
    p.add_argument('folders',nargs='+',type=Path,help='chronological ABBA or ABBA BAAB folders')
    args=p.parse_args()
    try:
        result=paired([collect(args.plan,path) for path in args.folders])
        print(json.dumps(result,indent=2,allow_nan=False))
    except (OSError,ValueError,TypeError,KeyError,IndexError) as exc:
        sys.exit('Cannot pair these runs. '+str(exc))
