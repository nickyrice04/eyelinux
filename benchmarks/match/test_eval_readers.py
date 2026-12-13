#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Check scoring and crossover without loading any model."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parent))
from eval_readers import METHODS, order, reference, quality, MANIFEST, PIN, summarize


class Replay(unittest.TestCase):
    def test_balance(self):
        for i in range(20):
            self.assertEqual(order(i,0),order(i,1)[::-1])
        for col in zip(*(order(i,0) for i in range(4))):
            self.assertCountEqual(col,METHODS)

    def test_drift(self):
        ref=reference()
        rows=[dict(type='setup',prior=PIN,revision=MANIFEST['revision'])]
        for repeat in (0,1):
            for i in (range(20) if not repeat else reversed(range(20))):
                gold=ref['rows'][list(quality.CASES)[i]]
                for m in order(i,repeat):
                    rows.append(dict(type='checked',case=i,method=m,repeat=repeat,
                                     tokens=1+gold['tokens'],agreed=True,correct=gold['pass'],
                                     elapsed_ms=90 if m=='both' else 95,first_ms=50))
        rows.append(dict(type='complete',cases=20,checks=160,scores=ref['scores']))
        result=summarize(rows)
        self.assertEqual(result['selections'],784)
        self.assertEqual(result['methods']['both']['elapsed_ms']['faster'],20)
        for changed in (rows[:42]+rows[43:],rows[:1]+rows[2:3]+rows[1:2]+rows[3:]):
            with self.assertRaises(ValueError):
                summarize(changed)
        rows[4]['agreed']=False
        with self.assertRaises(ValueError):
            summarize(rows)


if __name__=='__main__':
    unittest.main()
