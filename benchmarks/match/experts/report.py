#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check both FP64 cases and each independently rotated timed and profiled sample."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from windows import need, read, report, describe
from experts.inputs import digest

SHAPE={'separate':(5,5,5),'drain':(5,5,1),'recorded':(5,1,1),'fused':(3,1,1),
       'down-mix':(2,1,1),'up-simd':(3,1,1),'fused-simd':(3,1,1),'down-mix-simd':(2,1,1)}
ROTATION=(0,1,7,2,6,3,5,4)
TIMES=('wall','encode','submit','wait','span','sum')


def validate(rows,source='fixture',smoke=False):
    api='metal'
    if rows and rows[0].get('bench')=='expert-memory':
        memory,backend,*rows=rows
        api='vulkan'
        need(backend['bench']=='expert-replay' and backend['arithmetic'] and
             backend['scope']==('software-check' if smoke else 'native-apple') and
             backend['weights']==source=='fixture' and backend['weight_bytes']==26738688 and
             (smoke or backend['timestamp_bits']>0),'Vulkan environment')
    header,*rows,end=rows
    need(header==dict(type='expert',protocol=1,backend=api,fixture=digest()),'expert header')
    need(end==dict(type='complete',source=source,inputs=2,measured=0 if smoke else 256,
                   profiled=0 if smoke else 64),'sample totals')
    correct=rows[:8]
    need([x['name'] for x in correct]==list(SHAPE),'schedule set')
    for x in correct:
        need(x['type']=='correct' and (x['dispatches'],x['submits'],x['waits'])==SHAPE[x['name']]
             and 0<=x['rel_l2']<=5e-5 and 0<=x['peak']<=2e-4,'shape or accuracy')
    timed=rows[8:]
    need(len(timed)==end['measured']+end['profiled'],'timing count')
    cases=defaultdict(lambda:defaultdict(list))
    for i,r in enumerate(timed):
        rep,pos=divmod(i,8)
        name=list(SHAPE)[(rep+ROTATION[pos])%8]
        need(r['type']=='timing' and r['round']==rep and r['name']==name,'unbalanced order')
        need(all(type(r[k]) is int and 0<=r[k]<10**10 for k in TIMES) and
             r['wall']>=r['submit']+r['encode']+r['wait']>0,'invalid timer')
        if rep<32:
            need(r['sum']==r['span']==0,'unexpected profiling')
            keys=TIMES[:4]
        else:
            need(min(r['sum'],r['span'])>0 and
                 (SHAPE[name][1]!=1 or r['span']==r['sum']),'device timer')
            keys=TIMES[4:]
        for key in keys:
            cases[name][key].append(r[key]/1e3)
    return dict(backend=api,source=source,max_rel_l2=max(x['rel_l2'] for x in correct),
                max_peak=max(x['peak'] for x in correct),cases=cases)


def summarize(folder,source='fixture'):
    jobs=report(folder)
    need(list(jobs)==[f'replay-{i+1}' for i in range(4)],'four separate replays required')
    runs=[validate(read(folder/(name+'.out')),source) for name in jobs]
    api=runs[0]['backend']
    need(all(x['backend']==api for x in runs),'mixed backend')
    result={}
    for name in SHAPE:
        result[name]={}
        for k in TIMES:
            values=[x['cases'][name][k] for x in runs]
            result[name][k]=dict(**describe([v for block in values for v in block]),
                                 job_medians=[median(v) for v in values])
    pairs={}
    for a,b in [('separate','drain'),('drain','recorded'),('recorded','fused'),('fused','down-mix'),
                ('fused','up-simd'),('up-simd','fused-simd'),('down-mix','down-mix-simd'),
                ('fused-simd','down-mix-simd')]:
        ratios=[y/x for r in runs for x,y in zip(r['cases'][a]['wall'],r['cases'][b]['wall'])]
        pairs[a+' to '+b]=dict(**describe(ratios),faster=sum(v<1 for v in ratios))
    return dict(backend=api,source=source,max_rel_l2=max(x['max_rel_l2'] for x in runs),
                max_peak=max(x['max_peak'] for x in runs),cases=result,ratios=pairs)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('path',type=Path)
    parser.add_argument('--source',choices=('fixture','oq8e'),default='fixture')
    parser.add_argument('--smoke',action='store_true')
    a=parser.parse_args()
    stats=validate(read(a.path),a.source,True) if a.smoke else summarize(a.path,a.source)
    print(json.dumps(stats,allow_nan=False,indent=2))
