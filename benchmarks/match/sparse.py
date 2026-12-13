#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bounded, read-only lexical page faults in a full 35B prefill. No cache purge."""
import argparse
import hashlib
from pathlib import Path
import resource
import struct
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from locality import (OUT, PAGE, Lexicon, inspect, projection, hit, snapshot, disk_counter,
                      must, ngrams, TEXT_EOS, MANIFEST)
from run import Codec, STOP_IDS, decode, digest, version, emit_json

MODES = ('ordinary', 'random', 'four', 'eight')
WIDTH = dict(zip(MODES, (1, 1, 4, 8)))
STAGES = ('first', 'repeat', 'control')
NATIVE = OUT/'gather-mlx'
INVENTORY_SHA = '76282a21cce8d91068b3a53b507383a2d8b3328589c5d09405e58a4b29f4b104'


def order(rep):
    # Every ordered predecessor once per cycle, repeat with time reversed.
    k = rep if rep < 4 else 7-rep
    row = [MODES[(i+k) % 4] for i in (0, 1, 3, 2)]
    return row if rep < 4 else row[::-1]


def request(index):
    seed = b'eyelinux-sparse-prefill-v1' + struct.pack('<I', index)
    raw = hashlib.shake_256(seed).digest(128*4)
    return [x % TEXT_EOS for x, in struct.iter_unpack('<I', raw)]


def inventory(index):
    # A different generated inventory on every pass. Each four-prompt block
    # uses the same target position across all four first-reader choices.
    def device(i):
        return 100+(97+137*index+37*i) % 900

    def code(i):
        return 100+(43+279*index+397*i) % 900

    pos = 1+2*((index-1)//4) if index else 0
    rows = ['Lab inventory. Each device has one access code.']
    rows += [f'Device {device(i):03d} | code {code(i)} | rack {(index+i)%7}' for i in range(16)]
    question = f'What is the code for device {device(pos):03d}? Reply with just the three digits in Markdown bold.'
    return '\n'.join(rows)+'\n\n'+question, f'**{code(pos)}**'


def now():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


class Measured:
    def __init__(self, lex, width):
        self.lex, self.width = lex, width
        self.calls = []

    def gather(self, ids):
        start = time.perf_counter_ns()
        if len(ids) >= 256 and self.width > 1:
            data = self.lex.fast.parallel(self.lex.handle, ids, self.width)
        else:
            data = self.lex.gather(ids)
        self.calls.append((time.perf_counter_ns()-start, ids, data))
        return data


def case(net, table, folder, random_map, ordinary, oracle, counter, index, mode, codec=None):
    if codec is None:
        prompt, count = request(index), 5
    else:
        source, target_text = inventory(index)
        prompt, count = codec.chat(source), 6
        must(len(prompt)==311, 'changed inventory tokenization')
    bulk = [i for row in ngrams(prompt[:-1], net.multipliers) for i in row]
    _, target = projection(table, bulk)
    resident = snapshot(folder, table)
    ready = sum(hit(resident, page) for page in target)
    del resident
    outputs, record, baseline = [], {}, None
    for stage in STAGES:
        serial = stage == 'control'
        mapped = ordinary if serial or mode == 'ordinary' else random_map
        wrapped = Measured(mapped, 1 if serial else WIDTH[mode])
        net.lex = wrapped
        b = counter()
        before = resource.getrusage(resource.RUSAGE_SELF)
        start = now()
        result, timing = decode(net, [prompt], count, split=True)
        end = now()
        after = resource.getrusage(resource.RUSAGE_SELF)
        e = counter()
        must(b is not None and e is not None and e >= b >= 0, 'no disk read accounting')
        calls = wrapped.calls
        must([len(ids) for _, ids, _ in calls] == [(len(prompt)-1)*16]+[16]*count and
             calls[0][1] == bulk and len(result)==1 and len(result[0])==count,
             'unexpected split or row order')
        packed = [(ids, data) for _, ids, data in calls]
        if baseline is None:
            baseline = packed
        must(packed == baseline, 'row bytes changed')
        outputs.append(result)
        record[stage] = dict(first_ms=timing['first_token_ms'], begin_ns=start, end_ns=end,
                             major=after.ru_majflt-before.ru_majflt, read_bytes=e-b,
                             bulk_us=calls[0][0]/1e3, other_us=sum(r[0] for r in calls[1:])/1e3)
    must(outputs[0] == outputs[1] == outputs[2], 'first, repeat and serial diverged')
    # After timing all three, use the independent Python pread path on every row.
    for ids, data in baseline:
        must(oracle.gather(ids) == data, 'mismatch with independent positional reads')
    score = {}
    if codec is not None:
        ids = outputs[0][0]
        stopped = ids[-1] in STOP_IDS and not any(i in STOP_IDS for i in ids[:-1])
        score = dict(stopped=stopped, exact=stopped and codec.decode(ids[:-1]).strip()==target_text,
                     source_sha256=digest([source,target_text]), prompt_tokens=len(prompt))
    emit_json(type='case', index=index, mode=mode, request_sha256=digest([prompt]),
              bulk_pages=len(target), resident=ready, tokens=count, verified=True, stages=record, **score)


def run(folder, documents=False):
    from network import Decoder, mx
    mx.set_default_device(mx.gpu)
    counter = disk_counter()
    table = inspect(folder)
    codec = Codec(folder) if documents else None
    if documents:
        must(digest([codec.chat(inventory(i)[0]) for i in range(33)])==INVENTORY_SHA,
             'changed inventory or tokenizer')
    net = Decoder(folder, mode='mmap', native=NATIVE, pad_decode=True, submit_every=4)
    ordinary, random_map, oracle = net.lex, None, None
    try:
        random_map = Lexicon(folder, table, 'random', native=NATIVE)
        oracle = Lexicon(folder, table, 'pread')
        emit_json(type='setup', page_bytes=PAGE, revision=MANIFEST['revision'], documents=documents,
                  inventory_sha256=INVENTORY_SHA if documents else None,
                  runtime=version('mlx-omarchy') or version('mlx'), padded=net.pad_decode)
        for index, mode in enumerate(['ordinary']+[m for r in range(8) for m in order(r)]):
            # Three 311-position passes in one trial need longer cooling.
            time.sleep(20 if documents else 10)
            case(net, table, folder, random_map, ordinary, oracle, counter, index, mode, codec)
        emit_json(type='complete', prompts=32, passes=96, verified_tokens=576 if documents else 480)
    finally:
        net.lex = None
        for item in (ordinary, random_map, oracle):
            if item is not None:
                item.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--documents',action='store_true')
    args = p.parse_args()
    if sys.platform != 'darwin':
        p.error('This test fixes the MLX Metal path.')
    run(args.folder, args.documents)
