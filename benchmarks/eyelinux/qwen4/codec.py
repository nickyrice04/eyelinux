# SPDX-License-Identifier: MIT
"""Data-only Qwen4-35B-A3B text encoding and layer-2 PLE row selection.

The two data files match mlx-community/Qwen4-35B-A3B-oQ8e-mtp at
a6ecad024f2202ba0f0969d5f98d2e4498494619. No tokenizer plugins, templates,
model imports or network calls. Chat is limited to a single plain-text turn.
"""
import base64
import hashlib
import heapq
import itertools
import json
from pathlib import Path
import re

TEXT_EOS = 248044
STOP_IDS = frozenset((TEXT_EOS, 248046))
VOCAB_SIZE = 248320

# First 16 primes >= 10,000,000. Qwen4-35B-A3B has exactly one PLE layer.
SIZES = (10000019, 10000079, 10000103, 10000121, 10000139, 10000141, 10000169, 10000189,
         10000223, 10000229, 10000247, 10000253, 10000261, 10000271, 10000303, 10000339)
OFFSETS = tuple(itertools.accumulate((0,) + SIZES[:-1]))


def _index(token):
    if type(token) is not int or not 0 <= token < VOCAB_SIZE:
        raise ValueError("invalid Qwen4 token ID")
    return token


def ngrams(ids, multipliers, preceding=()):
    """Return 8 bigram and 8 trigram global row numbers per new token, in head order."""
    a, b, c = multipliers
    if not all(type(m) is int and -(1 << 63) <= m < (1 << 63) for m in (a, b, c)):
        raise ValueError("expected three signed int64 layer multipliers")
    older = previous = TEXT_EOS
    # 248046 ends a chat turn but leaves the n-gram context intact.
    for past in preceding[-2:]:
        older, previous = (TEXT_EOS if past == TEXT_EOS else previous), _index(past)
    rows = []
    for token in ids:
        two = _index(token) * a ^ previous * b
        three = two ^ older * c
        row = []
        for start, value in ((0, two), (8, three)):
            # Tensor products and XOR wrap to int64 before the positive remainder.
            signed = (value + (1 << 63)) % (1 << 64) - (1 << 63)
            row.extend(OFFSETS[i] + signed % SIZES[i] for i in range(start, start + 8))
        rows.append(row)
        older, previous = (TEXT_EOS if token == TEXT_EOS else previous), token
    return rows


def _checked(path, size, digest):
    with path.open("rb") as stream:
        data = stream.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"unexpected Qwen4 data in {path.name}")
    return data


def _bpe(piece, ranks):
    """Merge a regex piece by increasing token rank, breaking ties from the left."""
    if piece in ranks:
        return [ranks[piece]]
    # Byte offsets form a linked list. A heap entry stays valid only while
    # its two spans are still adjacent and unchanged.
    n = len(piece)
    prev = list(range(-1, n - 1))
    end = list(range(1, n + 1))
    queue = []

    def offer(i):
        if i >= 0 and end[i] < n:
            j = end[i]
            k = end[j]
            rank = ranks.get(piece[i:k])
            if rank is not None:
                heapq.heappush(queue, (rank, i, j, k))

    for i in range(n - 1):
        offer(i)
    while queue:
        _, i, j, k = heapq.heappop(queue)
        if end[i] != j or end[j] != k:
            continue
        end[i], end[j] = k, -1
        if k < n:
            prev[k] = i
        offer(prev[i])
        offer(i)
    return [ranks[piece[i:j]] for i, j in enumerate(end) if j != -1]


class Codec:
    def __init__(self, folder):
        import regex
        root = Path(folder)
        meta = json.loads(_checked(root / "tokenizer_config.json", 7334,
            "905ca410d792e6ac350c8b3047f49ea51ab5e9a2e83f054226a68cf458112d15"))
        rows = _checked(root / "tiktoken.model", 4827458,
            "0962a705e31bbe4a227efd28017240ad97378a5aeb16ea0fa0b818048dda7315")
        self._pieces = regex.compile(meta["pretokenize_regex"], regex.VERSION0)
        self._ranks = {}
        self._bytes = [None] * VOCAB_SIZE
        for row in rows.splitlines():
            key, number = row.split()
            token = base64.b64decode(key, validate=True)
            index = int(number)
            self._ranks[token] = index
            self._bytes[index] = token
        self._special = {}
        for index in range(TEXT_EOS, VOCAB_SIZE):
            spec = meta["added_tokens_decoder"].get(str(index))
            marker = spec["content"] if spec else f"<|reserved_token_{index}|>"
            self._special[marker] = index
            self._bytes[index] = marker.encode()
        self._markers = re.compile("|".join(map(re.escape, self._special)))

    def _ordinary(self, text):
        for word in self._pieces.finditer(text):
            yield from _bpe(word[0].encode(), self._ranks)

    def encode(self, text):
        """Encode a raw protocol string, recognizing special tokens."""
        ids = []
        start = 0
        for match in self._markers.finditer(text):
            ids.extend(self._ordinary(text[start:match.start()]))
            ids.append(self._special[match[0]])
            start = match.end()
        ids.extend(self._ordinary(text[start:]))
        return ids

    def chat(self, text):
        """Render one user turn with reasoning off. User data never emits control IDs."""
        head = self.encode("<|im_start|>system\nReasoning effort is set to off.<|im_end|>\n"
                           "<|im_start|>user\n")
        tail = self.encode("<|im_end|>\n<|im_start|>assistant\n<think></think>")
        return [*head, *self._ordinary(text), *tail]

    def decode(self, ids):
        """Preserve control tokens and join byte fragments before decoding UTF-8."""
        return b"".join(self._bytes[_index(i)] for i in ids).decode("utf-8", "replace")
