#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Cost of local tool dispatch for synthetic, independent, stateless requests."""
import hashlib
import json
from pathlib import Path
import resource
import subprocess
import sys
import time

MODES=('request','burst','session')
ORDERS=[(a,b,c) for a in MODES for b in MODES for c in MODES if len({a,b,c})==3]
WIDTH=6
BURSTS=8
GAP=.8
timestamp=time.perf_counter_ns


def fixture(i):
    return (json.dumps({'i':i,'items':[(i*797+j*547)%65537 for j in range(512)]},
                       separators=(',',':'))+'\n').encode('ascii')


def reply(line):
    data=json.loads(line)
    # No mutable module state, file reads, model, arbitrary tool or shell access.
    values=sorted(data['items'])
    return (json.dumps([data['i'],len(values),sum(values),values[255],values[-1],
                        hashlib.sha256(line).hexdigest()])+'\n').encode('ascii')


def worker():
    for line in sys.stdin.buffer:
        sys.stdout.buffer.write(reply(line))
        sys.stdout.buffer.flush()


def cpu():
    r=resource.getrusage(resource.RUSAGE_CHILDREN)
    return r.ru_utime+r.ru_stime


def experiment(mode,bursts=BURSTS,gap=GAP):
    if mode not in MODES or not 1<=bursts<=BURSTS or not 0<=gap<=GAP:
        raise ValueError('invalid test')
    requests=[fixture(i) for i in range(bursts*WIDTH)]
    truth=[reply(x) for x in requests]
    child=None
    samples=[]
    start=timestamp()
    baseline=cpu()
    try:
        for i,line in enumerate(requests):
            if i and i%WIDTH==0:
                time.sleep(gap)
            launched=child is None
            begin=timestamp()
            if launched:
                child=subprocess.Popen([sys.executable,'-I','-B',Path(__file__).resolve(),'--worker'],
                                       stdin=subprocess.PIPE,stdout=subprocess.PIPE)
            child.stdin.write(line)
            child.stdin.flush()
            answer=child.stdout.readline(1024)
            returned=timestamp()
            if answer!=truth[i]:
                raise ValueError('response differs')
            stop=(i+1==len(requests) or mode=='request' or (mode=='burst' and (i+1)%WIDTH==0))
            if stop:
                child.stdin.close()
                if child.wait(timeout=4) or child.stdout.read(1):
                    raise ValueError('extra output or worker exit')
                child.stdout.close()
                child=None
            samples.append(dict(i=i,launch=launched,reply_ns=returned-begin,total_ns=timestamp()-begin))
    finally:
        if child is not None:
            if child.poll() is None:
                child.terminate()
            child.wait(timeout=4)
            child.stdin.close()
            child.stdout.close()
    return dict(protocol=1,mode=mode,requests=samples,elapsed_ns=timestamp()-start,
                cpu_s=cpu()-baseline,python=sys.version_info[:3],
                digest=hashlib.sha256(b''.join(truth)).hexdigest())


def validate(v,mode,bursts=BURSTS,gap=GAP):
    count=bursts*WIDTH
    digest=hashlib.sha256(b''.join(reply(fixture(i)) for i in range(count))).hexdigest()
    if (v['protocol']!=1 or v['mode']!=mode or mode not in MODES or v['digest']!=digest or
        v['cpu_s']<=0 or len(v['requests'])!=count):
        raise ValueError('shape, output or mode')
    summed=0
    for i,x in enumerate(v['requests']):
        first=(i==0 or mode=='request' or (mode=='burst' and i%WIDTH==0))
        if x['i']!=i or x['launch'] is not first or not 0<x['reply_ns']<=x['total_ns']:
            raise ValueError('dispatch accounting')
        summed+=x['total_ns']
    if not summed+gap*1e9*(bursts-1)<=v['elapsed_ns']<summed+gap*1e9*(bursts-1)+2e9:
        raise ValueError('unexpected inter-burst delay')


if __name__=='__main__':
    if sys.argv[1:]==['--worker']:
        worker()
    elif len(sys.argv)==2 and sys.argv[1] in MODES:
        result=experiment(sys.argv[1])
        validate(result,sys.argv[1])
        print(json.dumps(result,allow_nan=False))
    else:
        sys.exit('Choose request, burst or session.')
