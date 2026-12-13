#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline schedule, routing and validation checks. No MLX import needed."""
from collections import Counter
import itertools
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sparse import STAGES, MODES, MANIFEST, INVENTORY_SHA, Measured, digest, inventory, order, request
from sparse_report import validate


class Sparse(unittest.TestCase):
    def test_balance(self):
        for j in (0,4):
            cycles = [order(i+j) for i in range(4)]
            for col in zip(*cycles):
                self.assertCountEqual(col, MODES)
            self.assertEqual(Counter(x for row in cycles for x in zip(row, row[1:])),
                             Counter(itertools.permutations(MODES, 2)))
        self.assertEqual(len({digest([request(i)]) for i in range(33)}), 33)

    def test_bulk_only(self):
        lex = Mock()
        for width in (1,4,8):
            w = Measured(lex, width)
            w.gather([1]*16)
            w.gather([1]*256)
        self.assertEqual(lex.gather.call_count, 4)
        self.assertEqual([c.args[-1] for c in lex.fast.parallel.call_args_list], [4,8])

    def test_questions(self):
        self.assertEqual(len({inventory(i)[0] for i in range(33)}), 33)
        for index in range(1,33):
            text, expected = inventory(index)
            rows = text.splitlines()[1:17]
            name = text.split('device ')[-1].split('?')[0]
            match, = [r for r in rows if r.startswith('Device '+name+' |')]
            self.assertEqual('**'+match.split()[4]+'**', expected)
            self.assertEqual(rows.index(match), 1+2*((index-1)//4))

    def test_validate(self):
        head = dict(type='setup', revision=MANIFEST['revision'], padded=True, page_bytes=16384)
        done = dict(type='complete', prompts=32, passes=96, verified_tokens=480)
        cases = []
        start = 1
        for i, m in enumerate(['ordinary']+[m for r in range(8) for m in order(r)]):
            phases = {}
            start += 10**10
            for k in STAGES:
                phases[k] = dict(begin_ns=start, end_ns=start+10**9, major=1, read_bytes=1,
                                 first_ms=2, bulk_us=50, other_us=1)
                start += 10**9
            cases.append(dict(type='case', index=i, mode=m, resident=i, bulk_pages=200,
                              tokens=5, verified=True, stages=phases, request_sha256=digest([request(i)])))
        rows = [head, *cases, done]
        self.assertEqual(validate(rows)['modes']['eight']['first_ms']['n'],8)
        for bad in (rows[:-2]+[done], rows[:2]+rows[3:4]+rows[2:3]+rows[4:]):
            with self.assertRaises(ValueError):
                validate(bad)
        cases[2]['verified'] = False
        with self.assertRaises(ValueError):
            validate(rows)
        cases[2]['verified'] = True
        head['documents'] = True
        head['inventory_sha256'] = INVENTORY_SHA
        done['verified_tokens'] = 576
        for i,c in enumerate(cases):
            c.update(tokens=6, prompt_tokens=311, stopped=True, exact=(i!=3),
                     source_sha256=digest(inventory(i)))
        self.assertEqual(validate(rows,True)['answers'], {'exact':31, 'stopped':32})
        cases[2]['source_sha256']='changed'
        with self.assertRaises(ValueError):
            validate(rows, True)


if __name__=='__main__':
    unittest.main()
