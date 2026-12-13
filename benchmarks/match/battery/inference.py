#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""One local MLX decoder. Alternate the async submission interval on fixed inputs."""
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from measure import clock

# One warm-up plus 28 adjacent pairs. Balance position within each group of eight.
ORDER = (4, 1, 1, 4, 1, 4, 4, 1)*7
WARM = 20
PERIOD = 15


def run(folder, start):
    import stride
    from network import Decoder, mx
    if sys.platform != 'darwin' or not 0 <= clock()-start < WARM:
        raise ValueError('requires the timed macOS session')
    mx.set_default_device(mx.gpu)
    rows = stride.prompts(128, 1, 248320)
    if stride.digest(rows) != stride.IN:
        raise ValueError('changed synthetic input')
    before = stride.monotonic()
    net = Decoder(folder, mode='mmap', submit_every=4, pad_decode=True)
    try:
        stride.emit_json(type='setup', runtime=stride.version('mlx-omarchy') or stride.version('mlx'),
                         mlx_lm=stride.version('mlx-lm'), revision=stride.MANIFEST['revision'],
                         layers=len(net.types), lexical='mmap', pad_decode=net.pad_decode,
                         load_ns=stride.monotonic()-before)
        reference = None
        for i, k in enumerate((4, *ORDER)):
            due = start+WARM+i*PERIOD
            while clock() < due:
                time.sleep(max(0, due-clock()))
            if not 0 <= clock()-due < 2:
                raise ValueError('request started outside its slot')
            net.reset()
            net.submit_every = k
            mx.reset_peak_memory()
            base = mx.get_active_memory()
            begin = stride.monotonic()
            ids, result = stride.decode(net, rows, 64, split=True)
            end = stride.monotonic()
            if reference is None:
                reference = ids
            if (reference != ids or result['input_sha256'] != stride.IN or
                    result['output_sha256'] != stride.OUT or result['tokens_per_lane'] != 64):
                raise ValueError('token digest mismatch')
            if end/1e9 > due+PERIOD-6:
                raise ValueError('insufficient recovery')
            stride.emit_json(type='case', rep=i-1, stride=k, begin_ns=begin, end_ns=end,
                             peak_delta=mx.get_peak_memory()-base,
                             async_calls_per_step=(len(net.types)-1)//k, **result)
        stride.emit_json(type='complete', cases=len(ORDER), tokens=len(ORDER)*64)
    finally:
        net.lex.close()


if __name__ == '__main__':
    run(Path(sys.argv[1]), float(sys.argv[2]))
