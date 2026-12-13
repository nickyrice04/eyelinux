#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Vary only the MLX async submission interval, with the existing fixed split-last protocol."""
import argparse
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'eyelinux/qwen4'))
from run import decode, digest, emit_json, prompts, version, MANIFEST

# Prior December 11 split-last benchmark. Trained weights, generated input.
IN = '0328bdfe7f2487fd8e55a4effbf78f55fe3666be1a920288ec71d51f969698dd'
OUT = '99d554d81beb46fa51390d32bd7a8a8b58e686f278d56d60d69c29b3739a2fe7'
STEPS = (0, 1, 2, 4, 8, 20)


def order(block):
    # Six-period Williams design. Each ordered predecessor occurs once over six blocks.
    return [STEPS[(i+block) % len(STEPS)] for i in (0, 1, 5, 2, 4, 3)]


def monotonic():
    return time.clock_gettime_ns(time.CLOCK_MONOTONIC)


def run(folder, rounds):
    from network import Decoder, mx
    mx.set_default_device(mx.gpu)
    rows = prompts(128, 1, 248320)
    if digest(rows) != IN:
        raise ValueError('changed input')
    start = monotonic()
    net = Decoder(folder, mode='mmap', submit_every=4, pad_decode=True)
    try:
        emit_json(type='setup', runtime=version('mlx-omarchy') or version('mlx'),
                  mlx_lm=version('mlx-lm'), revision=MANIFEST['revision'],
                  layers=len(net.types), lexical='mmap', pad_decode=net.pad_decode,
                  rounds=rounds, load_ns=monotonic()-start)
        reference = None
        for rep in range(-1, rounds):
            for stride in ([4] if rep == -1 else order(rep)):
                # Rest between jobs. Clock markers exclude recovery and memory stats.
                time.sleep(15 if rep >= 0 else 6)
                net.reset()
                net.submit_every = stride
                mx.reset_peak_memory()
                base = mx.get_active_memory()
                begin = monotonic()
                ids, result = decode(net, rows, 64, split=True)
                end = monotonic()
                if reference is None:
                    reference = ids
                if (ids != reference or result['input_sha256'] != IN or
                        result['output_sha256'] != OUT or result['tokens_per_lane'] != 64):
                    raise ValueError('fixed split-last tokens changed')
                emit_json(type='case', rep=rep, stride=stride, begin_ns=begin, end_ns=end,
                          peak_delta=mx.get_peak_memory()-base,
                          async_calls_per_step=(len(net.types)-1)//stride if stride else 0, **result)
        emit_json(type='complete', cases=rounds*6, tokens=rounds*6*64)
    finally:
        net.lex.close()


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('folder', type=Path)
    p.add_argument('--rounds', type=int, choices=(1, 3, 6), default=6)
    args = p.parse_args()
    if sys.platform != 'darwin':
        p.error('This test fixes the padded Metal path.')
    run(args.folder, args.rounds)
