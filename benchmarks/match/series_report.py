#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Fixed-duration, thermal-guarded CPU, GPU and mixed series.

Keep work-only and full 60-second cycles separate. Cycles start at process
launch. The service clock starts just after launch/setup. Never extrapolate
across missing data, scale one OS's power by the other's idle baseline, or
treat a command-time percentile as a display presentation time.
"""
import argparse
from bisect import bisect_left, bisect_right
import json
from pathlib import Path
from statistics import mean, median
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows import describe, need, read, report, window
from pace_report import validate

PLANS = {(1,0): 'cpu', (0,4): 'gpu', (1,4): 'mixed'}


def cut(times, samples, start, end):
    lo = max(0, bisect_right(times, start)-1)
    hi = min(len(samples), bisect_left(times, end)+1)
    return samples[lo:hi]


def interpolate(samples, times, t, field):
    i=bisect_left(times, t)
    need(0 < i < len(samples), 'missing phase sample')
    left, right=samples[i-1],samples[i]
    a,b=left[field],right[field]
    if a is None or b is None:
        return None
    return a+(t-left['t'])/(right['t']-left['t'])*(b-a)


def aggregate(folder):
    windows = report(folder)
    need(list(windows)==[f'work-{i+1:02}' for i in range(30)], 'expected all 30 windows in order')
    events = read(folder/'events.jsonl')
    samples = read(folder/'samples.jsonl')
    times = [s['t'] for s in samples]
    jobs = [e for e in events if e['event']=='done']
    first = jobs[0]['start']
    need(all(b['start']-a['start'] >= 59.98 for a,b in zip(jobs,jobs[1:])), 'overlapping cycles')
    os_name = 'linux' if samples[0].get('guard')=='ilinux-thermald' else 'macos'
    result=[]
    signature=None
    phases = []
    workload = []
    for i, job in enumerate(jobs):
        label=job['name']
        h, records, f=validate(read(folder/(label+'.out')))
        key=h['workers'],h['chains']
        need(key in PLANS and h['seconds']==45 and h['policy']=='default', 'workload differs')
        need(h['backend'] in ('cpu','metal' if os_name=='macos' else 'vulkan'), 'wrong graphics backend')
        if signature is None:
            signature=key
        need(signature==key, 'changed workload within series')
        start = h['begin_ns']/1e9
        duration = f['elapsed_ns']/1e9
        finish = start+duration
        begin = job['start']
        need(begin<=start<finish<=job['end']<=begin+48, 'job boundaries')
        block = cut(times,samples,begin,begin+60)
        tick_times = [x['t'] for x in block]
        active = window(block,start,finish)
        cycle = window(block,begin,begin+60)
        recovery = window(block,begin+52,begin+60)
        need('system_J' in active and 'system_J' in cycle, 'flat rail during workload')
        m = dict(period=i+1, launch_s=begin-first, work_s=duration, setup_ms=1000*(start-begin),
                 scheduled=h['hz']*h['seconds'], served=f['serviced'], skipped=f['skipped'],
                 late=f['miss'], on_time=f['serviced']-f['miss'], chains=f['chains'],
                 blocks=f['blocks'], blocks_s=f['blocks']/duration,
                 work_system_J=active['system_J'], work_system_W=active['system_W'],
                 cycle_system_J=cycle['system_J'], cycle_system_W=cycle['system_W'],
                 end_recovery_W=recovery.get('system_W'), high_C=cycle['peak_C'],
                 late_or_skipped_pct=(f['skipped']+f['miss'])*100/(45*120))
        for k in ('wakeup_us','response_us','gpu_host_us'):
            if k in f:
                for q,x in zip(('p50','p95','p99','max'),f[k]):
                    m[k+'_'+q]=x
        for k in ('F0Ac_max','F1Ac_max','PDBR_median','PHPC_median','brightness_median',
                  'actual_brightness_median','screen_asleep_median','TCMb_median','cpu_busy_pct',
                  'cpu_W','gpu_W','dram_W','amcc_W','dcs_W','disp_W','m0_busy','m1_busy','p_busy',
                  'gpu_busy','m0_off','m1_off','p_off','gpu_off','m0_active_mhz','m1_active_mhz',
                  'p_active_mhz','gpu_active_mhz','linux_cpu0_mhz_median','linux_cpu1_mhz_median',
                  'linux_cpu2_mhz_median','linux_gpu_mhz_median','cap_mhz_median','linux_gpu_busy_ns_s',
                  'sample_ms_median','interrupts_s','context_switches_s','faults_s','pageins_s',
                  'compressions_s','swapins_s','swapouts_s'):
            if k in active:
                m[k]=active[k]
        result.append(m)
        phases.append([dict(watts=interpolate(block,tick_times,begin+k+.5,'PSTR'),
                            celsius=interpolate(block,tick_times,begin+k+.5,'TCMb')) for k in range(60)])
        workload.append(records)
    stats={}
    for key in result[0]:
        if key in ('period','launch_s') or not all(key in r and r[key] is not None for r in result):
            continue
        values=[r[key] for r in result]
        stats[key]=dict(**describe(values), first_five=median(values[:5]), last_five=median(values[-5:]))
    phases_median=[]
    for k in range(60):
        p=dict(second=k+.5)
        for name in ('watts','celsius'):
            values=[v[k][name] for v in phases]
            p[name]=median(values)
        if k<45:
            p['late']=sum(r[k]['miss'] for r in workload)
            p['skipped']=sum(r[k]['skipped'] for r in workload)
            p['blocks_s']=median(r[k]['blocks']*1e9/r[k]['dt_ns'] for r in workload)
        phases_median.append(p)
    totals={k:sum(r[k] for r in result) for k in
            ('served','late','skipped','on_time','scheduled','blocks','chains','work_s',
             'work_system_J','cycle_system_J')}
    totals.update(elapsed_s=jobs[-1]['start']+60-first, high_C=max(x['TCMb'] for x in samples),
                  on_time_pct=100*totals['on_time']/totals['scheduled'],
                  cycle_mean_W=totals['cycle_system_J']/1800,
                  on_time_per_kJ=totals['on_time']*1e3/totals['cycle_system_J'],
                  blocks_per_J=totals['blocks']/totals['cycle_system_J'])
    states={}
    for field in ('brightness','actual_brightness','screen_asleep','sample_ms','thermal',
                  'requested_mhz','cap_mhz','F0Ac','F1Ac','PDBR'):
        present=[x[field] for x in samples if x.get(field) is not None]
        if present:
            states[field]=describe(present)
    need(totals['on_time']+totals['skipped']+totals['late']==totals['scheduled']==162000,
         'missed slots not reconciled')
    return dict(version=1, platform=os_name, plan=PLANS[signature],
                workers=signature[0], chains_per_tick=signature[1], n_samples=len(samples),
                interval=events[0]['interval'], totals=totals, conditions=states, stats=stats,
                periods=result, median_phase=phases_median)


def period_rows(data):
    """Fixed, numeric per-cycle summaries. Omit clocks, paths and the source trace."""
    fields=('period','scheduled','on_time','late','skipped','late_or_skipped_pct',
            'wakeup_us_p99','response_us_p99','work_system_W','cycle_system_J','high_C')
    if data['workers']:
        fields+=('blocks_s',)
    if data['chains_per_tick']:
        fields+=('gpu_host_us_p99',)
    need(data['version']==1 and data['platform'] in ('macos','linux')
         and data['plan']==PLANS[(data['workers'],data['chains_per_tick'])]
         and len(data['periods'])==30,'unknown series')
    for i,row in enumerate(data['periods'],1):
        need(row['period']==i and sum(row[k] for k in ('late','skipped','on_time'))
             ==row['scheduled']==5400,'missing period or tick')
        values={k:row[k] for k in fields}
        need(all(type(v) in (int,float) and 0<=v<float('inf') for v in values.values()),
             'invalid period value')
        yield dict(protocol=1,system=data['platform'],plan=data['plan'],
                   **{k:round(v,6) for k,v in values.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--periods-only',action='store_true',help='one numeric summary per minute in JSONL')
    args=p.parse_args()
    data=aggregate(args.folder)
    if args.periods_only:
        for row in list(period_rows(data)):
            print(json.dumps(row,allow_nan=False))
    else:
        print(json.dumps(data,indent=2,allow_nan=False))
