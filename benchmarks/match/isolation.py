#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Interleave two generated documents on one decoder. Check drift after cancellation."""
import argparse
from pathlib import Path
import sys
import time

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from branches import Prefix, prepare, fixture, FIXTURE, EXPECTED, check, fork, now
from run import Codec, emit_json, digest, MANIFEST, STOP_IDS, version


def documents():
    doc,questions,answers=fixture()
    check(digest([doc,questions,answers])==FIXTURE,'changed fixture')
    moved=answers[1:]+answers[:1]
    lines=doc.splitlines()
    swap=dict(zip(answers,moved))
    for i in range(1,len(lines)):
        device,key,rack=lines[i].split(' | ')
        value='**'+key.removeprefix('code ')+'**'
        if value in swap:
            lines[i]=' | '.join([device,'code '+swap[value].strip('*'),rack])
    other='\n'.join(lines)
    check(sum(x!=y for x,y in zip(doc.splitlines(),lines))==4,'ambiguous substitution')
    return [(doc,questions,answers),(other,questions,moved)]


def context(model,codec):
    group=[]
    for doc,questions,answers in documents():
        rows,shared=prepare(codec,doc,questions,model.budget,12)
        check(len(shared)==1050 and [len(r) for r in rows]==[1079]*4,'different split')
        group.append((rows,shared,answers))
    check(group[0][1]!=group[1][1] and
          [r[1050:] for r in group[0][0]]==[r[1050:] for r in group[1][0]],'different suffixes')
    return group


def execute(model,mx,codec,group,index,saved,order,interrupt=None):
    rows,common,answers=group
    model.reset()
    start=now()
    if saved is None:
        saved=Prefix.capture(model,common)
    suffix=fork(model,saved,[rows[i] for i in order],mx)
    outputs=[[] for _ in order]
    if interrupt=='before':
        model.reset()
        return
    for step in range(6):
        logits=model.forward(suffix)
        pick=mx.argmax(logits,axis=-1)
        finite=mx.all(mx.isfinite(logits))
        if interrupt=='queued' and not step:
            # Cancel the consumer. Submitted work drains before the cache is reset.
            mx.async_eval(pick,finite)
            mx.synchronize()
            check(finite.item(),'cancelled nonfinite')
            model.reset()
            return
        mx.eval(pick,finite)
        check(finite.item(),'nonfinite')
        values=pick.tolist()
        check(len(values)==len(order),'active lanes')
        if not step:
            first=now()-start
        if step==5:
            check(all(t in STOP_IDS for t in values),'stop changed')
            break
        check(not any(t in STOP_IDS for t in values),'too short')
        for lane,token in zip(outputs,values):
            lane.append(token)
        if interrupt==step+1:
            mx.synchronize()
            model.reset()
            return
        suffix=[[t] for t in values]
    check(interrupt is None,'missed cancellation')
    for i,x in zip(order,outputs):
        check(codec.decode(x).strip()==answers[i] and digest([x])==EXPECTED[(i+index)%4],
              'unexpected document answer')
    elapsed=now()-start
    model.reset()
    return dict(order=order,ids=outputs,stop=values,first_ns=first,elapsed_ns=elapsed)


def run(model_path):
    from network import Decoder,mx
    mx.set_default_device(mx.gpu)
    codec=Codec(model_path)
    model=Decoder(model_path,mode='mmap')
    try:
        groups=context(model,codec)
        emit_json(type='setup',fixture=FIXTURE,runtime=version('mlx-omarchy') or version('mlx'),
                  revision=MANIFEST['revision'],documents=2,unique_questions=4)
        truth={}
        for i in range(4):
            for index in ((0,1) if i%2==0 else (1,0)):
                time.sleep(18)
                baseline=execute(model,mx,codec,groups[index],index,None,[i])
                truth[index,i]=(baseline['ids'][0],baseline['stop'][0])
                emit_json(type='fresh',document=index,question=i,elapsed_ns=baseline['elapsed_ns'])
        saved=[]
        for _,shared,_ in groups:
            time.sleep(12)
            saved.append(Prefix.capture(model,shared))
            model.reset()
        for i in range(2):
            for row in groups[i][0]:
                try:
                    fork(model,saved[1-i],[row],mx)
                except ValueError:
                    check(not model.cache and not model.history,'rejection mutated state')
                else:
                    raise ValueError('wrong document accepted')
        emit_json(type='rejected',wrong_document=8)
        total=0
        for trial,stage in enumerate(('before','queued',1,3,5)):
            for index in range(2):
                time.sleep(9)
                order=[(j+index+trial)%4 for j in range(4)]
                execute(model,mx,codec,groups[index],index,saved[index],order,stage)
                check(not model.history and not model.cache,'state after cancellation')
                for resume in (1-index,index):
                    result=execute(model,mx,codec,groups[resume],resume,saved[resume],order)
                    for i,ids,stop in zip(order,result['ids'],result['stop']):
                        check((ids,stop)==truth[resume,i],'token or stop changed after cancellation')
                        total+=1
                    emit_json(type='recovered',cancel=stage,previous=index,current=resume,
                              lanes=len(order),first_ns=result['first_ns'],elapsed_ns=result['elapsed_ns'])
        check(total==80,'incomplete recovered set')
        emit_json(type='complete',cancelled=10,verified_answers=total,verified_ids=5*total,verified_stops=total)
    finally:
        model.lex.close()


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('model',type=Path)
    run(p.parse_args().model)
