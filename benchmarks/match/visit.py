#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Preview a finite Linux schedule. --run explicitly selects the printed work."""
import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import linux
import readout
from windows import need, read, report

# Each group is a separate decision. Existing thermal and CPU policies stay intact.
GROUPS={
    'pilot':('idle','priorities','fixed'),
    'dispatch':('calibrate','submit','gaps','tiles'),
    'steady':('cpu','gpu','mixed'),
    'cache':('prefix','fixture'),
    'forks':('forks',),
    'tools':('tools',),
    'experts':('experts',),
    'memory':('memory','peak'),
    'disk':('transactions','layout','storage'),
    'gl':('graphics',),
    'video-check':('fingerprint',),
    'decoders':('decode','uhd'),
    'encoders':('encoding',),
}
LIMITS={'cpu':45,'gpu':45,'mixed':45,'peak':25,'tiles':20,'prefix':20,'encoding':30}
NOTES={
    'pilot':'Leave the screen and existing applications alone during the idle control.',
    'dispatch':'Native Apple Vulkan required. No query timestamps or AGX stats in the control.',
    'steady':'Three separate 30-minute series with recovery periods. Connect AC.',
    'cache':'Requires the verified b10280 Vulkan build and the pinned synthetic GGUF.',
    'forks':'Four sequence schedules with cancellation controls. Rebuild the b10280 helper first.',
    'tools':'Isolated Python workers and generated requests. No model, accounts or tools are contacted.',
    'experts':'Eight generated expert schedules on native Apple Vulkan. Requires the separate expert build.',
    'disk':'Uses temporary synthetic data and durability calls. Allow 4 GiB free.',
    'decoders':'Only for working VAAPI in the current session. No binding or setup.',
    'encoders':'Only with an existing approved Linux encoder. Eight synthetic videos, four-second tail.',
    'video-check':'Two short synthetic x264 runs, no audio or presentation.',
    'gl':'Offscreen OpenGL paths only. Inspect the renderer before interpreting.',
    'memory':'Synthetic anonymous memory and brief CPU bursts up to 18 workers.',
}


def schedule(group,label,raw):
    need(group in GROUPS and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,39}',label),
         'use a simple label of 1 to 40 characters')
    jobs=[]
    for plan in GROUPS[group]:
        name=label+'-'+plan
        target=raw/name
        need(plan in linux.PLANS and (plan in readout.PLANS or plan=='fingerprint'),'unknown plan')
        need(not target.exists() and not target.is_symlink(),'run name already used, select another label')
        jobs.append((plan,name,LIMITS.get(plan,15)))
    return jobs


def compare(plan,folder,reference):
    if plan=='fingerprint':
        from fingerprint import compare as compare_movie, FRAMES
        jobs=report(folder)
        need(list(jobs)==['fingerprint-1','fingerprint-2'],'missing fingerprint')
        events=read(folder/'events.jsonl')
        need([e['name'] for e in events if e['event']=='plan']==[plan],'wrong plan')
        a,b=[json.loads((folder/(k+'.out')).read_text()) for k in jobs]
        need(a==b and a['stream']==a['hash_muxer'] and
             a['source']['count']==a['decoded']['count']==FRAMES,'different fingerprint runs')
        return compare_movie(a,reference)
    values=readout.extract(plan,folder)
    need(values['system']=='linux','expected Linux results')
    with contextlib.redirect_stdout(io.StringIO()) as lines:
        readout.show(values,reference)
    with (folder/'comparison.md').open('x') as f:
        f.write(lines.getvalue())
    return values


def execute(jobs,reference_dir):
    # Load every reference before starting. Missing support stops the group.
    references={p:readout.load_reference(p,reference_dir) for p,_,_ in jobs}
    for plan,name,limit in jobs:
        print(f'Running {name}',flush=True)
        folder=linux.run(plan,name,limit_min=limit,cooldown=150)
        data=compare(plan,folder,references[plan])
        with (folder/'comparison.json').open('x') as f:
            f.write(json.dumps(data,allow_nan=False,indent=2)+'\n')
        print(f'Checked {name} under build/match/raw',flush=True)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('group',choices=GROUPS)
    p.add_argument('label',help='fresh run prefix')
    p.add_argument('--run',action='store_true',help='start this one group after the v10 checks')
    args=p.parse_args()
    os.umask(0o077)
    jobs=schedule(args.group,args.label,linux.OUT/'raw')
    print(NOTES[args.group])
    for plan,name,minutes in jobs:
        print(f'  {name}  ·  {minutes} min job limit')
    if not args.run:
        print('Preview only. Use --run after approval.')
        return
    linux.qualify()
    with linux.exclusive():
        # Re-check used names under the lock before spending time on any plan.
        jobs=schedule(args.group,args.label,linux.OUT/'raw')
        execute(jobs,readout.REFERENCE)
    print('Group complete. Review comparisons locally before changing any code.')


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,RuntimeError,KeyError,TypeError,IndexError,linux.sp.SubprocessError) as exc:
        sys.exit(f'Group stopped. Keep partial runs separate. {exc}')
