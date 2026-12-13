#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate useful responses, stage timings and drain behavior, one scheduled tick at a time."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows import describe, need, read, report
from submit.report import fixture_hash

MODES=('serial','drain','packed','resident')
TIMES=('wake','response','stage','gpu_host','thread','encode','submit','wait')
N=1200


def validate_meta(h):
    need(h['version']==1 and h['backend'] in ('metal','vulkan') and h['software'] is False and
         h['tile_bytes']==4194304 and h['fixture']==fixture_hash() and h['check']==3576079247
         and h['prefixes']==5, 'tile fixture or backend mismatch')


def over_budget(t):
    # The deadline definition uses adjacent integer timestamps. Do not round
    # 1/120 s first or subtract two independently computed percentiles.
    i=t['i']
    return t['response']-t['wake']>(i+1)*10**9//120-i*10**9//120


def validate(data, mode):
    h,start,end,*ticks,done=data
    validate_meta(h)
    need(h['event']=='ready' and start=={'event':'start'} and end=={'event':'end'}
         and done['event']=='complete' and mode in MODES and h['variant']==mode, 'gate or mode')
    need(len(ticks)==N and 10e9<=done['elapsed_ns']<10.25e9, 'duration or lost records')
    served=[]
    late=0
    for i,t in enumerate(ticks):
        need(t['i']==i and type(t['skipped']) is bool and
             all(type(t[k]) is int and t[k]>=0 for k in TIMES), 'invalid timer value')
        budget=(i+1)*10**9//120-i*10**9//120
        need(t['skipped']==(t['wake']>=budget),'skip flag differs')
        if t['skipped']:
            need(not any(t[k] for k in TIMES[1:]), 'work on skipped tick')
            continue
        need(t['response']>=t['wake']+t['stage'] and t['gpu_host']>0
             and t['gpu_host']>=t['encode']+t['submit']+t['wait'], 'invalid ordering')
        served.append(t)
        late+=int(t['response']>budget)
    need(len(served)==done['serviced']>0 and late==done['late'], 'tick count')
    return h['backend'], served, late


def summarize(folder):
    windows=report(folder)
    smoke,=read(folder/'verify.out')
    validate_meta(smoke)
    need(smoke['event']=='smoke' and smoke['variant']=='all', 'preflight missing')
    names=[(MODES[(p+i)%4],i+1) for i in range(4) for p in (0,1,3,2)]
    need(list(windows)==['verify']+[f'{name}-{i}' for name,i in names], 'run order')
    groups={m:[] for m in MODES}
    combined={m:[] for m in MODES}
    for mode,i in names:
        name=f'{mode}-{i}'
        backend,served,late=validate(read(folder/(name+'.out')), mode)
        need(smoke['backend']==backend, 'different device')
        stats=windows[name]
        need(abs(stats['seconds']-10)<.25 and stats['tail_s']==6,'controller alignment')
        part=dict(serviced=len(served),late=late,skipped=N-len(served),peak_C=stats['peak_C'],
                  system_J_6s=stats['system_J'], good=len(served)-late)
        part['long_service']=sum(over_budget(t) for t in served)
        part['late_with_short_service']=late-part['long_service']
        part['service_us_p99']=describe([(t['response']-t['wake'])/1e3 for t in served])['p99']
        for k in TIMES:
            values=describe([r[k]/1e3 for r in served])
            part.update({k+'_us_'+q:values[q] for q in ('median','p95','p99')})
        groups[mode].append(part)
        combined[mode].extend(served)
    result={}
    for mode,series in groups.items():
        good=sum(r['good'] for r in series)
        result[mode]=dict(periods=series, ticks=4*N, good=good, good_pct=100*good/(4*N),
            late=sum(r['late'] for r in series), skipped=sum(r['skipped'] for r in series),
            long_service=sum(r['long_service'] for r in series),
            late_with_short_service=sum(r['late_with_short_service'] for r in series),
            median_system_J_6s=median(r['system_J_6s'] for r in series),
            response_us=describe([t['response']/1e3 for t in combined[mode]]),
            service_us=describe([(t['response']-t['wake'])/1e3 for t in combined[mode]]))
    return dict(backend=smoke['backend'],tile_bytes=smoke['tile_bytes'],modes=result)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    print(json.dumps(summarize(p.parse_args().folder),indent=2,allow_nan=False))
