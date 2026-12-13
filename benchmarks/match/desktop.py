#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One six-minute quiet/timer crossover, with separate AC and battery runs."""
import argparse
import json
import os
from pathlib import Path
import re
from statistics import median
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from measure import Session, check, clock, interrupted
from windows import read, verify, window, need
from pace_report import validate
import series

ORDER=('quiet','timer','timer','quiet','timer','quiet','quiet','timer')
SOURCES={'ac':1,'battery':0}
SEC=45
LIMIT=75


def inspect_power(r,ac):
    need(r.get('screen_asleep')==0,'screen off or unknown')
    need(type(r.get('brightness')) in (float,int) and 0<=r['brightness']<=1,'panel state unknown')
    need(type(r.get('capacity_pct')) in (float,int) and 40<=r['capacity_pct']<=100,
         'charge below 40% or unknown')
    need(r.get('charging') in (0,1),'charging state unknown')
    if r.get('guard')=='ilinux-thermald':
        need(ac or r.get('discharging')==1,'pack is not discharging')
    else:
        need(r.get('external')==ac,'power sources disagree')
    need(ac or r['charging']==0,'charging on battery')


class Desktop(Session):
    def __init__(self,*args,source,**kw):
        self.ac=SOURCES[source]
        super().__init__(*args,interval_ms=1000,ceiling=LIMIT,**kw)

    def check_sample(self,r):
        check(r,self.limit,expected_ac=self.ac)
        inspect_power(r,self.ac)


def metadata(ac):
    if sys.platform=='darwin':
        from mac import env
        state=env()
        need(state['chip']=='Apple M5 Max' and state['mode'] is not None and
             state['ac']==bool(ac) and 40<=state['percent']<=100,'check Mac, charge and source')
        return state
    from linux import qualify
    return qualify(expected_ac=ac)


def sequence(single):
    need(single in (None,'quiet','timer'),'unknown desktop comparison')
    return ORDER if single is None else (single,)


def schedule(s,single):
    s.cool(threshold=64,minimum=25,timeout=55)
    for i,kind in enumerate(sequence(single)):
        if i:
            s.wait(1.5)
        name=f'{kind}-{i+1}'
        if kind=='timer':
            series.paced(s,name,SEC,0,'default',0)
        else:
            t=s.mark('launch',name=name,gate=False,tail=0)
            s.wait(SEC)
            s.mark('done',name=name,start=t,end=clock(),tail=0)
            s.wait(1.2)
    s.wait(3)


def conditions(events,samples):
    first,*_,last=events
    need(first['event']=='open' and first['interval']==1 and first['ceiling']==LIMIT
         and last['event']=='close' and not any(e['event']=='abort' for e in events),
         'incomplete or unguarded desktop run')
    plan,=[e for e in events if e['event']=='plan']
    need(plan['name']=='desktop' and plan['source'] in SOURCES,'wrong plan')
    ac=SOURCES[plan['source']]
    verify(samples,1,LIMIT,expected_ac=ac)
    for r in samples:
        inspect_power(r,ac)
    a,b=[e for e in events if e['event']=='env']
    need(a['ac']==b['ac']==bool(ac) and a['mode'] is not None,'source changed')
    for k in ('os','mode','build','kernel','governor','clusters','limits_mhz','page_size'):
        need(a.get(k)==b.get(k),'environment changed '+k)
    need(all((r.get('guard')=='ilinux-thermald')==('kernel' in a) for r in samples),
         'meter mismatch')
    return plan['source'],a['mode'],sequence(plan.get('single'))


def detail(samples,start,end):
    # Avoid the first seven seconds of supply response and the boundary.
    middle=window(samples,start+7,start+42)
    full=window(samples,start,end)
    need('system_W' in middle and 'system_W' in full,'no changing power interval')
    d=dict(core_W=middle['system_W'],full_W=full['system_W'],p50_W=middle['PSTR_median'],
           full_J=full['system_J'],peak_C=full['peak_C'],changes=middle['changes'])
    for k in ('brightness_median','PDBR_median','F0Ac_median','F1Ac_median',
              'cpu_busy_pct','cpu_W','gpu_W','dram_W','disp_W','context_switches_s'):
        if k in middle:
            d[k]=middle[k]
    group=[r for r in samples if start+7<=r['t']<=start+42]
    # Battery current is filtered and can trail transitions. This diagnostic
    # uses the signed discharge samples only. Never substitute it for PSTR.
    if group and all(r['ac']==0 and type(r.get('pack_A')) in (float,int)
                     and type(r.get('pack_V')) in (float,int)
                     and -30<r['pack_A']<0 and 5<=r['pack_V']<30 for r in group):
        d['pack_discharge_p50_W']=median(-r['pack_A']*r['pack_V'] for r in group)
    return d


