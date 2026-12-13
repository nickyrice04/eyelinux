#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read only the native v10 telemetry required by the guarded test controller."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time


def sensor_map(root):
    result={}
    for p in sorted((root/'sys/class/hwmon').glob('hwmon*/*_label')):
        if not re.fullmatch(r'(?:power|temp|fan)[0-9]+_label',p.name):
            continue
        label=p.read_text().strip().lower()
        key=None
        if p.name.startswith('temp') and 'tcmb' in label:
            key='TCMb'
        elif p.name.startswith('power'):
            key={'total system power':'PSTR','heatpipe power':'PHPC',
                 'ac input power':'PDTR'}.get(label)
            for name in ('PSTR','PDBR','PHPC','PDTR'):
                if label.removeprefix('smc ')==name.lower():
                    key=name
        elif p.name.startswith('fan'):
            match=re.fullmatch(r'(?:smc )?(?:fan\s*([12])|f([01])ac)',label)
            if match:
                key='F'+str(int(match[1])-1 if match[1] else int(match[2]))+'Ac'
        if key:
            if key in result:
                raise ValueError('ambiguous '+key)
            result[key]=p.with_name(p.name.removesuffix('_label')+'_input')
    # v10's daemon also accepts unlabelled fan1 and fan2 inputs. Require one
    # unambiguous SMC chip and never guess if the explicit assignments clash.
    if not {'F0Ac','F1Ac'} <= result.keys():
        chips=[p.parent for p in (root/'sys/class/hwmon').glob('hwmon*/name')
               if p.read_text().strip()=='macsmc_hwmon']
        if len(chips)==1:
            paths=sorted(chips[0].glob('fan*_input'))
            if [p.name for p in paths]==['fan1_input','fan2_input']:
                for key,p in zip(('F0Ac','F1Ac'),paths):
                    if result.setdefault(key,p)!=p:
                        raise ValueError('ambiguous fan assignment')
    if not {'PSTR','TCMb','F0Ac','F1Ac'} <= result.keys():
        raise ValueError('missing TCMb, PSTR or fans')
    return result


def number(path):
    return int(path.read_text().strip())


def external(root):
    flags=[number(p) for p in (root/'sys/class/power_supply').glob('*/online')]
    if not flags or set(flags)-{0,1}:
        raise ValueError('ambiguous power source')
    return int(any(flags))


def desktop_battery(root):
    packs=[p.parent for p in (root/'sys/class/power_supply').glob('*/type')
           if p.read_text().strip()=='Battery' and
           (not (p.parent/'scope').exists() or (p.parent/'scope').read_text().strip()!='Device')]
    if len(packs)!=1:
        raise ValueError('expected one system battery')
    p=packs[0]
    state=(p/'status').read_text().strip()
    if state not in ('Discharging','Charging','Full','Not charging'):
        raise ValueError('ambiguous battery status')
    result=dict(capacity_pct=number(p/'capacity'),charging=int(state=='Charging'),
                discharging=int(state=='Discharging'))
    if (p/'voltage_now').is_file() and (p/'current_now').is_file():
        v=number(p/'voltage_now')/1e6
        a=abs(number(p/'current_now'))/1e6
        if 5<=v<30 and a<30 and state in ('Charging','Discharging'):
            result.update(pack_V=v,pack_A=a if state=='Charging' else -a)
    return result


def policy_dirs(root):
    dirs=list((root/'sys/devices/system/cpu/cpufreq').glob('policy[0-9]*'))
    if len(dirs)!=3:
        raise ValueError('expected three cpufreq policies')
    return sorted(dirs,key=lambda p:int(p.name[6:]))


def gpu_read(stats):
    fields={}
    for line in stats.splitlines():
        pair=line.split()
        if len(pair)==2:
            fields[pair[0]]=pair[1]
    current=fields.get('achieved_frequency_hz','')
    busy=fields.get('busy_ns','')
    return {'linux_gpu_mhz':int(current)/1e6 if fields.get('pstate_status')=='valid' and
            current.isdigit() and 0<int(current)<3e9 else None,
            'linux_gpu_busy_ns':int(busy) if busy.isdigit() and int(busy)<2**63 else None}


