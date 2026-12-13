#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One owner-selected, unprivileged test plan on the M5 Max. No changes to host policy."""
import argparse
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess as sp
import sys
import time
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from measure import Session, check, clock, interrupted
from linux_meter import external, policy_dirs, sensor_map, snapshot, number
import series
from series import ROOT, OUT, BIN
from codecs_test import decode, uhd, encoding

FIXTURE="6e1c1553d0709e2c3f06513b3d32e2d18fbba812a0d6f884e03acfabaebb14b6"
X264="c3ac57683f66981c6595002f750a72d64f95e047d72bc2f264780cc06d13431f"


def ensure(test,message):
    if not test:
        raise RuntimeError(message)


def environment(root=Path('/'), *, expected_ac=1):
    compatible=(root/'proc/device-tree/compatible').read_bytes().split(b'\0')
    ensure(b'apple,j716c' in compatible,'requires the physical J716c')
    ensure(expected_ac in (0,1) and external(root)==expected_ac,'wrong power source')
    dirs=policy_dirs(root)
    return dict(os="linux",kernel=platform.release(),ac=bool(expected_ac),mode="as-found",
                governor=[(p/'scaling_governor').read_text().strip() for p in dirs],
                limits_mhz=[number(p/'scaling_max_freq')/1000 for p in dirs],
                clusters=[int(p.name[6:]) for p in dirs],
                page_size=os.sysconf('SC_PAGESIZE'),python=platform.python_version())


def private_dir():
    for path in (ROOT/'build',OUT,OUT/'raw'):
        ensure(not path.is_symlink(),'refusing symlink output path')
        path.mkdir(mode=0o700,exist_ok=True)
        ensure(path.stat().st_uid==os.getuid(),'output path owner mismatch')
    ensure(shutil.disk_usage(OUT).free > 500_000_000,'insufficient scratch space')


def qualify(*,expected_ac=1):
    ensure(sys.platform=='linux' and os.geteuid()!=0 and platform.machine()=='aarch64',
           'ordinary user on native ARM64 Linux required')
    before=environment(expected_ac=expected_ac)
    ensure((Path('/sys/devices/system/cpu/online').read_text().strip()=='0-17'),
           'expected all 18 cores online')
    ensure(sp.run(['systemctl','is-active','--quiet','ilinux-thermald.service'],
                  timeout=6).returncode==0,'thermal service not active')
    return before


def fixture_path():
    path=Path(os.environ.get('MATCH_GGUF',ROOT/'build/eyelinux/fixture.gguf'))
    ensure(path.is_file() and not path.is_symlink() and path.stat().st_size==914081088,
           'set MATCH_GGUF to the pinned synthetic model')
    with path.open('rb') as f:
        ensure(hashlib.file_digest(f,'sha256').hexdigest()==FIXTURE,'wrong GGUF')
    return path


def check_fixture_job(path):
    rows=[json.loads(line) for line in path.read_text().splitlines()]
    ensure([(r['n_prompt'],r['n_gen']) for r in rows]==[(512,0),(2048,0),(0,128)],'wrong cases')
    for r in rows:
        ensure(r['build_number']==10280 and r['build_commit'].startswith('61881b1f7') and
               'vulkan' in r['backends'].lower() and 'apple' in r['gpu_info'].lower() and
               r['n_gpu_layers']==99 and r['n_threads']==6 and r['n_batch']==2048 and
               r['n_ubatch']==512 and len(r['samples_ts'])==5 and min(r['samples_ts'])>0,
               'wrong b10280 Vulkan configuration')


def fixture(s,path):
    exe=os.environ.get('MATCH_LLAMA_BENCH') or shutil.which('llama-bench')
    ensure(exe and Path(exe).is_absolute() and Path(exe).is_file(),'set MATCH_LLAMA_BENCH')
    for i in range(3):
        s.cool(threshold=62,minimum=10)
        name=f'fixture-{i+1}'
        s.job(name,[exe,'-m',path,'-ngl','99','-t','6','-b','2048','-ub','512',
                    '-p','512,2048','-n','128','-r','5','-o','jsonl'],tail=6,timeout=60)
        check_fixture_job(s.root/(name+'.out'))


def prefix(s,fixture):
    exe=OUT/'prefix/llama-prefix'
    s.cool(threshold=60,minimum=5)
    s.job('verify',[exe,fixture,'--smoke'],timeout=45,tail=6)
    for block,order in enumerate([('whole','split','reuse'),('reuse','split','whole'),
                                  ('split','reuse','whole'),('whole','reuse','split')]):
        for mode in order:
            s.cool(threshold=62,minimum=3)
            s.job(f'{mode}-{block+1}',[exe,fixture,mode,'8','--gate'],tail=6,timeout=60,gate=True)


def submit(s,queries=False):
    exe=OUT/'submit/vulkan/submit'
    extra=['--queries'] if queries else []
    s.cool(threshold=62,minimum=4)
    s.job('verify',[exe,'--smoke',*extra],timeout=35)
    for i in range(1 if queries else 3):
        s.cool(threshold=62,minimum=5)
        s.job(f'submit-{i+1}',[exe,'--run',*extra],tail=6)


