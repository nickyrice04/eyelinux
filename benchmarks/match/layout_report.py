#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Paired demand replay. File layouts are synthetic and page cache state is uncontrolled."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from windows import need, read, describe


def validate(rows, smoke=False):
    head,*measurements,done=rows
    records=32768 if smoke else 1048576
    need(head['version']==1 and head['type']=='setup' and head['rows']==records and
         head['direct'] in ('O_DIRECT','F_NOCACHE') and
         done==dict(type='complete',verified=True), 'layout protocol or completion')
    cases={}
    data=iter(measurements)
    for block in (4096,16384):
        for mapped in (False,True):
            for n in (16,512):
                observations=[]
                for i in range(2 if smoke else 96 if n==16 else 12):
                    order=['split','packed'] if i%4 in (0,3) else ['packed','split']
                    trial={}
                    for layout in order:
                        x=next(data,None)
                        need(x and x['block']==block and x['mapped']==mapped and
                             x['trial']==i and x['layout']==layout and x['rows']==n,
                             'reordered or missing demand group')
                        per=block//144
                        size=records*144 if layout=='split' else (records+per-1)//per*block
                        need(x['file_bytes']==size and
                             type(x['first_ns']) is int and x['first_ns']>0,'layout or timer')
                        trial[layout+'_first_us']=x['first_ns']/1e3
                        if mapped:
                            need(x['requested_blocks']==x['pread_ns']==0 and len(x['warm_ns'])==8
                                 and all(type(t) is int and t>0 for t in x['warm_ns']),
                                 'bad mapped controls')
                            trial[layout+'_warm_us']=median(x['warm_ns'])/1e3
                        else:
                            need(1<=x['requested_blocks']<=n*(3 if layout=='split' else 1)
                                 and 0<x['pread_ns']<=x['first_ns'], 'invalid direct read')
                            trial[layout+'_blocks']=x['requested_blocks']
                            trial[layout+'_pread_us']=x['pread_ns']/1e3
                    trial['packed_first_ratio']=trial['packed_first_us']/trial['split_first_us']
                    observations.append(trial)
                cases[f"{block//1024} KiB {n//16}t "+('map' if mapped else 'read')]=observations
    need(next(data,None) is None,'trailing results')
    return head,cases


def metrics(data,smoke=False):
    head,cases=validate(data,smoke)
    summary={}
    for key,rows in cases.items():
        summary[key]={k:describe([r[k] for r in rows]) for k in rows[0]}
        summary[key]['packed_faster_pairs']=sum(r['packed_first_ratio']<1 for r in rows)
    return {'meta':head,'cases':summary}


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path)
    p.add_argument('--smoke',action='store_true')
    a=p.parse_args()
    print(json.dumps(metrics(read(a.path),a.smoke),indent=2,allow_nan=False))
