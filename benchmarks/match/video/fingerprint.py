#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Localize FFmpeg output differences on a short synthetic clip, no personal media."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess as sp
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from video import source, SOFTWARE, ERRORS, SD, encoded_hash, probe

FRAMES=120
sha=lambda data: hashlib.sha256(data).hexdigest()


def ff(exe,args,data=None):
    return sp.run([exe,*ERRORS,'-xerror',*args],input=data,
                  stdin=sp.DEVNULL if data is None else None,
                  stdout=sp.PIPE,check=True,timeout=35).stdout


def packets(data):
    # Annex B. Hash start-code-independent NAL units, including type and length.
    units=re.split(rb'\0{2,}\x01',data)
    if units[0] or len(units)<3 or any(not x for x in units[1:]):
        raise ValueError('missing Annex B unit')
    fields={k:[] for k in ('vcl','sei','parameter','other')}
    for n in units[1:]:
        kind=n[0]&31
        group='vcl' if 1<=kind<=5 else 'sei' if kind==6 else 'parameter' if kind in (7,8) else 'other'
        fields[group].append(len(n).to_bytes(4,'big')+n)
    if not fields['vcl'] or not fields['parameter']:
        raise ValueError('no frame or parameter set')
    return {k:dict(count=len(v),digest=sha(b''.join(v))) for k,v in fields.items()}


def frames(data):
    hashes=[]
    for line in data.splitlines():
        if line.startswith(b'#'):
            continue
        items=[x.strip() for x in line.split(b',')]
        if (len(items)!=6 or items[0]!=b'0' or int(items[4])!=1920*1080*3//2
                or not re.fullmatch(rb'[a-f0-9]{64}',items[5])):
            raise ValueError('invalid raw frame')
        hashes.append(items[5])
    if len(hashes)!=FRAMES:
        raise ValueError('wrong frame count')
    return dict(count=len(hashes),digest=sha(b''.join(hashes)),
                blocks=[sha(b''.join(hashes[i:i+10])) for i in range(0,FRAMES,10)])


def fingerprint(exe):
    meta=probe(exe)
    inp=source(SD,FRAMES)
    raw=['-c:v','rawvideo','-threads','1','-pix_fmt','yuv420p','-f','framehash','-hash','sha256','-']
    before=frames(ff(exe,inp+raw))
    encode=inp+SOFTWARE+['-crf','20']
    stream=ff(exe,encode+['-f','h264','-'])
    if len(stream)>32_000_000:
        raise ValueError('unexpected bitstream size')
    parsed=packets(stream)
    after=frames(ff(exe,['-threads','1','-f','h264','-i','pipe:0','-frames:v',str(FRAMES),*raw],stream))
    hashed=encoded_hash(ff(exe,encode+['-f','hash','-hash','sha256','-']))
    return dict(protocol=1,ffmpeg=meta,source=before,decoded=after,nals=parsed,stream=sha(stream),
                hash_muxer=hashed,bytes=len(stream))


def validate(data):
    def digest(v):
        return type(v) is str and re.fullmatch('[0-9a-f]{64}',v)
    if (data['protocol']!=1 or not digest(data['stream']) or data['stream']!=data['hash_muxer']
        or not 0<data['bytes']<32_000_000):
        raise ValueError('invalid or inconsistent encoded video')
    for k in ('source','decoded'):
        v=data[k]
        if (v['count']!=FRAMES or len(v['blocks'])!=FRAMES//10 or not digest(v['digest'])
            or not all(map(digest,v['blocks']))):
            raise ValueError('invalid ten-frame group or digest')
    for k in ('vcl','sei','parameter','other'):
        v=data['nals'][k]
        if (type(v['count']) is not int or v['count']<int(k in ('vcl','parameter'))
            or not digest(v['digest'])):
            raise ValueError('invalid packet category')
    return data


def compare(a,b):
    validate(a)
    validate(b)
    if a['protocol']!=b['protocol'] or a['source']['count']!=b['source']['count']:
        raise ValueError('different fixture')
    same={k:a[k]==b[k] for k in ('stream','hash_muxer','source','decoded')}
    same.update({key:a['nals'][key]==b['nals'][key] for key in ('vcl','sei','parameter','other')})
    blocks={k:[i for i,(x,y) in enumerate(zip(a[k]['blocks'],b[k]['blocks'])) if x!=y]
            for k in ('source','decoded')}
    return dict(equal=same,different_ten_frame_groups=blocks)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    group=parser.add_mutually_exclusive_group(required=True)
    group.add_argument('--ffmpeg')
    group.add_argument('--compare',nargs=2,type=Path)
    args=parser.parse_args()
    data=(fingerprint(args.ffmpeg) if args.ffmpeg else compare(*(json.loads(p.read_bytes()) for p in args.compare)))
    print(json.dumps(data,allow_nan=False))