def fingerprint(s):
    ff=shutil.which('ffmpeg')
    ensure(ff,'no installed FFmpeg')
    previous=None
    for i in range(2):
        s.cool(threshold=62,minimum=6)
        name=f'fingerprint-{i+1}'
        s.job(name,[sys.executable,'-I','-B',HERE/'video/fingerprint.py','--ffmpeg',ff],
              timeout=75,tail=4)
        observed=json.loads((s.root/(name+'.out')).read_text())
        ensure(observed['stream']==observed['hash_muxer'] and
               (previous is None or previous==observed),'inconsistent H.264 checks')
        previous=observed


def video(s):
    sys.path.insert(0,str(HERE/'video'))
    from video import probe, x264_args, encoded_hash
    ff=shutil.which("ffmpeg")
    ensure(ff,'no installed FFmpeg')
    versions=probe(ff)
    ensure(versions['ffmpeg'].lstrip("n")=="9.0.2" and str(versions['x264_revision'])=='3222'
           and versions['x264_commit']=='b35605a','different video build')
    s.mark('versions',**versions)
    for i in range(4):
        s.cool(threshold=60,minimum=12)
        name=f'x264-{i+1}'
        s.job(name,[ff,*x264_args()],tail=7,timeout=60)
        ensure(encoded_hash((s.root/(name+'.out')).read_bytes())==X264,'encoded digest drift')


def short_cpu(s):
    for n in (1,2,4,6):
        s.cool(threshold=62,minimum=6)
        s.job('fma-'+str(n),[BIN/'cpubench','fma','-t',str(n),'-r','3','-s','0.6'],tail=6,timeout=20)


PLANS=dict(prefix=prefix,forks=series.forks,submit=submit,timestamps=lambda s:submit(s,True),
           video=video,short_cpu=short_cpu,fixture=fixture,fingerprint=fingerprint,
           decode=decode,uhd=uhd,encoding=encoding,**series.plans)


@contextmanager
def exclusive():
    private_dir()
    fd=os.open(OUT,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:
        try:
            fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError('another test running in this checkout') from None
        yield
    finally:
        os.close(fd)


def ready(cooldown=0):
    before=qualify()
    root=Path('/')
    sensors,policies=sensor_map(root),policy_dirs(root)
    start=clock()
    while True:
        t=clock()
        sample=snapshot(root,sensors,policies)
        check(dict(sample,t=t,dt=1),85)
        if sample['TCMb']<65:
            return before,sample
        ensure(clock()-start<cooldown,'let the machine cool below 65 C')
        time.sleep(1)


def run(plan,name,*,limit_min=45,gpu_stats=False,cooldown=0):
    ensure(plan in PLANS and re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name or ''),
           'choose a supported plan and a fresh run name')
    ensure(1<=limit_min<=90,'limit must be 1 to 90 minutes')
    if gpu_stats and plan not in ('fixture','prefix','submit','timestamps','gaps','gpu','mixed','calibrate','graphics','tiles','experts'):
        raise ValueError('--gpu-stats only for a GPU plan')
    if limit_min<32 and plan in ('cpu','gpu','mixed'):
        raise ValueError('allow 32 minutes or more for a work series')
    before,_=ready(cooldown)
    deadline=time.time()+limit_min*60
    # Verify the large fixture before starting the live telemetry stream.
    extra=(fixture_path(),) if plan in ('prefix','fixture','forks') else ()
    interval=250 if plan in ('prefix','fixture','forks','submit','timestamps','video','fingerprint','layout',
                             'peak','graphics','memory','decode','uhd','fixed','encoding') else 500
    if plan in ('cpu','gpu','mixed','idle'):
        interval=1000
    meter=[sys.executable,'-I','-B',HERE/'linux_meter.py','--count','0','--interval-ms',str(interval)]
    if gpu_stats:
        meter.append('--gpu')
    dest=OUT/'raw'/name
    os.environ.update(MESA_SHADER_CACHE_DISABLE='true',XDG_CACHE_HOME=str(dest/'cache'),
                      TMPDIR=str(dest))
    with interrupted(), Session(dest,meter,deadline=deadline,interval_ms=interval) as s:
        s.mark('env',**before)
        s.mark('plan',name=plan,gpu_stats=gpu_stats)
        s.wait(5)
        PLANS[plan](s,*extra)
        s.wait(3)
        after=qualify()
        s.mark('env',**after)
        ensure(before==after,'environment changed during run')
    from windows import report
    checked=report(dest)
    print(f'Validated {len(checked)} complete windows. Check the workload-specific results separately.')
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('plan',choices=['check',*PLANS])
    p.add_argument('name',nargs='?',help='fresh simple name below build/match/raw')
    p.add_argument('--limit-min',type=int,choices=range(1,91),metavar='1..90',default=45)
    p.add_argument('--gpu-stats',action='store_true',help='Read AGX stats during a GPU pass')
    args=p.parse_args()
    os.umask(0o077)
    if args.plan=='check':
        before,sample=ready()
        print(json.dumps(dict(**before,temperature_C=sample['TCMb'],system_W=sample['PSTR'],
                              fans=[sample['F0Ac'],sample['F1Ac']],brightness=sample.get('brightness'))))
        return
    qualify()
    with exclusive():
        run(args.plan,args.name,limit_min=args.limit_min,gpu_stats=args.gpu_stats)


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,RuntimeError,KeyError,sp.SubprocessError) as exc:
        sys.exit(f'Plan stopped. Do not reuse incomplete results. {exc}')
