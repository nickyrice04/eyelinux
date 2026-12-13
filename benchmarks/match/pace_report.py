#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Validate and aggregate 120 Hz service tests across bounded work windows."""
import argparse
import json
import math
from pathlib import Path
import sys
from statistics import median
sys.path.insert(0,str(Path(__file__).resolve().parent))
from windows import describe, need, read, report, window


def validate(data):
    header,*rows,footer=data
    need(header['type']=='pace' and header['version']==1 and footer['type']=='complete',
         'incomplete service job')
    hz=header['hz']
    n=header['seconds']
    need(1<=n<=60 and len(rows)==n and hz==120,'work count')
    need(header['backend'] in ('cpu','metal','vulkan'),'unsupported backend')
    need(0<=header['chains']<=8 and 0<=header['workers']<=12,'worker bounds')
    need(header['backend']=='cpu' if header['chains']==0 else header['backend']!='cpu','backend mismatch')
    need(header['bytes']==(4194304 if header['chains'] else 0),'fixture shape')
    need(header['policy'] in ('interactive','background','default'),'policy')
    need(header['cpu_checks']==[2494026416,2328116563,2176839755,516670331,4113660931,
                                493763133,3109234379,3328982043] and
         header['gpu_checks']==([1726645945,1933756980] if header['chains'] else [0,0]),
         'checksum set missing')
    last=header['begin_ns']
    for i,row in enumerate(rows,1):
        need(row['type']=='rate' and row['s']==i and row['t_ns']==last+row['dt_ns'],'bad timestamp')
        need(hz==row['ticks']+row['skipped'] and 0<=row['miss']<=row['ticks'] and 0<=row['skipped']<hz,
             'frame accounting')
        need(0<row['dt_ns']<2e9 and row['blocks']>=0,'service gap')
        last=row['t_ns']
    for k,v in [('ticks','serviced'),('skipped','skipped'),('miss','miss'),('blocks','blocks')]:
        need(sum(r[k] for r in rows)==footer[v],'total differs')
    need(bool(footer['blocks'])==bool(header['workers']) and
         footer['chains']==header['chains']*footer['serviced'],'work completion')
    need(footer['elapsed_ns']==last-header['begin_ns'] and abs(footer['elapsed_ns']/1e9-n)<.25,
         'duration mismatch')
    for field in ['wakeup_us','response_us']+(['gpu_host_us'] if header['chains'] else []):
        v=footer[field]
        need(len(v)==4 and all(math.isfinite(x) and x>=0 for x in v) and v==sorted(v),'invalid percentiles')
    return header,rows,footer


def items(folder):
    samples=read(folder/'samples.jsonl')
    complete=report(folder)
    events=read(folder/'events.jsonl')
    for event in (e for e in events if e['event']=='done'):
        job=event['name']
        h,rows,f=validate(read(folder/(job+'.out')))
        a=h['begin_ns']/1e9
        z=a+f['elapsed_ns']/1e9
        need(event['start']<=a and z<=event['end'],'service clock is outside the measured window')
        v=window(samples,a,z)
        rate=f['blocks']*1e9/f['elapsed_ns']
        v.update(blocks_s=rate,first_blocks_s=rows[0]['blocks']*1e9/rows[0]['dt_ns'],
                 last_blocks_s=rows[-1]['blocks']*1e9/rows[-1]['dt_ns'],
                 serviced=f['serviced'],miss=f['miss'],skipped=f['skipped'],chains=f['chains'],
                 wall_system_J=complete[job].get('system_J'))
        for k in ('wakeup_us','response_us','gpu_host_us'):
            if k in f:
                for q,x in zip(('p50','p95','p99','max'),f[k]):
                    v[k+'_'+q]=x
        yield job,h,v


def summarize(folder):
    groups={}
    for name,h,metrics in items(folder):
        keys=('backend','workers','chains','seconds','policy','bytes','hz','cpu_checks','gpu_checks')
        description={k:h[k] for k in keys}
        key=json.dumps(description,sort_keys=True)
        groups.setdefault(key,[]).append(metrics)
    results=[]
    for key,rows in groups.items():
        x=json.loads(key)
        x.update(windows=len(rows),miss=sum(r['miss'] for r in rows),skipped=sum(r['skipped'] for r in rows),
                 serviced=sum(r['serviced'] for r in rows))
        keys=set.intersection(*(set(r) for r in rows))
        valid={k for k in keys if all(r[k] is not None for r in rows)}
        x['medians']={k:median(r[k] for r in rows) for k in sorted(valid)}
        x['highest_C']=max(r['peak_C'] for r in rows)
        for k in ('blocks_s','response_us_p99','system_W','TCMb_median','gpu_host_us_p99'):
            if k in valid:
                x[k+'_windows']=describe([r[k] for r in rows])
                if len(rows)>=10:
                    x[k+'_bookends']=[median(r[k] for r in part) for part in (rows[:5],rows[-5:])]
        results.append(x)
    return results


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    print(json.dumps(summarize(p.parse_args().folder),indent=2,allow_nan=False))
