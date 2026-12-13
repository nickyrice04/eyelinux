#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Aggregate only complete, bounded runs. PSTR is the instantaneous system rail.
IOReport contributes interval means. Never add its overlapping rails to PSTR."""
import argparse
import json
import math
from pathlib import Path
from statistics import mean, median
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import qualified_thermal


def need(test, message):
    if not test:
        raise ValueError(message)


def read(source):
    with Path(source).open() as handle:
        return [json.loads(line) for line in handle]


def quantile(values, q):
    data = sorted(values)
    need(data and 0 <= q <= 1, 'invalid probability or no values')
    x = (len(data)-1)*q
    i = int(x)
    return data[i] + (x-i)*(data[min(len(data)-1, i+1)]-data[i])


def describe(values):
    return dict(n=len(values), low=min(values), median=median(values), mean=mean(values),
                p95=quantile(values, .95), p99=quantile(values, .99), high=max(values))


def intervals(samples, start, finish):
    need(0 < start < finish and samples[0]['t'] <= start and samples[-1]['t'] >= finish,
         "meter must bracket the complete window")
    for left, right in zip(samples, samples[1:]):
        a, b = left['t'], right['t']
        if start < b and finish > a:
            yield left, right, max(a, start), min(b, finish)


def integral(rows, key):
    # Linear interpolation at both fractional boundaries. No extrapolation.
    total = changes = 0
    for left, right, low, high in rows:
        a, b = left[key], right[key]
        need(all(type(x) in (int,float) and math.isfinite(x) and 0 < x < 250
                 for x in (a,b)), 'invalid power reading')
        changes += (a != b)
        fraction = ((low+high)*.5 - left['t']) / (right['t']-left['t'])
        total += (high-low)*(a + fraction*(b-a))
    return total, changes


def window(samples, start, end, tail=0):
    need(tail >= 0 and end > start, 'invalid window')
    rows = list(intervals(samples, start, end+tail))
    active = list(intervals(samples, start, end))
    main = [x for x in samples if start <= x['t'] <= end]
    full = [x for x in samples if start <= x['t'] <= end+tail]
    watts, changes = integral(rows, 'PSTR')
    result = dict(seconds=end-start, tail_s=tail, samples=len(full), changes=changes)
    # No absolute energy claim if a job is comparable to the sensor update
    # interval and no tail was measured, or the rail did not move.
    if changes >= 3 and end + tail - start >= 6:
        result.update(system_J=watts, system_W=watts/(end+tail-start))
    if full:
        result.update(peak_C=max(x['TCMb'] for x in full), start_C=full[0]['TCMb'])
        for key in ('F0Ac','F1Ac','F0Tg','F1Tg'):
            v = [r[key] for r in full if r.get(key) is not None]
            if v:
                result[key+'_max'] = max(v)
    for key in ('PDBR','PHPC','PSTR','brightness','actual_brightness','screen_asleep','sample_ms','TCMb',
                'linux_cpu0_mhz','linux_cpu1_mhz','linux_cpu2_mhz','linux_gpu_mhz','cap_mhz',
                'F0Ac','F1Ac','requested_mhz','linux_cpu0_limit_mhz','linux_cpu1_limit_mhz','linux_cpu2_limit_mhz'):
        v = [r[key] for r in main if r.get(key) is not None]
        if v:
            result[key+'_median'] = median(v)
            if key in ('brightness','actual_brightness','screen_asleep','cap_mhz','requested_mhz'):
                result[key+'_change'] = max(v)-min(v)
    for key in ('cpu_W','gpu_W','dram_W','ane_W','ave_W','avd_W','amcc_W','dcs_W','disp_W','fab_W',
                'm0_busy','m1_busy','p_busy','gpu_busy','m0_off','m1_off','p_off','gpu_off'):
        if active and all(x.get(key) is not None for _,x,_,_ in active):
            result[key] = sum(x[key]*(hi-lo) for _,x,lo,hi in active)/(end-start)
    for zone in ('m0','m1','p','gpu'):
        def weight(row):
            _,x,lo,hi=row
            return (hi-lo)*(x.get(zone+'_busy') or 0)
        w=sum(map(weight,active))
        if w and all(x.get(zone+'_mhz') is not None or not x.get(zone+'_busy') for _,x,_,_ in active):
            result[zone+'_active_mhz']=sum((row[1].get(zone+'_mhz') or 0)*weight(row) for row in active)/w
    if len(main)>=2:
        a,b=main[0],main[-1]
        if 'ticks' in a and 'ticks' in b:
            d=[y-x for x,y in zip(a['ticks'],b['ticks'])]
            if min(d)>=0 and sum(d):
                result['cpu_busy_pct']=100*(1-d[2]/sum(d))
        for key in ('faults','swapins','swapouts','compressions','decompressions','pageins',
                    'interrupts','context_switches','pgmajfault','workingset_refault_file','linux_gpu_busy_ns'):
            if key in a and key in b and b[key] >= a[key]:
                result[key+'_s']=(b[key]-a[key])/(b['t']-a['t'])
    return result


def verify(samples, interval, ceiling=85, *, expected_ac=1):
    need(len(samples) >= 2 and 0.1 <= interval <= 1 and 0 < ceiling <= 90, 'sample count or cadence')
    need(expected_ac in (0,1), 'power source')
    for x in samples:
        need(type(x['ac']) is int and x['ac']==expected_ac and qualified_thermal(x)
             and 0 < x['TCMb'] < ceiling,
             'power or thermal qualification failed')
        need(0 < x['PSTR'] < 250 and math.isfinite(x['t']), 'invalid meter reading')
    for a,b in zip(samples, samples[1:]):
        need(0 < b['t']-a['t'] <= 2*interval + .05, 'telemetry gap or timestamps out of order')


def report(directory):
    directory=Path(directory)
    events=read(directory/'events.jsonl')
    s=read(directory/'samples.jsonl')
    need(events[0]['event']=='open' and events[-1]['event']=='close', 'session did not complete')
    need(not any(e['event']=='abort' for e in events), 'session aborted')
    verify(s, events[0]['interval'], events[0]['ceiling'])
    meta=[e for e in events if e['event']=='env']
    need(len(meta)==2 and meta[0]['mode'] is not None and meta[0]['mode']==meta[1]['mode']
         and all(x['ac'] for x in meta),
         'power state changed')
    for key in ('governor','limits_mhz','clusters','kernel','build','page_size'):
        need(meta[0].get(key)==meta[1].get(key), 'changed '+key)
    need([e['name'] for e in events if e['event']=='launch'] ==
         [e['name'] for e in events if e['event']=='done'], 'unpaired job')
    out={}
    last=s[0]['t']
    for job in (e for e in events if e['event']=='done'):
        name=job['name']
        need(name not in out and job['start']>=last, 'repeated label or overlap')
        last=job['end']+job['tail']
        out[name]=window(s, job['start'], job['end'], job['tail'])
    need(out, 'no jobs')
    return out


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    print(json.dumps(report(p.parse_args().folder), indent=2, allow_nan=False))