def summarize(folder):
    events=read(folder/'events.jsonl')
    samples=read(folder/'samples.jsonl')
    source,mode,order=conditions(events,samples)
    jobs=[e for e in events if e['event']=='done']
    starts=[e for e in events if e['event']=='launch']
    expected=[f'{k}-{i+1}' for i,k in enumerate(order)]
    need([e['name'] for e in starts]==[e['name'] for e in jobs]==expected,'wrong schedule')
    result=[]
    prev=samples[0]['t']
    for i,(kind,launch,j) in enumerate(zip(order,starts,jobs)):
        start,end=j['start'],j['end']
        need(abs(start-launch['t'])<.1 and SEC-.25<=end-start<SEC+1 and
             (24.9<=start-prev<=56 if not i else 2<=start-prev<=4) and j['tail']==0,
             'unexpected duration or gap')
        prev=end
        d=detail(samples,start,end)
        if kind=='timer':
            h,_,f=validate(read(folder/(j['name']+'.out')))
            a=h['begin_ns']/1e9
            z=a+f['elapsed_ns']/1e9
            need(h['seconds']==SEC and h['policy']=='default' and h['workers']==h['chains']==0
                 and start<=a<z<=end,'expected only the foreground check')
            d.update(late=f['miss'],skipped=f['skipped'],p99_us=f['response_us'][2])
        result.append(dict(kind=kind,**d))
    differences=[]
    for a,b in zip(result[::2],result[1::2]):
        quiet,timer=sorted((a,b),key=lambda x:x['kind'])
        differences.append(timer['core_W']-quiet['core_W'])
    return dict(protocol=1,source=source,mode=mode,samples=len(samples),periods=result,
                design='crossover' if len(order)>1 else 'single',
                charge_pct=[samples[0]['capacity_pct'],samples[-1]['capacity_pct']],
                charging=sorted(set(r['charging'] for r in samples)),
                brightness=[min(r['brightness'] for r in samples),max(r['brightness'] for r in samples)],
                watts={k:median(r['core_W'] for r in result if r['kind']==k) for k in sorted(set(order))},
                timer_minus_quiet_W=differences,paired_W=median(differences) if differences else None)


def run(source,name,deadline,single=None):
    from linux import exclusive
    need(os.geteuid()!=0 and sys.platform in ('darwin','linux'),'ordinary desktop account required')
    need(re.fullmatch(r'[a-zA-Z0-9_-]{1,50}',name),'use a fresh simple label')
    need(time.time()+(445 if single is None else 120)<deadline,'insufficient desktop run budget')
    target=series.OUT/'raw'/name
    ac=SOURCES[source]
    meter=([series.BIN/'meter','1000','0','--desktop'] if sys.platform=='darwin' else
           [sys.executable,'-I','-B',HERE/'linux_meter.py','--count','0','--interval-ms','1000','--desktop'])
    with exclusive(),interrupted():
        before=metadata(ac)
        with Desktop(target,meter,source=source,deadline=deadline) as s:
            s.mark('env',**before)
            s.mark('plan',name='desktop',source=source,single=single)
            schedule(s,single)
            after=metadata(ac)
            s.mark('env',**after)
            s.poll(0)
        result=summarize(target)
        with (target/'desktop.json').open('x') as out:
            out.write(json.dumps(result,indent=2,allow_nan=False)+'\n')
        print(source,'checked periods',len(result['periods']),'samples',result['samples'])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',choices=(*SOURCES,'report'))
    p.add_argument('label',help='fresh name or existing folder for report')
    p.add_argument('--single',choices=('quiet','timer'),help='one independent period before auto-dimming')
    p.add_argument('--deadline',type=int,default=int(time.time())+480)
    args=p.parse_args()
    os.umask(0o077)
    if args.source=='report':
        if args.single:
            p.error('report reads the recorded design')
        print(json.dumps(summarize(Path(args.label)),indent=2,allow_nan=False))
    else:
        run(args.source,args.label,args.deadline,args.single)
