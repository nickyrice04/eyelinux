#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Warm, whole-prompt quality replay. No text leaves the scorer. Never invoke a tool."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import median
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE), str(HERE.parent/'eyelinux/quality')]
from sparse import Codec, Lexicon, MANIFEST, NATIVE, STOP_IDS, decode, digest, emit_json, inspect, version
from codec import ngrams
from windows import need, read, report, describe
import quality

BASE=HERE.parent/'results/macos-2026-12-11-eyelinux/qwen4/widequality.jsonl'
PIN='d57884db227adbf74546dd5917f45aba4d0ae44193c055c7ec19bcf7ef00a026'
METHODS=('stock','layer','reader','both')


def reference():
    need(sha256(BASE.read_bytes()).hexdigest()==PIN, 'previous control changed')
    meta,expected=read(BASE)
    need(meta['revision']==MANIFEST['revision'] and meta['pad_decode'] and meta['submit_every']==4 and
         sha256(Path(quality.__file__).read_bytes()).hexdigest()==expected['task_source'] and
         set(expected['rows'])==quality.CASES.keys() and len(quality.CASES)==20 and
         quality.totals(expected['rows'])==expected['scores'], 'changed tasks or control')
    return expected


def order(index,repeat):
    sequence=[METHODS[(index+j)%4] for j in (0,1,3,2)]
    return sequence if repeat==0 else sequence[::-1]


def run(folder):
    from network import Decoder, mx
    mx.set_default_device(mx.gpu)
    ref=reference()
    codec=Codec(folder)
    net=Decoder(folder,mode='mmap',submit_every=4,pad_decode=True)
    stock, reader=net.lex, None
    try:
        reader=Lexicon(folder,inspect(folder),'random',native=NATIVE,prefill_readers=8)
        emit_json(type='setup', revision=MANIFEST['revision'], prior=PIN,
                  runtime=version('mlx-omarchy') or version('mlx'))
        for path in (stock,reader):
            net.lex=path
            for interval in (4,1):
                net.submit_every=interval
                decode(net,[codec.chat('Reply only with the word blue.')],3)
        truth={}
        for repeat in (0,1):
            keys=list(quality.CASES)
            for index in (range(20) if not repeat else reversed(range(20))):
                key=keys[index]
                prompt=codec.chat(quality.CASES[key][0])
                old=ref['rows'][key]
                need(digest(prompt)==old['input_sha256'] and 0<old['tokens']<quality.LIMIT,
                     'different fixture or missing stop budget')
                # Establish the same hot input on both mappings before this block.
                ids=[v for positions in ngrams(prompt,net.multipliers) for v in positions]
                need(len(ids)>=256 and stock.gather(ids)==reader.gather(ids),'row mismatch')
                time.sleep(5)
                for method in order(index,repeat):
                    net.lex=reader if method in ('reader','both') else stock
                    net.submit_every=1 if method in ('layer','both') else 4
                    begin=time.perf_counter_ns()
                    # Include the actual stop ID in the equality check. Require the
                    # published answer length, full text hash and original score.
                    answers,timing=decode(net,[prompt],old['tokens']+1)
                    elapsed=(time.perf_counter_ns()-begin)/1e6
                    result=answers[0]
                    need(len(result)==old['tokens']+1 and result[-1] in STOP_IDS and
                         not any(t in STOP_IDS for t in result[:-1]),'stop changed')
                    text=codec.decode(result[:-1])
                    need(result==truth.setdefault(key,result) and digest(text)==old['output_sha256'] and
                         quality.score(key,text)==old['pass'], 'answer or score changed')
                    emit_json(type='checked',case=index,repeat=repeat,method=method,
                              tokens=len(result),agreed=True,correct=old['pass'],elapsed_ms=elapsed,
                              first_ms=timing['first_token_ms'])
        emit_json(type='complete',checks=160,cases=len(truth),scores=ref['scores'])
    finally:
        stock.close()
        if reader is not None:
            reader.close()


def summarize(rows):
    expected=reference()
    start,*trials,end=rows
    need(start['type']=='setup' and start['revision']==MANIFEST['revision'] and start['prior']==PIN
         and end==dict(type='complete',checks=160,cases=20,scores=expected['scores']),
         'changed baseline or incomplete checks')
    data={m:[] for m in METHODS}
    sequence=[(r,i,m) for r in (0,1) for i in (range(20) if r==0 else reversed(range(20)))
              for m in order(i,r)]
    need(len(trials)==len(sequence),'missing trials')
    for (r,i,m),t in zip(sequence,trials):
        old=expected['rows'][list(quality.CASES)[i]]
        need(t['type']=='checked' and (t['repeat'],t['case'],t['method'])==(r,i,m) and
             t['tokens']==old['tokens']+1 and t['agreed'] is True and t['correct']==old['pass'] and
             0<t['first_ms']<=t['elapsed_ms']<10000,'mismatched trial')
        data[m].append(t)
    report_data=dict(verified=end, selections=sum(t['tokens'] for t in trials), methods={})
    for method,items in data.items():
        stats={}
        for k in ('first_ms','elapsed_ms'):
            delta=[row[k]-control[k] for row,control in zip(items,data['stock'])]
            # Treat the two passes of a question as repeated observations.
            task_deltas=[median((delta[i],delta[-i-1])) for i in range(20)]
            stats[k]=dict(observed=describe([row[k] for row in items]),
                          paired=describe(task_deltas), faster=sum(d<0 for d in task_deltas))
        report_data['methods'][method]=stats
    return report_data


def analyze(folder):
    need(list(report(folder))==['eval','cli'], 'incomplete opt-in trial')
    meta,result=read(folder/'cli.out')
    need(meta['lexical']=='random' and meta['native_gather'] and meta['prefill_readers']==8 and
         meta['submit_every']==1 and meta['pad_decode'] and meta['revision']==MANIFEST['revision']
         and result==reference(), 'CLI quality report differs')
    return summarize(read(folder/'eval.out'))


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('path',type=Path)
    p.add_argument('--report',action='store_true')
    args=p.parse_args()
    if args.report:
        print(json.dumps(analyze(args.path),indent=2,allow_nan=False))
    elif sys.platform=='darwin':
        run(args.path)
    else:
        p.error('This control fixes Metal. Use --report on completed results.')
