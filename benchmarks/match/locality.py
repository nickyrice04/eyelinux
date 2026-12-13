#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Read-only Qwen4 n-gram demand, including cache state and a layout simulation.

Use only a previously verified, pinned, local oQ8e checkpoint. No eviction, no advice
on anyone else's maps, no model imports, no inference and no copied table. The
hypothetical layout is a page-count model, never an SSD measurement.
"""
import argparse
import ctypes
import hashlib
import json
import mmap
import os
from pathlib import Path
import resource
import statistics
import struct
import sys
import time

HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1]/'build/match'
sys.path.insert(0, str(HERE.parent/'eyelinux/qwen4'))
from checkpoint import Lexicon, MANIFEST, PREFIX, SHARDS, inspect
from codec import TEXT_EOS, ngrams
from lexbench import read_bytes
from residency import ranges

PAGE = mmap.PAGESIZE
PAGES = (4096, 16384, 65536)
WIDTHS = (128, 8, 8)
FIELDS = ('weight', 'scales', 'biases')


def must(ok, why):
    if not ok:
        raise ValueError(why)


def disk_counter():
    if sys.platform != 'darwin':
        return read_bytes
    path = OUT/'bin/io-counter.dylib'
    if not path.exists():
        return lambda: None
    f = ctypes.CDLL(str(path)).match_disk_read_bytes
    f.argtypes, f.restype = [], ctypes.c_int64

    def counter():
        v = f()
        return v if v >= 0 else None
    return counter


def snapshot(folder, table):
    # A private, untouched mapping is required by ctypes to get an address.
    # mincore is a point-in-time observation. Filesystems may mask some data.
    fn = ctypes.CDLL(None, use_errno=True).mincore
    fn.argtypes = [ctypes.c_void_p, ctypes.c_size_t, ctypes.POINTER(ctypes.c_ubyte)]
    fn.restype = ctypes.c_int
    result = {}
    for name, first, last in ranges(table, PAGE):
        with (folder/name).open('rb') as source, mmap.mmap(
                source.fileno(), 0, access=mmap.ACCESS_COPY) as buf:
            off = PAGE*first
            length = min(PAGE*last, len(buf))-off
            must((length+PAGE-1)//PAGE == last-first > 0, 'invalid mapped extent')
            values = (ctypes.c_ubyte*(last-first))()
            addr = ctypes.addressof(ctypes.c_ubyte.from_buffer(buf, off))
            if fn(addr, length, values):
                raise OSError(ctypes.get_errno(), 'mincore')
            result.setdefault(name, []).append((first, bytes(values)))
    return result


def hit(state, page):
    name, index = page
    for first, values in state[name]:
        if first <= index < first + len(values):
            return values[index-first] & 1
    raise ValueError('requested page outside table')


def counts(state):
    rows = [v for items in state.values() for _, v in items]
    return dict(pages=sum(map(len, rows)), in_core=sum(sum(b & 1 for b in v) for v in rows))


def spans(table, ids):
    for index in ids:
        must(0 <= index < Lexicon.shards*Lexicon.rows_per_shard, 'out of range')
        section, row = divmod(index, Lexicon.rows_per_shard)
        for key, width in zip(FIELDS, WIDTHS):
            field = table[SHARDS+str(section)+'.'+key]
            yield field['file'], field['start']+row*width, width


def page_set(records, size):
    pages = set()
    for name, position, length in records:
        pages.add((name, position//size))
        pages.add((name, (position+length-1)//size))
    return pages


def projection(table, ids):
    actual = list(spans(table, ids))
    packed = [('', row*144, 144) for row in ids]
    # One simulated file, page-aligned start. Padded option uses whole rows per page.
    target = page_set(actual, PAGE)
    result = {}
    for s in PAGES:
        result[s] = dict(current=len(page_set(actual, s)),
                         packed=len(page_set(packed, s)),
                         padded=len({i//(s//144) for i in ids}))
    return result, target


def route(mul, tokens, rep):
    # All methods within a pair see the same request. Other pairs have fresh seeds.
    seed = b'eyelinux-lexical-demand-v1'+struct.pack('<2I', tokens, rep)
    ids = [x % TEXT_EOS for x, in struct.iter_unpack('<I', hashlib.shake_256(seed).digest(4*tokens))]
    return [i for row in ngrams(ids, mul) for i in row]


def timed(lex, ids, io):
    b = io()
    usage = resource.getrusage(resource.RUSAGE_SELF)
    start = time.perf_counter_ns()
    buffers = lex.gather(ids)
    elapsed = time.perf_counter_ns()-start
    end = resource.getrusage(resource.RUSAGE_SELF)
    e = io()
    must([len(x) for x in buffers] == [len(ids)*n for n in WIDTHS], 'truncated gather')
    h = hashlib.sha256()
    for buf in buffers:
        h.update(buf)
    return h.digest(), dict(us=elapsed/1e3, minor=end.ru_minflt-usage.ru_minflt,
                            major=end.ru_majflt-usage.ru_majflt,
                            read_bytes=e-b if b is not None and e is not None and e >= b else None)


def emit(**kw):
    print(json.dumps(kw, allow_nan=False), flush=True)


def run(folder, native, sizes, rounds, repeats):
    table = inspect(folder)
    m = table[PREFIX+'layer_multipliers']
    must(m['dtype'] == 'I64' and m['shape'] == [3], 'bad multipliers')
    with (folder/m['file']).open('rb') as f:
        f.seek(m['start'])
        mul = struct.unpack('<3q', f.read(24))
    io = disk_counter()
    state = snapshot(folder, table)
    emit(type='setup', page=PAGE, steady_repeats=repeats, trials=rounds,
         revision=MANIFEST['revision'], python=sys.version.split()[0], os=sys.platform,
         disk_counter=io() is not None, **counts(state))
    previous = set()
    # A balanced crossover controls which mapping gets the first access. Its
    # paired measurement can benefit from the first, so keep the two apart.
    for tokens in sizes:
        for rep in range(rounds):
            ids = route(mul, tokens, rep)
            must(len(ids) == tokens*16, 'wrong row count')
            plan, target = projection(table, ids)
            seen = sum(hit(state, key) for key in target)
            modes = ('mmap', 'random') if rep % 4 in (0, 3) else ('random', 'mmap')
            expected = None
            trials = []
            for mode in modes:
                lex = Lexicon(folder, table, mode, native=native)
                try:
                    digest, first = timed(lex, ids, io)
                    if expected is None:
                        expected = digest
                    must(digest == expected, 'changed gathered bytes')
                    hot = []
                    for _ in range(repeats):
                        actual, stats = timed(lex, ids, io)
                        must(actual == expected, 'repeated gather mismatch')
                        hot.append(stats)
                    trials.append(dict(mode=mode, first=first,
                                      repeat_us=statistics.median(x['us'] for x in hot),
                                      repeat_major=sum(x['major'] for x in hot)))
                finally:
                    lex.close()
            # Independent, ordinary Python scatter checks after all timed samples.
            oracle = Lexicon(folder, table, 'pread')
            try:
                must(timed(oracle, ids, io)[0] == expected, 'mmap and pread disagree')
            finally:
                oracle.close()
            state = snapshot(folder, table)
            emit(type='pair', tokens=tokens, rep=rep, unique_rows=len(set(ids)),
                 request_sha256=hashlib.sha256(struct.pack(f'<{len(ids)}I', *ids)).hexdigest(),
                 seen_pages=len(target & previous), requested_pages=len(target),
                 resident_before=seen, resident_after=sum(hit(state, key) for key in target),
                 projected_pages=plan, timings=trials, checked=True)
            previous.update(target)
            time.sleep(0.3)
    emit(type='complete', pairs=len(sizes)*rounds, **counts(state))


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--smoke', action='store_true')
    a = p.parse_args()
    run(a.folder, OUT/'gather', (1, 128) if a.smoke else (1, 128, 1024),
        2 if a.smoke else 8, 3 if a.smoke else 12)
