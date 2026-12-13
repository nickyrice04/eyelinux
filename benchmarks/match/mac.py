#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Mac benchmark plans. Invoke with caffeinate -i and a private scratch directory."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import subprocess as sp
import sys
import time
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from measure import Session, interrupted
import series
from codecs_test import decode, uhd, encoding

ROOT = HERE.parents[1]
OUT = ROOT / 'build/match'
BIN = OUT / 'bin'


def env():
    def read(*args):
        return sp.check_output(args, text=True, timeout=8).strip()
    batt = read('pmset','-g','batt')
    mode = re.search(r'^\s*(?:low)?powermode\s+(\d+)', read('pmset','-g'), re.M)
    return dict(os=platform.mac_ver()[0], build=read('sw_vers','-buildVersion'),
                chip=read('sysctl','-n','machdep.cpu.brand_string'),
                memory=int(read('sysctl','-n','hw.memsize')),
                mode=int(mode[1]) if mode else None, ac="AC Power" in batt,
                percent=int(re.search(r'(\d+)%',batt)[1]), clang=read('clang','--version').splitlines()[0],
                python=platform.python_version(), page_size=os.sysconf('SC_PAGESIZE'))


def prefix(s):
    for block, order in enumerate([('whole','split','reuse'),('reuse','split','whole'),
                                   ('split','reuse','whole'),('whole','reuse','split')]):
        for mode in order:
            s.cool(threshold=62, minimum=3)
            s.job(f'{mode}-{block+1}', [OUT/'prefix/llama-prefix',ROOT/'build/eyelinux/fixture.gguf',
                                       mode,'8','--gate'], tail=6, timeout=60, gate=True)


def submit(s):
    for i in range(3):
        s.cool(minimum=5)
        s.job(f'submit-{i+1}',[OUT/'submit/metal/submit','--run'],tail=6)


def native(s):
    for line in (ROOT/'benchmarks/native-parity-set.txt').read_text().splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        command,*args=line.split()
        if command not in {'cpubench','membench','glbench'}:
            raise ValueError(command)
        name='-'.join([command,args[0]]+([args[args.index('-t')+1]] if '-t' in args else []))
        s.cool(threshold=61,minimum=4)
        s.job(name,[BIN/command,*args],tail=3,timeout=95)
    for mode in ('latency','unified','bw','gemm','graph','fma'):
        s.cool(threshold=61,minimum=5)
        s.job(f'metal-{mode}',[BIN/'gpubench',mode],tail=3,timeout=45)


def qos(s):
    for i,order in enumerate([('ui','ui2','default','utility','bg'),
                              ('bg','utility','default','ui2','ui')]):
        for q in order:
            for n in (1,2) if i==0 else (2,1):
                s.cool(threshold=61,minimum=4)
                s.job(f'{q}-{n}-{i+1}',[BIN/'cpubench','fma','-t',str(n),'-s','1.5','-r','3',
                                       '-q',q,'-p','0.5'],tail=6,timeout=35)


def video(s,clamp=None):
    launch=['/usr/sbin/taskpolicy','-c',clamp] if clamp else []
    for i in range(4):
        s.cool(threshold=60,minimum=12)
        s.job(f'x264-{i+1}',launch+[OUT/'video/bin/ffmpeg','-nostdin','-v','error','-f','lavfi',
                             '-i','testsrc2=size=1920x1080:rate=30','-frames:v','2400','-c:v',
                             'libx264','-threads','16','-preset','medium','-crf','20',
                             '-f','hash','-hash','sha256','-'],tail=7,timeout=60)


def smoke(s):
    s.cool(minimum=1)
    s.job('prefix',[OUT/'prefix/llama-prefix',ROOT/'build/eyelinux/fixture.gguf',
                    'reuse','1','--gate'], tail=1, timeout=25,gate=True)
    s.job('probe',[BIN/'cpubench','freq','-r','1','-s','0.4'],tail=1)


def main(plans):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',choices=plans)
    p.add_argument('name',type=str)
    p.add_argument('--deadline',type=int,default=int(time.time())+3600,help='absolute Unix deadline')
    p.add_argument('--interval-ms',type=int,choices=(200,250,500,1000),default=500)
    args=p.parse_args()
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',args.name) or sys.platform!='darwin' or os.geteuid()==0:
        p.error('Use an ordinary Mac account and a simple run name')
    os.umask(0o077)
    before=env()
    if not before['ac']:
        p.error('AC power required')
    if before['mode'] is None:
        p.error('Unknown power mode')
    with interrupted(), Session(OUT/'raw'/args.name,[BIN/'meter',str(args.interval_ms),'0'],
                 interval_ms=args.interval_ms, deadline=args.deadline) as s:
        s.mark('env',**before)
        s.mark('plan',name=args.plan)
        s.wait(5)
        plans[args.plan](s)
        s.wait(3)
        after=env()
        s.mark('env',**after)
        if before['mode']!=after['mode'] or not after['ac']:
            raise RuntimeError('power settings changed')


