#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Align the per-second work counters with independent sensor intervals."""
import argparse
import json
from pathlib import Path
from statistics import median
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from series_report import aggregate, cut, interpolate
from windows import need, read, describe, window
from pace_report import validate


def quarters(seconds,field):
    # Rank inside each work period, taking eleven complete seconds at either end.
    # Avoid reporting a split if tied clock bins make it arbitrary.
    if any(r.get(field) is None for r in seconds):
        return None
    ranked=sorted(seconds,key=lambda r:r[field])
    if ranked[10][field]>=ranked[-11][field]:
        return None
    def side(items):
        return dict(level=median(r[field] for r in items),
                    missed_pct=100*sum(r['bad'] for r in items)/(120*len(items)),
                    blocks_s=median(r['blocks_s'] for r in items))
    return side(ranked[:11]),side(ranked[-11:])


def period_contrast(periods):
    """Exploratory comparison of each series' lowest and highest miss fractions."""
    need(len(periods)==30,'expected 30 periods')
    key='late_or_skipped_pct'
    ordered=sorted(periods,key=lambda r:r[key])
    if ordered[9][key]==ordered[10][key] or ordered[19][key]==ordered[20][key]:
        return None  # Do not choose an arbitrary subset of tied periods.
    fields=(key,'wakeup_us_p50','wakeup_us_p99','gpu_host_us_p50','gpu_host_us_p99',
            'response_us_p99','blocks_s','work_system_W','high_C','gpu_busy',
            'gpu_active_mhz','linux_gpu_mhz_median','cap_mhz_median','brightness_median')
    def side(rows):
        return {k:median(r[k] for r in rows) for k in fields
                if all(r.get(k) is not None for r in periods)}
    return dict(fewest=side(ordered[:10]),most=side(ordered[-10:]))


def dynamics(folder):
    summary=aggregate(folder)
    events=read(folder/'events.jsonl')
    sensors=read(folder/'samples.jsonl')
    times=[r['t'] for r in sensors]
    fields=('p_active_mhz','gpu_active_mhz','gpu_busy','cpu_W','gpu_W',
            'linux_gpu_mhz_median','linux_cpu2_mhz_median','TCMb_median','PSTR_median')
    periods=[]
    for job in (e for e in events if e['event']=='done'):
        h,rows,footer=validate(read(folder/(job['name']+'.out')))
        start=h['begin_ns']/1e9
        finish=start+footer['elapsed_ns']/1e9
        contexts=[]
        for r in rows:
            a,b=(r['t_ns']-r['dt_ns'])/1e9,r['t_ns']/1e9
            v=window(cut(times,sensors,a,b),a,b)
            contexts.append(dict(bad=r['miss']+r['skipped'],blocks_s=r['blocks']/(b-a),
                                 **{k:v[k] for k in fields if k in v}))
        def watts(t):
            return interpolate(sensors,times,t,'PSTR')
        # Sample the end and recovery in their own phase. No delay correction.
        steady=median(watts(start+i+.5) for i in range(6,42))
        before=median(watts(start-i-.5) for i in range(5))
        after=median(watts(finish+i+.5) for i in range(8,13))
        block=dict(before_W=before,during_W=steady,after_W=after,
                   first_5_bad=sum(x['bad'] for x in contexts[:5]),
                   last_5_bad=sum(x['bad'] for x in contexts[-5:]),
                   max_in_1s=max(x['bad'] for x in contexts),
                   recovery=[watts(finish+i+.5) for i in range(12)],
                   context={k:quarters(contexts,k) for k in fields})
        periods.append(block)
    stats={k:describe([r[k] for r in periods])
           for k in ('before_W','during_W','after_W','first_5_bad','last_5_bad','max_in_1s')}
    assoc={}
    for k in fields:
        pairs=[r['context'][k] for r in periods if r['context'][k]]
        if not pairs:
            continue
        assoc[k]=dict(periods=len(pairs))
        for m in ('level','missed_pct','blocks_s'):
            assoc[k][m]=dict(low=median(a[m] for a,b in pairs),high=median(b[m] for a,b in pairs),
                             delta=median(b[m]-a[m] for a,b in pairs),
                             high_below_low=sum(b[m]<a[m] for a,b in pairs))
    return dict(plan=summary['plan'],stats=stats,
                after_work_W=[median(r['recovery'][i] for r in periods) for i in range(12)],
                associations=assoc,by_misses=period_contrast(summary['periods']))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    print(json.dumps(dynamics(parser.parse_args().folder),indent=2,allow_nan=False))
