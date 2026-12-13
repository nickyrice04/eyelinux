#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from resume import PAUSES, schedule, MANIFEST, TASK, reference, validate


class Arrival(unittest.TestCase):
    def test_gaps(self):
        for block in (0,4):
            for col in zip(*(schedule(n) for n in range(block,block+4))):
                self.assertCountEqual(col,PAUSES)
        rows=[dict(type='setup',task=TASK,input_sha256=reference()['rows'][TASK]['input_sha256'],
                   revision=MANIFEST['revision'])]
        t=0
        for i in range(8):
            t+=8_000_000_000
            for ms in schedule(i):
                r=dict(type='pair',block=i,pause=ms,prior_end=t,verified=True)
                t+=ms*1_000_000
                for k in ('first','second'):
                    r[k]=dict(begin=t,end=t+100_000_000,first_ms=85,read_bytes=0)
                    t=r[k]['end']
                rows.append(r)
        rows.append(dict(type='complete',pairs=32,timed_ids=128))
        self.assertEqual(validate(rows)['pauses'][5000]['slower'],0)
        with self.assertRaises(ValueError):
            validate(rows[0:3]+rows[4:])
        for part,key,value in [('first','read_bytes',-1),('second','first_ms',101),
                               ('second','begin',rows[-2]['first']['end']+21_000_000)]:
            record=rows[-2][part]
            old=record[key]
            record[key]=value
            with self.subTest(part=part,key=key), self.assertRaises(ValueError):
                validate(rows)
            record[key]=old
        rows[-2]['prior_end']+=1
        with self.assertRaises(ValueError):
            validate(rows)


if __name__=='__main__':
    unittest.main()
