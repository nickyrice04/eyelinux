#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Repeat one real, scored short answer after four pauses with a fixed loaded decoder."""
import argparse
import json
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from eval_readers import quality, reference
from sparse import (MANIFEST, MODES, Codec, decode, digest, disk_counter, emit_json, order,
                    STOP_IDS, version)
from windows import describe, read, need, report

TASK='code/slice'
PAUSES=(0,250,1000,5000)


def schedule(rep):
    # Same four-period crossover as the reader test. One unchanged mapping.
    return [PAUSES[MODES.index(k)] for k in order(rep)]


def run(folder):
    from network import Decoder, mx
    mx.set_default_device(mx.gpu)
    gold=reference()['rows'][TASK]
    codec=Codec(folder)
    prompt=codec.chat(quality.CASES[TASK][0])
    need(gold['tokens']==1 and gold['pass'] and digest(prompt)==gold['input_sha256'],'prompt drift')
    counter=disk_counter()
    net=Decoder(folder,mode='mmap',submit_every=4,pad_decode=True)
    expected=None

    def answer():
        nonlocal expected
        a=counter()
        start=time.perf_counter_ns()
        result,stats=decode(net,[prompt],2)
        end=time.perf_counter_ns()
        b=counter()
        ids,=result
        if expected is None:
            expected=ids
        need(a is not None and b is not None and b>=a>=0,'missing process I/O')
        need(ids==expected and len(ids)==2 and ids[0] not in STOP_IDS and ids[1] in STOP_IDS and
             digest(codec.decode(ids[:1]))==gold['output_sha256'],'answer or stop changed')
        return dict(begin=start,end=end,first_ms=stats['first_token_ms'],read_bytes=b-a)

    try:
        emit_json(type='setup',revision=MANIFEST['revision'],runtime=version('mlx-omarchy') or version('mlx'),
                  task=TASK,input_sha256=gold['input_sha256'],positions=len(prompt))
        answer()
        for block in range(8):
            time.sleep(8)
            previous=answer()
            for pause in schedule(block):
                if pause:
                    time.sleep(pause/1000)
                a=answer()
                b=answer()
                emit_json(type='pair',block=block,pause=pause,prior_end=previous['end'],
                          first=a,second=b,verified=True)
                previous=b
        emit_json(type='complete',pairs=32,timed_ids=128)
    finally:
        net.lex.close()


def validate(rows):
    head,*pairs,end=rows
    need(head['type']=='setup' and head['revision']==MANIFEST['revision'] and head['task']==TASK
         and head['input_sha256']==reference()['rows'][TASK]['input_sha256'] and
         len(pairs)==32 and end==dict(type='complete',pairs=32,timed_ids=128),'incomplete replay')
    expected=[(i,j,p) for i in range(8) for j,p in enumerate(schedule(i))]
    data={p:[] for p in PAUSES}
    previous=0
    for r,(i,j,p) in zip(pairs,expected):
        need((r['block'],r['pause'])==(i,p) and r['type']=='pair' and r['verified'] is True,
             'reordered pair')
        prior=r['prior_end']
        need(prior==previous if j else prior>previous+7_000_000_000,'unaccounted gap')
        a,b=r['first'],r['second']
        gap=(a['begin']-prior)/1e6
        follow=(b['begin']-a['end'])/1e6
        need(p-.5<=gap<=p+500 and 0<=follow<=20,'unexpected gap')
        for item in (a,b):
            need(0<item['first_ms']<=(item['end']-item['begin'])/1e6<5000
                 and type(item['read_bytes']) is int and item['read_bytes']>=0,'wrong timing or IO')
        data[p].append(dict(gap_ms=gap,follow_ms=follow,first_ms=a['first_ms'],
                            second_ms=b['first_ms'],delta_ms=a['first_ms']-b['first_ms'],
                            read_bytes=a['read_bytes']+b['read_bytes']))
        previous=b['end']
    return dict(header=head,verified=end,pauses={p:dict(
        slower=sum(r['delta_ms']>0 for r in items),
        **{k:describe([r[k] for r in items]) for k in items[0]}) for p,items in data.items()})


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path)
    p.add_argument('--report',action='store_true')
    args=p.parse_args()
    if args.report:
        need(list(report(args.path))==['resume'],'expected one replay')
        print(json.dumps(validate(read(args.path/'resume.out')),indent=2,allow_nan=False))
    elif sys.platform=='darwin':
        run(args.path)
    else:
        p.error('This control fixes Metal. Use --report for finished jobs.')
