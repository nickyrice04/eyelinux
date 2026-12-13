#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Experimental grouped, equal-shape Qwen4 suffixes after one evaluated prefix.
Only the fixed public benchmark fixture is accepted. No tools, prompts or cache files.
"""
import argparse
import os
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/'eyelinux/qwen4'),str(HERE.parent/'eyelinux')]
os.environ.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1')
from branch import Prefix, fixture, prepare
from run import digest, emit_json, Codec, STOP_IDS, version, MANIFEST

EXPECTED=[
    '16d48845f443a665536ddbd2c25a56e2683e863fbfe7dda7ab8e3e73fad5397a',
    '48f87fd080ebb87793d41514bef5538009ffc520e29a0ef8def9d36d506049fa',
    'be768855d7b1ac341842108f68a7ec9250b7d8c591238f30886c5a869249cd17',
    '14a63cf0b69386475726bad5146a13ed53791bd0e6562b27f9c1d256087666a1',
]
FIXTURE='c2113c8092375b7b76ca3940c7332301ca43553a0d2769e4b2dfe0e4d650da9e'
POLICIES=(1,2,4,'first')


def batches(policy):
    if policy=='first':
        return (1,3)
    if policy not in (1,2,4):
        raise ValueError('unknown grouping')
    return (policy,)*(4//policy)


def schedule(rep,priority):
    if priority:
        # Balanced four-period crossover twice with the second block mirrored.
        return tuple(POLICIES[(i+rep)%4] for i in ((0,1,3,2) if rep<4 else (2,3,1,0)))
    return [(1,2,4),(2,4,1),(4,1,2),(4,2,1),(2,1,4),(1,4,2)][rep]


def now():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def check(ok,why):
    if not ok:
        raise ValueError(why)


def replicate(value, count, mx):
    if isinstance(value,tuple):
        return tuple(replicate(v,count,mx) for v in value)
    check(value.shape and value.shape[0]==1,'unknown cached batch layout')
    if count==1:
        return value
    return mx.contiguous(mx.broadcast_to(value,(count,*value.shape[1:])))


def fork(model, saved, rows, mx):
    # Validate each independent boundary before assigning any cache entries.
    n=len(saved.tokens)
    check(saved.owner is model and 1<=len(rows)<=4,'owner or batch')
    check(rows and all(n<len(row)==len(rows[0])<=model.budget-6 and tuple(row[:n])==saved.tokens
                       for row in rows),'unexpected prefix, length or budget')
    state={key:replicate(v,len(rows),mx) for key,v in saved.state}
    model.history=[list(saved.tokens) for _ in rows]
    model.cache=state
    return [row[n:] for row in rows]


def run_group(net,mx,codec,rows,common,expected,width,order,scope):
    net.reset()
    mx.reset_peak_memory()
    baseline=mx.get_active_memory()
    started=now()
    saved=Prefix.capture(net,common)
    prefix_ns=now()-started
    preserved=mx.get_active_memory()-baseline
    records=[]
    offset=0
    for lanes in batches(width):
        indexes=order[offset:offset+lanes]
        offset+=lanes
        suffix=fork(net,saved,[rows[i] for i in indexes],mx)
        outputs=[[] for _ in indexes]
        for step in range(6):
            logits=net.forward(suffix)
            ids=mx.argmax(logits,axis=-1)
            ok=mx.all(mx.isfinite(logits))
            mx.eval(ids,ok)
            check(ok.item(),'non-finite output')
            values=ids.tolist()
            check(len(values)==len(indexes),'wrong lane count')
            if step==0:
                first=now()-started
            if step==5:
                check(all(i in STOP_IDS for i in values),'missing stop')
                break
            check(all(i not in STOP_IDS for i in values),'early stop')
            for lane,item in zip(outputs,values):
                lane.append(item)
            suffix=[[i] for i in values]
        for index,tokens in zip(indexes,outputs):
            check(codec.decode(tokens).strip()==expected[index],'answer mismatch')
            check(digest([tokens])==EXPECTED[index],'token drift')
        records.append(dict(indices=indexes,first_ns=first,complete_ns=now()-started))
    ended=now()
    peak=mx.get_peak_memory()
    net.reset()
    emit_json(type='batch',scope=scope,lanes=width,started_ns=started,ended_ns=ended,
              prefix_ns=prefix_ns,active_delta=preserved,peak_delta=peak-baseline,
              records=records,verified_tokens=20,verified_stops=4,output_sha256=digest(EXPECTED))


def benchmark(folder,rounds,priority=False):
    from network import Decoder,mx
    mx.set_default_device(mx.gpu)
    codec=Codec(folder)
    document,questions,answers=fixture()
    check(digest([document,questions,answers])==FIXTURE,'fixture drift')
    load=now()
    model=Decoder(folder,mode='mmap')
    try:
        rows,shared=prepare(codec,document,questions,model.budget,12)
        check(len(shared)==1050 and [len(r) for r in rows]==[1079]*4,'shape drift')
        emit_json(type='config',runtime=version('mlx-omarchy') or version('mlx'),
                  mlx_lm=version('mlx-lm'),revision=MANIFEST['revision'],
                  lexical='mmap',fixture=FIXTURE,rounds=rounds,priority=priority,load_ns=now()-load,
                  active_bytes=mx.get_active_memory(),submit_every=model.submit_every)
        # Include staging in every group. After the warm start use all four
        # question positions in every round, independently of lane count.
        time.sleep(6)
        run_group(model,mx,codec,rows,shared,answers,1,[0,1,2,3],'warm')
        for rep in range(rounds):
            order=[(i+rep)%4 for i in range(4)]
            for width in schedule(rep,priority):
                time.sleep(23 if priority else 16)
                run_group(model,mx,codec,rows,shared,answers,width,order,rep)
        groups=(4 if priority else 3)*rounds
        emit_json(type='complete',groups=groups,verified_tokens=20*groups,verified_stops=4*groups)
    finally:
        model.lex.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder',type=Path)
    p.add_argument('--rounds',type=int,choices=(1,3,6),default=3)
    p.add_argument('--priority',action='store_true',help='include 1+3 and run eight balanced blocks')
    args=p.parse_args()
    if sys.platform!='darwin' and not version('mlx-omarchy'):
        p.error('requires verified MLX runtime')
    benchmark(args.folder,8 if args.priority else args.rounds,args.priority)
