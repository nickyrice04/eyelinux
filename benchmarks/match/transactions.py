#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test grouped durable app writes with synthetic rows. Acknowledge only after commit."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import statistics
import sys
import tempfile
import time

COUNT=768
SIZE=2048
PLANS=((1,8,32),(32,8,1),(8,1,32),(32,1,8),(1,32,8),(8,32,1))


def ensure(test,message):
    if not test:
        raise ValueError(message)


def percentile(data,p):
    return sorted(data)[(len(data)*p+99)//100-1]


def fixture(count=COUNT):
    for i in range(count):
        yield (i,hashlib.shake_256(f'eyelinux-messages-v1/{i}'.encode()).digest(SIZE))


def fingerprint(rows):
    h=hashlib.sha256()
    for k,v in rows:
        h.update(k.to_bytes(8,'little'))
        h.update(v)
    return h.hexdigest()


def run(parent, data, wanted, width):
    ensure(len(data) and width in (1,8,32) and len(data)%width==0,'invalid grouping')
    with tempfile.TemporaryDirectory(dir=parent,prefix='tx-') as tmp:
        db=Path(tmp)/'work.db'
        c=sqlite3.connect(db,isolation_level=None)
        try:
            def pragma(s):
                return c.execute('PRAGMA '+s).fetchone()[0]
            c.execute('PRAGMA page_size=4096')
            ensure(pragma('journal_mode=WAL')=='wal','WAL unavailable')
            c.execute('PRAGMA synchronous=FULL')
            if sys.platform=='darwin':
                c.execute('PRAGMA fullfsync=ON')
                c.execute('PRAGMA checkpoint_fullfsync=ON')
                ensure(pragma('fullfsync')==1 and pragma('checkpoint_fullfsync')==1,'full sync')
            c.execute('PRAGMA wal_autocheckpoint=0')
            ensure(pragma('synchronous')==2 and pragma('wal_autocheckpoint')==0
                   and pragma('page_size')==4096,'different SQLite options')
            c.execute('CREATE TABLE messages(k INTEGER PRIMARY KEY, data BLOB NOT NULL)')
            ensure(c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]==0,'initial checkpoint')
            durations=[]
            t0=time.perf_counter_ns()
            for i in range(0,len(data),width):
                start=time.perf_counter_ns()
                c.execute('BEGIN IMMEDIATE')
                c.executemany('INSERT INTO messages VALUES(?,?)',data[i:i+width])
                c.execute('COMMIT')
                durations.append(time.perf_counter_ns()-start)
            end=time.perf_counter_ns()
            wal=Path(str(db)+'-wal').stat().st_size
            before=time.perf_counter_ns()
            ensure(c.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]==0,'final checkpoint')
            done=time.perf_counter_ns()
        finally:
            c.close()
        verify=sqlite3.connect(db.as_uri()+'?mode=ro',uri=True)
        try:
            ensure(verify.execute('PRAGMA quick_check').fetchone()==('ok',),'integrity check')
            check=fingerprint(verify.execute('SELECT k,data FROM messages ORDER BY k'))
            ensure(check==wanted,'reopened data differed')
        finally:
            verify.close()
    return dict(width=width,commits=len(durations),records=len(data),bytes_each=SIZE,
                wal_bytes=wal,total_ms=(done-t0)/1e6,commit_loop_ms=(end-t0)/1e6,
                checkpoint_ms=(done-before)/1e6,commit_us_p50=statistics.median(durations)/1000,
                commit_us_p95=percentile(durations,95)/1000,commit_us_p99=percentile(durations,99)/1000,
                records_s=len(data)*1e9/(done-t0),digest=check)


def experiment(parent,smoke):
    os.umask(0o077)
    data=list(fixture(32 if smoke else COUNT))
    wanted=fingerprint(data)
    print(json.dumps(dict(type='setup',sqlite=sqlite3.sqlite_version,platform=sys.platform,
                          fullfsync=sys.platform=='darwin',page_bytes=4096,wal=True,
                          synchronous='FULL',digest=wanted,smoke=smoke)),flush=True)
    for rep,order in enumerate(PLANS[:1] if smoke else PLANS):
        for width in order:
            print(json.dumps(dict(type='run',rep=rep,**run(parent,data,wanted,width))),flush=True)
            if not smoke:
                time.sleep(.35)
    print(json.dumps(dict(type='complete',verified=len(data)*(3 if smoke else 18))),flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('scratch',type=Path,help='existing private output directory')
    p.add_argument('--smoke',action='store_true')
    args=p.parse_args()
    experiment(args.scratch.resolve(strict=True),args.smoke)