def avcontrol(s):
    lib=ROOT.parent.parent/'seymour-guide/seymour/.venv/lib/python3.12/site-packages/cv2/.dylibs'
    if not lib.is_dir():
        raise RuntimeError('installed FFmpeg libraries unavailable')
    for i in range(4):
        s.cool(threshold=60,minimum=12)
        s.job(f'avcontrol-{i+1}',['/usr/bin/python3','-I','-B',HERE/'video/avcontrol.py',
                                 '--libdir',lib],tail=7,timeout=60)


def fixture(s):
    for i in range(3):
        s.cool(threshold=62,minimum=10)
        s.job(f'fixture-{i+1}',['llama-bench','-m',ROOT/'build/eyelinux/fixture.gguf','-ngl','99',
                               '-t','6','-b','2048','-ub','512','-p','512,2048','-n','128',
                               '-r','5','-o','jsonl'],tail=6,timeout=45)


def forks(s):
    series.forks(s,ROOT/'build/eyelinux/fixture.gguf')


def background(s):
    video(s,'background')


def utility(s):
    video(s,'utility')


def mlx_python():
    exe=os.environ.get('MLX_PYTHON')
    if not exe or not Path(exe).is_absolute():
        raise RuntimeError('point MLX_PYTHON at the trusted local interpreter')
    return exe


def trained(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=60,minimum=12)
    s.job('branches',[mlx_python(),'-I','-B',HERE/'branches.py',model,'--rounds','3'],
          timeout=325,tail=8)


def grouped(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=60,minimum=12)
    s.job('branches',[mlx_python(),'-I','-B',HERE/'branches.py',model,'--priority'],
          timeout=950,tail=8)


def isolation(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=60,minimum=12)
    s.job('isolate',[mlx_python(),'-I','-B',HERE/'isolation.py',model],timeout=395,tail=8)


def sparse(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=60,minimum=12)
    s.job('sparse',[mlx_python(),'-I','-B',HERE/'sparse.py',model],timeout=750,tail=8)


def inventories(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=60,minimum=12)
    s.job('inventory',[mlx_python(),'-I','-B',HERE/'sparse.py',model,'--documents'],timeout=820,tail=8)


def answers(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=60,minimum=12)
    s.job('eval',[mlx_python(),'-I','-B',HERE/'eval_readers.py',model],timeout=470,tail=8)
    s.cool(threshold=60,minimum=12)
    s.job('cli',[mlx_python(),'-I','-B',HERE.parent/'eyelinux/qwen4/run.py',model,
                 '--quality','--quality-rest','2','--native-gather',OUT/'gather-mlx','--prefill-readers','8',
                 '--lexical','random','--submit-every','1'],timeout=135,tail=8)


def resume(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=62,minimum=12)
    s.job('resume',[mlx_python(),'-I','-B',HERE/'resume.py',model],timeout=240,tail=8)


def trained_experts(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    for i in range(4):
        s.cool(threshold=62,minimum=7)
        s.job(f'replay-{i+1}',['bash',HERE/'experts/local.sh',model],timeout=60,tail=6)


def stride(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=60,minimum=12)
    s.job('stride',[mlx_python(),'-I','-B',HERE/'stride.py',model],timeout=815,tail=8)


def locality(s):
    model=Path(os.environ.get('QWEN4_MODEL',ROOT/'build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp'))
    s.cool(threshold=62,minimum=8)
    s.job('locality',[sys.executable,'-I','-B',HERE/'locality.py',model],timeout=240,tail=6)


def metal(s):
    modes = ['latency','unified','bw','gemm','graph','fma']
    for rep in range(3):
        for mode in (modes if rep%2 == 0 else modes[::-1]):
            s.cool(threshold=61,minimum=8)
            s.job(f'metal-{mode}-{rep+1}',[BIN/'gpubench',mode],tail=6,timeout=50)


def fingerprint(s):
    for i in range(2):
        s.cool(threshold=62,minimum=5)
        s.job(f'fingerprint-{i+1}',['/usr/sbin/taskpolicy','-c','background',sys.executable,
                  '-I','-B',HERE/'video/fingerprint.py','--ffmpeg',OUT/'video/bin/ffmpeg'],
                  timeout=75,tail=4)


def foreground(s):
    for i in range(4):
        for q in (['default','interactive'] if i%2==0 else ['interactive','default']):
            s.cool(threshold=64,minimum=5)
            series.paced(s,f'gpu-{q}-{i+1}',10,0,q,4,tail=6)


def encodecheck(s):
    encoding(s,smoke=True)


def display(s):
    from display_report import schedule
    for name,mode,rate in schedule():
        s.cool(threshold=62,minimum=6)
        s.job(name,[BIN/'display',mode,rate],gate=True,timeout=40,tail=6)


def delays(s):
    for i in range(3):
        for q in (['default','interactive','background'] if i%2==0 else ['background','interactive','default']):
            s.cool(threshold=65,minimum=4)
            series.paced(s,f'delay-{q}-{i+1}',8,1,q,0,tail=5)


if __name__ == '__main__':
    main({fn.__name__:fn for fn in (prefix,submit,native,qos,video,smoke,fixture,avcontrol,
         background,utility,trained,grouped,fingerprint,delays,foreground,locality,stride,metal,
         decode,uhd,encoding,encodecheck,display,trained_experts,isolation,sparse,inventories,answers,
         resume,forks)} | series.plans)
