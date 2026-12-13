#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""First-observed access versus a second mapping and repeated reads, same selected rows."""
import argparse
import json
from pathlib import Path
import sys
from statistics import median

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from windows import need, read, describe, report
from locality import PAGES, MANIFEST


def summarize(path):
    if path.is_dir():
        need(list(report(path))==['locality'],'wrong plan')
        path=path/'locality.out'
    head,*cases,end=read(path)
    need(head['type']=='setup' and head['revision']==MANIFEST['revision']
         and head['page'] in PAGES and head['trials']==8 and head['steady_repeats']==12,
         'unexpected layout or workload')
    need([(x['tokens'],x['rep']) for x in cases]==[(k,i) for k in (1,128,1024) for i in range(8)]
         and len({x['request_sha256'] for x in cases})==24,'missing or duplicate request')
    need(end['type']=='complete' and end['pairs']==24 and head['pages']==end['pages']
         and 0<=end['in_core']<=end['pages'] and 0<=head['in_core']<=head['pages'],'residency')
    by_size={}
    for n in (1,128,1024):
        rows=[x for x in cases if x['tokens']==n]
        for i,x in enumerate(rows):
            need(x['type']=='pair' and x['checked'] and 0<x['unique_rows']<=16*n and
                 0<x['requested_pages']<=96*n and
                 x['requested_pages']==x['projected_pages'][str(head['page'])]['current'],
                 'failed correctness or page count')
            need(all(0<=x[k]<=x['requested_pages'] for k in ('resident_before','resident_after','seen_pages')),
                 'impossible residency')
            expected=['mmap','random']
            need([t['mode'] for t in x['timings']]==(expected if i%4 in (0,3) else expected[::-1]),
                 'unbalanced mapping order')
            for t in x['timings']:
                need(t['first']['us']>0 and t['repeat_us']>0 and
                     min(t['first']['minor'],t['first']['major'],t['repeat_major'])>=0,'invalid timing')
        part={k:describe([x[k] for x in rows]) for k in
              ('unique_rows','requested_pages','resident_before','resident_after','seen_pages')}
        part['before_pct']=describe([100*x['resident_before']/x['requested_pages'] for x in rows])
        part['projections']={p:{k:median(x['projected_pages'][str(p)][k] for x in rows)
                                for k in ('current','packed','padded')} for p in PAGES}
        for index,stage in enumerate(('first_mapping','second_mapping')):
            part[stage]={}
            for mode in ('mmap','random'):
                subset=[x for x in rows if x['timings'][index]['mode']==mode]
                selected=[x['timings'][index] for x in subset]
                meta={k:describe([t['first'][k] for t in selected]) for k in ('us','minor','major')}
                meta['repeat_us']=describe([t['repeat_us'] for t in selected])
                meta['repeat_major']=sum(t['repeat_major'] for t in selected)
                meta['missing_before']=describe([x['requested_pages']-x['resident_before'] for x in subset])
                if all(t['first']['read_bytes'] is not None for t in selected):
                    meta['read_bytes']=describe([t['first']['read_bytes'] for t in selected])
                part[stage][mode]=meta
        by_size[n]=part
    return dict(page=head['page'],table_pages=head['pages'],initial_pages=head['in_core'],
                final_pages=end['in_core'],pairs=24,sizes=by_size)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('input',type=Path)
    print(json.dumps(summarize(p.parse_args().input),indent=2,allow_nan=False))
