#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Recreate the exact 12-second silent clip with already approved binaries, on AC."""
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from journey import HERE, STAGE, CLIP
from codecs_test import OUT, UHD, fixture_args, file_hash, probe
from desktop import metadata
from linux import exclusive
from measure import interrupted, Session
from windows import need


def ready():
    for path in (STAGE, STAGE/'web'):
        need(not path.is_symlink(), 'unexpected link')
        path.mkdir(mode=0o700, exist_ok=True)
        need(path.stat().st_uid == os.getuid(), 'staging owner mismatch')
    page = STAGE/'web/work.html'
    if not page.exists():
        with page.open('xb') as f:
            f.write((HERE/'work.html').read_bytes())
    need(not page.is_symlink() and page.read_bytes() == (HERE/'work.html').read_bytes(), 'wrong page')


def prepare():
    need(os.geteuid() != 0 and sys.platform in ('darwin','linux'), 'ordinary account required')
    mac = sys.platform == 'darwin'
    meter = ([STAGE/'meter', '500', '0'] if mac else
             [sys.executable, '-I', '-B', HERE.parent/'linux_meter.py', '--interval-ms', '500', '--count', '0'])
    exe = str(OUT/'video/bin/ffmpeg') if mac else shutil.which('ffmpeg')
    with exclusive(), interrupted():
        metadata(1)
        ready()
        target = STAGE/'web/sample.mp4'
        need(not target.is_symlink(), 'unexpected clip link')
        if target.exists():
            need(target.is_file() and file_hash(target) == CLIP, 'different clip, leave intact')
            print('Verified existing silent clip')
            return
        need(exe and shutil.disk_usage(STAGE).free >= 1 << 30, 'need FFmpeg and scratch space')
        version = probe(exe)
        need(version['ffmpeg'].lstrip('n') == '9.0.2' and version['x264_commit'] == 'b35605a',
             'different build, omit video')
        prefix = ['/usr/sbin/taskpolicy', '-c', 'background'] if mac else ['nice', '-n', '15']
        with tempfile.TemporaryDirectory(dir=STAGE) as tmp:
            movie = Path(tmp)/'sample.mp4'
            with Session(Path(tmp)/'encode', meter, ceiling=75, deadline=time.time()+200) as s:
                s.cool(threshold=61, minimum=8, timeout=45)
                s.job('clip', prefix+[exe]+fixture_args(movie, UHD), timeout=110, tail=6)
            need(file_hash(movie) == CLIP, 'digest differs, omit video')
            os.link(movie, target)
        print('Verified generated clip')


if __name__ == '__main__':
    os.umask(0o077)
    prepare()
