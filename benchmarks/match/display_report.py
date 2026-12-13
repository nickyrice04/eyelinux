#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Separate callback cadence from work cost. Never infer photon or input timing."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from windows import need, describe, read, report, quantile
from tiles_report import MODES
from submit.report import fixture_hash


def schedule():
    for rate in ('auto','60','120'):
        yield f'passive-{rate}-1','passive',rate
    for i in range(4):
        for p in (0,1,3,2):
            mode=MODES[(i+p)%4]
            yield f'{mode}-{i+1}',mode,'120'
    for rate in ('120','60','auto'):
        yield f'passive-{rate}-2','passive',rate


def trial(data,mode,rate):
    h,start,end,*ticks,done=data
    need(h['event']=='ready' and h['mode']==mode and h['fixture']==fixture_hash() and
         h['rate']==(0 if rate=='auto' else int(rate)) and
         h['check']==(0 if mode=='passive' else 3576079247),'header mismatch')
    need(start=={'event':'start'} and end=={'event':'end'} and done['event']=='complete' and
         len(ticks)==done['count'] and 120<=len(ticks)<=2048 and
         12<=done['elapsed']<12.2,'callback count or duration')
    last=-1
    for t in ticks:
        need(last<=t['begin']<=t['end']<=done['elapsed'] and
             t['stamp']<t['target'] and abs(t['target']-t['begin'])<.5,'callback clock')
        last=t['end']
    # Discard the first and last second. Do not assume the rate request was granted.
    kept=[t for t in ticks if 1<=t['begin']<11]
    need(len(kept)>=100,'inactive link')
    arrivals=[(right['begin']-left['begin'])*1000 for left,right in zip(kept,kept[1:])]
    budget=[(x['target']-x['begin'])*1000 for x in kept]
    runtime=[(x['end']-x['begin'])*1000 for x in kept]
    missed=sum(x['end']>x['target'] for x in kept)
    return dict(n=len(kept),hz=len(kept)/10,late=missed,late_at_entry=sum(x<0 for x in budget),
                before_target_hz=(len(kept)-missed)/10,
                arrival_ms_p50=quantile(arrivals,.5),arrival_ms_p99=quantile(arrivals,.99),
                budget_ms_p01=quantile(budget,.01),budget_ms_p50=quantile(budget,.5),
                work_ms_p50=quantile(runtime,.5),work_ms_p99=quantile(runtime,.99))


def summarize(folder):
    windows=report(folder)
    need(list(windows)==[k for k,_,_ in schedule()],'incomplete display test')
    groups=defaultdict(list)
    for name,mode,rate in schedule():
        job=windows[name]
        need(11.9<job['seconds']<12.25 and job['tail_s']==6 and
             job.get('screen_asleep_median')==0 and job.get('screen_asleep_change')==0,
             'invalid run duration or sleeping panel')
        result=trial(read(folder/(name+'.out')),mode,rate)
        result.update(system_J_6s=job['system_J'],peak_C=job['peak_C'])
        groups[mode+'-'+rate].append(result)
    return {name:dict(observations=rows,
                      metrics={k:describe([x[k] for x in rows]) for k in rows[0]})
            for name,rows in groups.items()}


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    print(json.dumps(summarize(parser.parse_args().folder),indent=2,allow_nan=False))
