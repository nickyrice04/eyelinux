# SPDX-License-Identifier: MIT
"""Common schedules. Use matching runs and the same inputs on both sides."""
from pathlib import Path
import json
import shutil
import sys
import tempfile
from measure import clock

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
OUT=ROOT/'build/match'
BIN=OUT/'bin'


def idle(s):
    s.wait(12)
    start=s.mark('launch',name='idle',gate=False,tail=0)
    s.wait(120)
    s.mark('done',name='idle',start=start,end=clock(),tail=0)


def paced(s, name, seconds, workers, policy, chains, *, tail=0):
    exe=BIN/'pace'
    if not exe.exists() and not chains and sys.platform=='linux':
        exe=BIN/'pace-cpu'
    s.job(name,[exe,str(seconds),str(workers),policy,str(chains)],timeout=seconds+8,tail=tail)


def calibrate(s):
    for workers,chains in [(0,0),(1,0),(2,0),(0,1),(0,4),(2,4)]:
        s.cool(threshold=64,minimum=5)
        paced(s,f'cal-{workers}-{chains}',8,workers,'default',chains,tail=6)


def priorities(s):
    # Linux lowers the scheduling priority of the worker threads only. Mac uses QoS.
    # Deliberately compare within each OS, as the APIs are not equivalent.
    policies=['default','background']
    if sys.platform=='darwin':
        policies.append('interactive')
    for i in range(4):
        order=policies if i%2==0 else policies[::-1]
        for policy in order:
            s.cool(threshold=64,minimum=6)
            paced(s,f'priority-{policy}-{i+1}',8,1,policy,0,tail=6)


def fixed_order(mac):
    modes=('default','background','utility','interactive') if mac else ('default','background')
    for i in range(4):
        for j in ((0,1,3,2) if mac else (0,1)):
            mode=modes[(i+j)%len(modes)]
            yield mode+'-'+str(i+1),mode


def fixed(s):
    exe=BIN/'pace'
    if not exe.exists() and sys.platform=='linux':
        exe=BIN/'pace-cpu'
    for name,mode in fixed_order(sys.platform=='darwin'):
        s.cool(threshold=61,minimum=6)
        s.job(name,[exe,'--fixed',mode],gate=True,tail=6,timeout=50)


def series(s, workers, chains):
    # A 30-minute duty cycle built from 30 bounded work windows. Cool longer
    # if necessary. The wall time includes 15 seconds recovery each minute.
    s.cool(threshold=63,minimum=8)
    for i in range(30):
        if i:
            s.cool(threshold=70,minimum=0)
        begin=clock()
        paced(s,f'work-{i+1:02}',45,workers,'default',chains)
        s.wait(max(12,60-(clock()-begin)))


def cpu(s):
    series(s,1,0)


def gpu(s):
    series(s,0,4)


def mixed(s):
    series(s,1,4)


def gaps(s):
    for i in range(3):
        s.cool(threshold=64,minimum=6)
        s.job(f'gap-{i+1}',[BIN/'gap','--run'],tail=6,timeout=45)


def experts(s):
    d=OUT/'experts'
    shaders=[d/'basic.spv',d/'subgroup.spv'] if sys.platform=='linux' else []
    for i in range(4):
        s.cool(threshold=62,minimum=7)
        s.job(f'replay-{i+1}',[d/'run','--run','fixture',*shaders],tail=6,timeout=60)


def forks(s,fixture):
    from prefix.fork_report import order
    exe=OUT/'prefix/llama-prefix'
    s.cool(threshold=60,minimum=8)
    s.job('verify',[exe,fixture,'--fork-check'],tail=6,timeout=60)
    for mode,i in order():
        s.cool(threshold=61,minimum=5)
        s.job(f'{mode}-{i}',[exe,fixture,'--fork',mode,'--gate'],gate=True,tail=6,timeout=55)


def tiles(s):
    schemes=('serial','drain','packed','resident')
    s.cool(threshold=62,minimum=6)
    s.job('verify',[BIN/'tiles','--smoke'],tail=6,timeout=35)
    for rep in range(4):
        for p in (0,1,3,2):
            mode=schemes[(p+rep)%4]
            s.cool(threshold=62,minimum=6)
            s.job(f'{mode}-{rep+1}',[BIN/'tiles',mode,'--gate'],gate=True,tail=6,timeout=45)


