# SPDX-License-Identifier: MIT
"""Synthetic, no-display H.264 comparison. Hardware is a strict opt-in."""
import hashlib
import re
from pathlib import Path
import shutil
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE/'video'))
from video import (SD, UHD, SAMPLES, QUALITY, FPS, probe, fixture_args, decoder_args, frame_hashes,
                   verify_progress, encode_args, score_args, file_hash, ssim)
from series import OUT


def decode(s, size=SD):
    mac = sys.platform == 'darwin'
    accel = 'videotoolbox' if mac else 'vaapi'
    exe = str(OUT/'video/bin/ffmpeg') if mac else shutil.which('ffmpeg')
    if not exe or size not in (SD, UHD) or shutil.disk_usage(s.root).free < 1 << 30:
        raise RuntimeError('expected a supported synthetic fixture, FFmpeg and private scratch space')
    s.mark('versions', **probe(exe))
    tag = '1080' if size == SD else '2160'
    with tempfile.TemporaryDirectory(dir=s.root, prefix='silent-') as tmp:
        movie = Path(tmp)/'test.mp4'
        prefix = ['/usr/sbin/taskpolicy', '-c', 'background'] if mac else []
        s.cool(threshold=61, minimum=8)
        s.job('encode-'+tag, prefix+[exe]+fixture_args(movie, size), timeout=110, tail=6)
        if not 0 < movie.stat().st_size < 150_000_000:
            raise ValueError('unexpected fixture size')
        # Digest validation is a separate, untimed gate. Both decoders process the
        # same local movie. No permission to enable, load or bind a Linux driver.
        s.mark('movie', size=size, frames=SAMPLES, sha256=hashlib.sha256(movie.read_bytes()).hexdigest())
        reference = None
        for decoder in ('cpu', accel):
            name = 'validate-'+decoder
            s.cool(threshold=61, minimum=8)
            s.job(name, prefix+[exe]+decoder_args(decoder, movie, True), timeout=85, tail=6)
            hashes = frame_hashes((s.root/(name+'.out')).read_bytes(), SAMPLES)
            if reference is None:
                reference = hashes
            s.mark('checked', decoder=decoder, frames=len(hashes),
                   matched=sum(a==b for a,b in zip(hashes, reference)),
                   sha256=hashlib.sha256(b''.join(hashes)).hexdigest())
            if hashes != reference:
                raise ValueError('decoded frames or order differ')
        for i, decoder in enumerate(('cpu',accel,accel,'cpu',accel,'cpu','cpu',accel)):
            name = f'decode-{decoder}-{i+1}'
            s.cool(threshold=62, minimum=9)
            s.job(name, [exe]+decoder_args(decoder, movie, False), timeout=38, tail=3)
            s.mark('frames', name=name, **verify_progress((s.root/(name+'.out')).read_bytes()))


def uhd(s):
    decode(s, UHD)


def frame_types(log,frames=QUALITY):
    rows=re.findall(rb'Parsed_showinfo[^\n]*?\bn:\s*(\d+)[^\n]*?iskey:\s*([01])\s+type:\s*([A-Z?])',log)
    if [int(n) for n,k,t in rows]!=list(range(frames)):
        raise ValueError('missing frame types or wrong order')
    if any(t not in (b'I',b'P') for n,k,t in rows):
        raise ValueError('unexpected frame type')
    keys=[int(n) for n,k,t in rows if k==b'1']
    if not keys or keys[0]!=0 or len(keys)==frames:
        raise ValueError('missing first key or all intra')
    maximum=max(b-a for a,b in zip(keys,keys[1:]+[frames]))
    if maximum>30:
        raise ValueError('encoder exceeded GOP limit')
    return dict(max_gop=maximum,keyframes=len(keys),b_frames=0)


def aligned_score(movie):
    args=score_args(movie)
    args[args.index('error')]='info'
    idx=args.index('-filter_complex')+1
    args[idx]=args[idx].replace('format=yuv420p[a]','format=yuv420p,showinfo=checksum=0[a]')
    return args


def encoding(s,smoke=False):
    mac=sys.platform=='darwin'
    hw='videotoolbox' if mac else 'v4l2m2m'
    exe=str(OUT/'video/bin/ffmpeg') if mac else shutil.which('ffmpeg')
    if not exe or shutil.disk_usage(s.root).free < 2<<30:
        raise RuntimeError('expected FFmpeg and private scratch space')
    version=probe(exe)
    if version['ffmpeg'].lstrip('n')!='9.0.2' or version['x264_commit']!='b35605a':
        raise RuntimeError('different encoder build')
    s.mark('versions',**version)
    prefix=['/usr/sbin/taskpolicy','-c','background'] if mac else []
    with tempfile.TemporaryDirectory(dir=s.root,prefix='encode-') as temp:
        movies=[]
        frames=90 if smoke else QUALITY
        for i,api in enumerate(('cpu',hw) if smoke else ('cpu',hw,hw,'cpu',hw,'cpu','cpu',hw)):
            s.cool(threshold=61,minimum=12)
            name=f'encode-{api}-{i+1}'
            movie=Path(temp)/(name+'.h264')
            args=encode_args(api,movie)
            args[args.index('-frames:v')+1]=str(frames)
            s.job(name,[*prefix,exe,*args],tail=4,timeout=90)
            if not 0<movie.stat().st_size<120_000_000:
                raise ValueError('unexpected encoder output')
            movies.append((name,movie))
        # Score the exact timed output after all timing and tail windows.
        for name,movie in movies:
            label='score-'+name
            s.cool(threshold=62,minimum=7)
            s.job(label,[*prefix,exe,*aligned_score(movie)],timeout=120,tail=4)
            quality=ssim((s.root/(label+'.out')).read_bytes(),frames)
            gop=frame_types((s.root/(label+'.err')).read_bytes(),frames)
            s.mark('quality',name=name,sha256=file_hash(movie),mbps=movie.stat().st_size*8*FPS/frames/1e6,
                   **quality,**gop)
