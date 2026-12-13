#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check first-versus-following latency after controlled host gaps."""
import argparse
import json
from pathlib import Path
import statistics as st
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from windows import need, read, quantile
from submit.report import fixture_hash

PAUSES=[0,250,1000,4000,8333,16667,50000]
MODES=['batch','final']


def validate(data):
    head,*rows,tail=data
    need(head['type']=='meta' and head['fixture']==fixture_hash()
         and head['backend'] in ('metal','vulkan') and not head['software']
         and head['bytes']==4194304 and head['check']==4141969520,'fixture')
    runs=head['runs']
    need(runs in (2,36) and tail=={'type':'complete','chains':len(rows)}
         and len(rows)==runs*42,'incomplete experiment')
    for i,row in enumerate(rows):
        r,j=divmod(i,42)
        pos,within=divmod(j,6)
        alt,index=divmod(within,3)
        gap=PAUSES[(r+(6-pos if r%2 else pos))%7]
        need(row['type']=='chain' and (row['round'],row['position'],row['index'])==(r,pos,index)
             and row['mode']==MODES[(alt+r+pos)%2] and row['requested_us']==gap,
             'wrong sequence')
        for field in ['gap_ns','host_ns','submit_ns','wait_ns','thread_ns','encode_ns']:
            need(type(row[field]) is int and 0<=row[field]<1e9,'invalid timing')
        need(row['host_ns']>=row['encode_ns']+row['submit_ns']+row['wait_ns']>0,'bad timing sum')
        if index==0 and gap:
            need(row['gap_ns']+1000>=1000*gap,'short gap')
    return head,rows


def report(paths):
    header=None
    groups={}
    for path in paths:
        h,rows=validate(read(path))
        need(header is None or h==header,'mixed backend or run length')
        header=h
        for i in range(0,len(rows),3):
            r=rows[i]
            groups.setdefault((r['requested_us'],r['mode']),[]).append(rows[i:i+3])
    result=[]
    for (us,mode),bursts in sorted(groups.items()):
        row=dict(request_us=us,mode=mode,bursts=len(bursts))
        for key in ['gap_ns','host_ns','thread_ns','submit_ns','wait_ns','gpu_sum_ns']:
            if not all(key in entry for burst in bursts for entry in burst):
                continue
            values=[[entry[key]*1e-3 for entry in entries] for entries in zip(*bursts)]
            row[key[:-3]+'_us']=[round(st.median(x),3) for x in values]
            if key=='host_ns':
                row['host_us_p95']=[round(quantile(x,.95),3) for x in values]
                row['first_slower']=sum(a>b for a,b in zip(values[0],values[2]))
                row['paired_extra_us']=round(st.median(a-b for a,b in zip(values[0],values[2])),3)
        result.append(row)
    need(header and len(result)==14,'incomplete set')
    return dict(meta=header,groups=result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('traces',type=Path,nargs='+')
    print(json.dumps(report(p.parse_args().traces),indent=2,allow_nan=False))
