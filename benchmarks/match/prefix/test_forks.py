#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Test schedule, identities, preflight and relative arrival semantics without a model."""
from collections import Counter
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from prefix import fork_report as f


def head(mode):
    return dict(event='checked' if mode=='check' else 'ready',protocol=1,mode=mode,backend='Vulkan',
                ctx=2048,build=10280,commit='61881b1f7',offloaded=17,unified=True,sequences=4,
                cancel_cases=16 if mode=='check' else 0,
                **{k:f.EXPECTED[k] for k in ('fixture_sha256','input_sha256','output_sha256')})


def job(mode):
    a,b=[],[]
    for index,n in enumerate(f.WIDTHS[mode]):
        a.extend([100+10*index]*n)
        b.extend([105+10*index]*n)
    return [head(mode),dict(event='start'),dict(event='end'),
            *[dict(event='group',index=i,rotation=i%4,first_ns=a.copy(),total_ns=b.copy(),
                   duration_ns=140,output_sha256=f.EXPECTED['output_sha256']) for i in range(8)],
            dict(event='complete',checked_ids=160)]


class Checks(unittest.TestCase):
    def test_order(self):
        pairs=Counter()
        for i in range(4):
            modes=[m for m,n in f.order() if n==i+1]
            self.assertEqual(set(modes),set(f.MODES))
            pairs.update(zip(modes,modes[1:]))
        self.assertEqual(pairs,Counter((x,y) for x in f.MODES for y in f.MODES if x!=y))

    def test_preflight(self):
        h=head('check')
        f.header(h,'check','Vulkan')
        for change in (dict(unified=False),dict(sequences=3),dict(cancel_cases=15),
                       dict(output_sha256='0'*64),dict(backend='Metal')):
            with self.assertRaises(ValueError):
                f.header(dict(h,**change),'check','Vulkan')

    def test_completion(self):
        for mode in f.MODES:
            r=job(mode)
            self.assertEqual(len(f.validate(r,mode,'Vulkan')),8)
            for change in (dict(index=1),dict(rotation=1),dict(duration_ns=1),dict(output_sha256=''),
                           dict(first_ns=[100,109,110,110]),dict(total_ns=[101])):
                with self.assertRaises(ValueError):
                    f.validate([*r[:3],dict(r[3],**change),*r[4:]],mode,'Vulkan')
            with self.assertRaises(ValueError):
                f.validate([*r[:4],*r[5:]],mode,'Vulkan')


if __name__=='__main__':
    unittest.main()