def peak(s):
    # cpubench calibrates with a single worker first. The requested seconds
    # refer to its timed kernel only. Never quote per-kernel power from this.
    cases = [('freq',1), ('sort',1), ('sme_f32',1), ('syscall',1), ('pingpong',1)]
    cases += [(op,n) for n in (1,6,12,18) for op in ('intmix','sgemm','fma')]
    for rep in range(5):
        for op,n in (cases if rep%2 == 0 else cases[::-1]):
            s.cool(threshold=62,minimum=5)
            args = [BIN/'cpubench',op,'-t',str(n),'-s','0.35','-r','1']
            s.job(f'{op}-{n}-{rep+1}',args,tail=2,timeout=15)


def memory(s):
    for n in (1,6,18):
        s.cool(threshold=62,minimum=8)
        s.job(f'stream-{n}',[BIN/'membench','stream','-t',str(n),'-m','1024','-r','10'],
              tail=6,timeout=45)
    s.cool(threshold=62,minimum=8)
    s.job('fault',[BIN/'membench','fault','-m','1024','-r','7'],tail=6,timeout=30)
    s.cool(threshold=62,minimum=8)
    s.job('latency',[BIN/'membench','latency','-m','512'],tail=6,timeout=90)


def transactions(s):
    if shutil.disk_usage(s.root).free < 1 << 30:
        raise RuntimeError('not enough free space for temporary WAL files')
    s.cool(threshold=62,minimum=6)
    s.job('transactions',[sys.executable,'-I','-B',HERE/'transactions.py',s.root],
          timeout=120,tail=6)


def tools(s):
    import dispatch
    for rep,order in enumerate(dispatch.ORDERS):
        for mode in order:
            s.cool(threshold=63,minimum=5)
            s.job(f'{mode}-{rep+1}',[sys.executable,'-I','-B',HERE/'dispatch.py',mode],
                  timeout=40,tail=6)


def layout(s):
    if shutil.disk_usage(s.root).free < 2 << 30:
        raise RuntimeError('not enough free space for temporary row files')
    s.cool(threshold=62,minimum=8)
    s.job('layout',[BIN/'layout','--run'],timeout=135,tail=6)


def storage(s):
    # One new synthetic file. Three 1 GiB writes plus bounded small writes.
    if shutil.disk_usage(s.root).free < 4 << 30:
        raise RuntimeError('not enough storage headroom')
    with tempfile.TemporaryDirectory(dir=s.root,prefix='scratch-') as tmp:
        scratch = Path(tmp)/'bench.dat'
        for rep in range(3):
            for mode,n,bs in [('seqwrite',1,8192),('seqread',1,8192),('seqread',4,8192),
                              ('randread',1,4),('randread',8,4),('randread',1,16),
                              ('fullsyncwrite',1,4)]:
                name = f'{mode}-{n}-{bs}-{rep+1}'
                s.cool(threshold=62,minimum=4)
                s.job(name,[BIN/'storbench',mode,scratch,'-m','1024','-b',str(bs),
                            '-t',str(n),'-s','2'],tail=3,timeout=35)
                data = json.loads((s.root/(name+'.out')).read_text())
                if not (scratch.stat().st_size==1<<30 and data['file_MiB']==1024 and
                        data['IOPS']>0 and data['MB_per_s']>0 and data['test']==mode and
                        data['block_KiB']==bs and data['threads']==n):
                    raise ValueError('incomplete storage job')


def graphics(s):
    modes=['draws','upload','alu','fill','readback']
    for i in range(3):
        for mode in (modes if i%2==0 else modes[::-1]):
            s.cool(threshold=62,minimum=6)
            s.job(f'gl-{mode}-{i+1}',[BIN/'glbench',mode],tail=6,timeout=35)


plans={fn.__name__:fn for fn in (idle,calibrate,priorities,cpu,gpu,mixed,gaps,tiles,peak,tools,experts,fixed,
                                  memory,transactions,layout,storage,graphics)}
