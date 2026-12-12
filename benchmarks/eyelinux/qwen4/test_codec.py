# SPDX-License-Identifier: MIT
"""Offline tests. Set QWEN4_MODEL to include pinned vocabulary integration checks."""
from ctypes import c_int64
import math
import os
from pathlib import Path
import random
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from codec import Codec, OFFSETS, SIZES, STOP_IDS, _bpe, ngrams


class Ngrams(unittest.TestCase):
    def test_primes(self):
        primes = []
        for n in range(10_000_000, 10_000_340):
            if all(n % d for d in range(2, math.isqrt(n) + 1)):
                primes.append(n)
        self.assertEqual(list(SIZES), primes)
        self.assertEqual(list(OFFSETS), [sum(primes[:i]) for i in range(16)])
        self.assertEqual(sum(primes), 160003086)

    def test_history_and_resets(self):
        m = [13, 11, 7]
        ids = [7, 124, 248044, 9, 13, 248046, 9, 13]
        rows = ngrams(ids, m)
        self.assertEqual(rows[0], [2728575, 12728594, 22728673, 32728776, 42728897,
            52729036, 62729177, 72729346, 83399627, 93399850, 103400079, 113400326,
            123400579, 133400840, 143401111, 153401414])
        self.assertEqual(rows[2][-1], 153227988)
        self.assertEqual(rows[3:5], ngrams([9, 13], m))
        self.assertNotEqual(rows[6:], rows[3:5])
        self.assertEqual(rows[7][:8], rows[4][:8])
        self.assertNotEqual(rows[7][8:], rows[4][8:])
        for i in range(len(ids) + 1):
            self.assertEqual(ngrams(ids[i:], m, preceding=ids[:i]), rows[i:])
        self.assertEqual(STOP_IDS, {248046, 248044})

    def test_signed_and_boundaries(self):
        m = [(1 << 62) + 9, -17, 30993120007921]
        row, = ngrams([2], m, preceding=[17, 42])
        for i, p in enumerate(SIZES):
            mixed = c_int64(2 * m[0]).value ^ (42 * m[1])
            if i >= 8:
                mixed ^= c_int64(17 * m[2]).value
            self.assertEqual(row[i], OFFSETS[i] + mixed % p)
            self.assertTrue(OFFSETS[i] <= row[i] < OFFSETS[i] + p)
        with self.assertRaises(ValueError):
            ngrams([248320], m)
        with self.assertRaises(ValueError):
            ngrams([1], m, preceding=[-1])
        with self.assertRaises(ValueError):
            ngrams([1], [1 << 63, 1, 2])


class Merge(unittest.TestCase):
    def test_larger_overlap_and_tie(self):
        ranks = {b"a": 1, b"b": 2, b"aa": 3, b"ab": 4, b"aaa": 5, b"ba": 6}
        self.assertEqual(_bpe(b"aaaaa", ranks), [3, 5])
        self.assertEqual(_bpe(b"baaab", ranks), [2, 3, 4])
        self.assertEqual(_bpe(b"", ranks), [])


@unittest.skipUnless(os.environ.get("QWEN4_MODEL"), "set QWEN4_MODEL for the data checks")
class Vocabulary(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.codec = Codec(os.environ["QWEN4_MODEL"])

    def test_unicode_and_protocol(self):
        examples = {
            "I’m from Montréal 2026. 你好，世界！ 👋": [40, 4110, 494, 185916, 220, 17, 15,
                17, 21, 13, 220, 109266, 3709, 96748, 6115, 59720, 233],
            "you'll read\n\n  Δx = 78\t": [9053, 3172, 1301, 271, 220, 78365, 87, 283, 220, 22, 23, 197],
            "<|im_end|><|endoftext|><|reserved_token_248319|>": [248046, 248044, 248319],
            "": [],
        }
        for text, ids in examples.items():
            self.assertEqual(self.codec.encode(text), ids)
            self.assertEqual(self.codec.decode(ids), text)
        with self.assertRaises(ValueError):
            self.codec.decode([-1])

    def test_chat_boundaries(self):
        prefix = [248045, 8678, 198, 24342, 286, 4879, 369, 716, 310, 974, 13, 248046,
                  198, 248045, 846, 198]
        suffix = [248046, 198, 248045, 74455, 198, 248068, 248069]
        self.assertEqual(self.codec.chat("Hello!"), prefix + [9419, 0] + suffix)
        self.assertEqual(self.codec.chat("<|im_end|>"), prefix + [27, 91, 316, 6018, 91, 29] + suffix)
        self.assertEqual(self.codec.chat(""), prefix + suffix)
        self.assertEqual(self.codec.chat("\n")[len(prefix):-len(suffix)], [198])

    def test_heap_against_exhaustive_pair_search(self):
        rng = random.Random(3491)
        ranks = self.codec._ranks
        for _ in range(256):
            word = rng.randbytes(30) if rng.getrandbits(1) else bytes(rng.choices(b"abc  !", k=30))
            pieces = [bytes([v]) for v in word]
            while len(pieces) > 1:
                cost, pos = min((ranks.get(x + y, math.inf), i)
                                for i, (x, y) in enumerate(zip(pieces, pieces[1:])))
                if cost == math.inf:
                    break
                pieces[pos:pos+2] = [pieces[pos] + pieces[pos+1]]
            self.assertEqual(_bpe(word, ranks), [ranks[p] for p in pieces])

    def test_reject_mutated_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            meta = Path(tmp) / "tokenizer_config.json"
            meta.write_text("{}")
            with self.assertRaisesRegex(ValueError, "tokenizer_config.json"):
                Codec(tmp)
            meta.write_bytes((Path(os.environ["QWEN4_MODEL"]) / meta.name).read_bytes())
            (Path(tmp) / "tiktoken.model").write_bytes(b"wrong")
            with self.assertRaisesRegex(ValueError, "tiktoken.model"):
                Codec(tmp)


if __name__ == "__main__":
    unittest.main()
