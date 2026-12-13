"""Verify the shared 4-sequence experiment. All latencies start at group arrival."""
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prefix.report import EXPECTED
from windows import need,read

MODES=('serial','pairs','four','lead')
WIDTHS={'serial':(1,1,1,1),'pairs':(2,2),'four':(4,),'lead':(1,3)}


def order():
    return [(MODES[(i+j)%4],i+1) for i in range(4) for j in (0,1,3,2)]


def header(h,mode,backend):
    check=mode=='check'
    need(mode in MODES or check,'unknown group schedule')
    need(h['event']==('checked' if check else 'ready') and h['mode']==mode and h['backend']==backend
         and h['protocol']==1 and h['build']==10280 and h['commit'].startswith('61881b1f7')
         and h['ctx']==2048 and h['unified'] is True and h['offloaded']==17 and h['sequences']==4
         and h['cancel_cases']==(16 if check else 0) and
         all(h[k]==EXPECTED[k] for k in ('fixture_sha256','input_sha256','output_sha256')),
         'inconsistent multi-sequence control')


def validate(rows,mode,backend):
    h,start,end,*groups,footer=rows
    header(h,mode,backend)
    need(len(groups)==8 and start=={'event':'start'} and end=={'event':'end'} and
         footer==dict(event='complete',checked_ids=160),'incomplete fork job')
    for i,g in enumerate(groups):
        need(g['event']=='group' and g['index']==i and g['rotation']==i%4
             and g['output_sha256']==EXPECTED['output_sha256'],'wrong rotation or output')
        a,b=g['first_ns'],g['total_ns']
        need(len(a)==len(b)==4 and all(type(x) is int for x in [*a,*b,g['duration_ns']]),'timing fields')
        last=offset=0
        for n in WIDTHS[mode]:
            need(last<a[offset]<b[offset]<=g['duration_ns']
                 and len(set(a[offset:offset+n]))==len(set(b[offset:offset+n]))==1,'lane timing')
            last=b[offset]
            offset+=n
    return groups


def results(folder,jobs,backend):
    need(list(jobs)==['verify']+[f'{m}-{i}' for m,i in order()],'fork order')
    checked,=read(folder/'verify.out')
    header(checked,'check',backend)
    data={k:[] for k in MODES}
    for mode,i in order():
        name=f'{mode}-{i}'
        j=jobs[name]
        groups=validate(read(folder/(name+'.out')),mode,backend)
        need(j['tail_s']==6 and abs(sum(g['duration_ns'] for g in groups)/1e9-j['seconds'])<.05,
             'misaligned gated job')
        data[mode].append(dict(first_token=median(g['first_ns'][0] for g in groups)/1e6,
                               first_answer=median(g['total_ns'][0] for g in groups)/1e6,
                               mean_answer=median(sum(g['total_ns'])/4 for g in groups)/1e6,
                               complete=median(g['duration_ns'] for g in groups)/1e6,
                               per_group_J=j['system_J']/len(groups)))
    return data
