# SPDX-License-Identifier: MIT
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare
from checkpoint import SHARDS
from residency import ranges


class Metrics(unittest.TestCase):
    def test_prefill_readers(self):
        base = dict(lexical="random", native_gather=True)
        self.assertEqual(compare.switches(base), compare.switches(dict(base, prefill_readers=1)))
        self.assertNotEqual(compare.switches(base), compare.switches(dict(base, prefill_readers=8)))
        for bad in (0, 9, "4", True):
            with self.assertRaises(ValueError):
                compare.switches(dict(base, prefill_readers=bad))
        with self.assertRaises(ValueError):
            compare.switches(dict(base, native_gather=False, prefill_readers=4))
        with self.assertRaises(ValueError):
            compare.switches(dict(base, lexical="ram", prefill_readers=4))

    def test_exclude_gaps(self):
        table = {SHARDS+str(i): {"file": f, "data_offsets": [75, 75+size], "start": start}
                 for i, (f, start, size) in enumerate([("a", 3, 8), ("a", 11, 5),
                                                        ("a", 25, 12), ("b", 1, 7)])}
        self.assertEqual(ranges(table, 8), [["a", 0, 2], ["a", 3, 5], ["b", 0, 1]])

    def test_reject_changes(self):
        header = dict.fromkeys(compare.FIXED, "fixture")
        header["lexical"] = "mmap"
        item = dict(header, protocol="split-last", batch=1, prompt_tokens=128,
                    tokens_per_lane=32, input_sha256="a", output_sha256="b",
                    rep=0, cached_tokens=0, matches_first=True,
                    first_token_ms=34, prefill_incl_first_tps=2, decode_aggregate_tps=1)
        cached = dict(item, cached_tokens=127)
        with TemporaryDirectory() as tmp:
            def summarize(*records):
                path = Path(tmp)/"trial.jsonl"
                path.write_text("".join(json.dumps(x)+"\n" for x in (header, *records)))
                return compare.read(path)
            baseline = summarize(item, cached)
            self.assertEqual(len(baseline[1]), 2)
            for other in [[], [item], [cached, cached], [dict(cached, output_sha256="e")],
                          [dict(cached, input_sha256="c")], [dict(cached, matches_first=False)],
                          [dict(cached, decode_aggregate_tps=float("nan"))], [dict(cached, rep=2)]]:
                with self.assertRaises(ValueError):
                    summarize(item, *other)
            for key in ("pad_decode", "native_gather"):
                with self.subTest(key=key):
                    self.assertEqual(summarize(item, dict(cached, **{key: False})), baseline)
                    enabled = [dict(r, **{key: True}) for r in (item, cached)]
                    with self.assertRaises(ValueError):
                        summarize(item, enabled[1])
                    header[key] = True
                    with self.assertRaises(ValueError):
                        summarize(enabled[0], cached)
                    self.assertEqual(summarize(*enabled), baseline)
                    with self.assertRaises(ValueError):
                        summarize(enabled[0], dict(cached, **{key: 1}))
                    del header[key]


if __name__ == "__main__":
    unittest.main()