def thermald(root,now):
    state=json.loads((root/'run/ilinux-cpu/thermal.json').read_text())
    if (not -.25<=now-state['t']<4 or type(state.get('die_c')) not in (float,int)
        or not 0<state['die_c']<85 or not 0<state['cap_khz']<6000000):
        raise ValueError('missing, stale or hot thermal service state')
    return state


def snapshot(root, sensors, policies, gpu=None):
    sample={'ac':external(root)}
    for key,p in sensors.items():
        value=number(p)
        if key.startswith('F') and not 0<=value<10000:
            raise ValueError('unreadable fan')
        sample[key]=value/(1000 if key=='TCMb' else 1e6 if key.startswith('P') else 1)
    state=thermald(root,time.time())
    # A fresh iLinux thermal daemon heartbeat. No macOS thermal class inferred.
    sample.update(guard='ilinux-thermald',daemon_C=state['die_c'],cap_mhz=state['cap_khz']/1000)
    if type(state.get('requested_khz')) is int:
        sample['requested_mhz']=state['requested_khz']/1000
    for i,policy in enumerate(policies):
        sample[f'linux_cpu{i}_mhz']=number(policy/'scaling_cur_freq')/1000
        sample[f'linux_cpu{i}_limit_mhz']=number(policy/'scaling_max_freq')/1000
    for line in (root/'proc/stat').read_text().splitlines():
        f=line.split()
        if f and f[0] in ('intr','ctxt'):
            sample[{'intr':'interrupts','ctxt':'context_switches'}[f[0]]]=int(f[1])
        elif f and f[0]=='cpu':
            user,nice,system,idle,iowait,irq,softirq,steal=map(int,f[1:9])
            sample['ticks']=[user,system+irq+softirq+steal,idle+iowait,nice]
    for line in (root/'proc/vmstat').read_text().splitlines():
        name,value=line.split()[:2]
        if name in ('pgfault','pswpin','pswpout','pgmajfault','workingset_refault_file'):
            sample[{'pgfault':'faults','pswpin':'swapins','pswpout':'swapouts'}.get(name,name)]=int(value)
    panel=root/'sys/class/backlight/apple-panel-bl'
    if (panel/'brightness').is_file():
        sample['brightness']=number(panel/'brightness')/number(panel/'max_brightness')
    if (panel/'actual_brightness').is_file():
        sample['actual_brightness']=number(panel/'actual_brightness')/number(panel/'max_brightness')
    if (panel/'bl_power').is_file():
        sample['screen_asleep']=int(number(panel/'bl_power')!=0)
    if gpu:
        sample.update(gpu_read(gpu.read_text()))
    return sample


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--interval-ms',type=int,choices=(250,500,1000),default=500)
    p.add_argument('--count',type=int,default=1)
    p.add_argument('--gpu',action='store_true',help='Read valid AGX clocks only during GPU work')
    p.add_argument('--desktop',action='store_true',help='Also read numeric system battery data')
    args=p.parse_args()
    if sys.platform!='linux' or os.geteuid()==0 or not 0<=args.count<=7200:
        p.error('ordinary Linux user and bounded sample count required')
    root=Path('/')
    sensors=sensor_map(root)
    policies=policy_dirs(root)
    gpu=None
    if args.gpu:
        devices=list(root.glob('sys/class/drm/renderD*/device/agx_stats'))
        if len(devices)==1:
            gpu=devices[0]
    deadline=last=time.clock_gettime(time.CLOCK_MONOTONIC)
    i=0
    while not args.count or i<args.count:
        deadline+=args.interval_ms/1000
        time.sleep(max(0,deadline-time.clock_gettime(time.CLOCK_MONOTONIC)))
        t=time.clock_gettime(time.CLOCK_MONOTONIC)
        s=snapshot(root,sensors,policies,gpu)
        if args.desktop:
            s.update(desktop_battery(root))
        s.update(t=t,dt=t-last,sample_ms=1000*(time.clock_gettime(time.CLOCK_MONOTONIC)-t))
        print(json.dumps(s,allow_nan=False),flush=True)
        last=t
        i+=1


if __name__=='__main__':
    try:
        main()
    except (OSError,ValueError,KeyError,IndexError,TypeError,ZeroDivisionError):
        sys.exit('Meter stopped. Check power, thermal service, sensors and read permissions.')
