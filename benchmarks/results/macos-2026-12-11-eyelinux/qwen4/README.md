# Qwen4 35B on the M5 Max

**Measured, December 11.** [Exact checkpoint](../../../eyelinux/qwen4/oq8.json),
[decoder and replay instructions](../../../eyelinux/qwen4/README.md).
16-inch MacBook Pro, 40 GPU cores, 128 GB, macOS 26.6.2, Metal, MLX 0.32.3,
mlx-lm 0.32.0, AC, power mode 2. Desktop active, uncontrolled brightness and refresh.
The checkpoint contains 3,260 tensors. All 22 files verified. The oQ8e text path uses
greedy decoding without the separate MTP or vision modules. No other decoder has
verified these logits. **Native Linux GPU throughput is unknown.**

## Single and batched throughput

Three runs per cell, medians, fixed input IDs, 64 outputs per lane. The measured
decode interval covers the 63 tokens after the first. Each prompt is processed
up to its final token, then that token is evaluated separately. Reuse excludes the
first part from elapsed time. The asynchronous variant submits work every four
layers during decode so Python can construct subsequent layers as the GPU works.
The synchronous baseline submits the whole step at once.

| Metric | [Baseline](baseline.jsonl) | [Queued, SSD mapping](queued.jsonl) | [Queued, file reads](pread.jsonl) | [Queued, RAM copy](ram.jsonl) |
|---|---:|---:|---:|---:|
| One lane after 128 input tokens, tok/s | 40.93 | 45.53 | 45.96 | 46.22 |
| Four lanes combined, same length, tok/s | 155.92 | 173.69 | 171.44 | 174.08 |
| Input rate through first token at 512, tok/s | 846.55 | 898.58 | 851.40 | 852.40 |
| Time to first token at 512, ms | 604.81 | 569.79 | 601.36 | 600.66 |
| With 511 tokens cached, ms | 24.65 | 22.19 | 22.75 | 22.66 |

**Decision.** Keep the file mapping and queue every four layers. Single-lane speed rose
11.2% and combined speed rose 11.4%. The RAM copy gained only 1.5% over the queued
mapping on this short single-lane input. The memory cost of that copy is 23.04 GB.
Four simultaneous lanes in one batch give about 43.4 tok/s per lane. An interactive
Desk session has one lane. The 500–700 tok/s target remains open. These runs do not
compare speculative decoding, other quantizations or a second model.

The [longer run](long.jsonl) gave 871.59 input tok/s, 1,762.30 ms to the first token,
122.14 ms with 1,535 positions cached and 45.17 decode tok/s at 1,536 input tokens.
The three cached times ranged from 79.615 to 134.024 ms. Investigate the long-prefix
cost before extrapolating. The decoder has a hard 2,048-position budget including reply.

[First visible text](text.jsonl) uses a separate 39-token chat request for the sum
of 17 and 25. Five repetitions per condition after warm-up. Each answer was exactly
42. Median first digit and complete answer were 86.94 and 108.78 ms fresh, 22.06
and 44.06 ms with 38 positions already evaluated. This clock starts with token IDs
in memory and ends at decoder text availability, before HTTP or UI work.

## Correctness and limitations

The [comparator](../../../eyelinux/qwen4/compare.py) checks every repetition of the
four 18-row trials for identical generated token IDs on the same input and split.
The longer run passes its own internal checks. Replay from this directory.

```sh
python3 -I -B ../../../eyelinux/qwen4/compare.py baseline.jsonl queued.jsonl pread.jsonl ram.jsonl
python3 -I -B ../../../eyelinux/qwen4/compare.py long.jsonl
```

**Failed separate check.** The [original run](mismatch.jsonl) stopped when a single
128-token prefill produced different greedy IDs from 127 + 1. The [diagnostic](boundary.jsonl)
fed both implementations identical output histories. The first difference was token 3.
The winning token led the alternate by 0.3125 in one path and lost by 0.0625 in the
other. Different floating-point execution is a hypothesis. Keep the mismatch open,
disable arbitrary cross-request cache reuse and compare independent layer outputs next.
Baseline records predating the scheduling switch omit submit_every and mean 0.

On the [20-task suite](../../../eyelinux/quality/README.md), [baseline](quality.jsonl)
and [queued](queued-quality.jsonl) returned matching text hashes and **16/20**.
All four each in lookup, arithmetic and permission questions passed. JSON array,
nested JSON, Python list and branch tasks failed. The 0.5B control got 2/20 on
the same tasks using a different tokenizer and template. Use executable checks
outside the model for every permission. This is a small diagnostic.

## Whole system on AC

[Baseline](energy.jsonl) and [queued](queued-energy.jsonl) each use one sustained
window after warm-up, whole 128-token prompts and 128 outputs, repeated until at
least 30 s elapsed. Within a window, every response hash must match its warm-up.
Integrate SMC PSTR over time, including prompt work, display and desktop activity.

| Metric | Synchronous | Queued |
|---|---:|---:|
| Samples and elapsed time | 127 in 33.17 s | 124 in 32.36 s |
| Output tokens | 1,280 | 1,408 |
| Total power | 77.87 W | 85.71 W |
| Joules per output | 2.018 | 1.970 |

This 2.4% observed difference needs repetitions in reverse order on an idle desktop.
It does not establish a battery-life improvement.

## N-gram table on SSD

[Host data](lexicon.jsonl) and [separate ARM Linux VM data](lexicon-arm-vm.jsonl)
use 128 deterministic input IDs and 2,048 selected rows. Each method returned the same
294,912 bytes, hashing weights, scales and biases in that order. The index hash is
`6837233b3941731dfdeb0ea1f1f79cd24898e20cffe8c110110baa50841eb7de`.
The output hash is `9b58249fd7a833484b3d9d5fbec46c91e8fda8317ec3ab66e5d87279986f6adc`.
The VM used read-only virtiofs. It demonstrates Linux reader compatibility only.

| macOS method | Setup ms | First gather ms | Median of five repeats ms |
|---|---:|---:|---:|
| File mapping | 4.51 | 226.84 | 0.92 |
| Positional reads | 0.16 | 5.36 | 3.07 |
| Full copy | 1,816.51 | 2.04 | 0.73 |

**Order matters.** The mapping ran first and took 2,493 major faults in its first
gather. Positional reads then reused the same rows. Finally a RAM control read all
23,040,516,096 table bytes. The first-column setup excludes inspection and computing
the indices. A mapped first gather increased peak process RSS by 100.34 MB. Copying
all table fields increased it by 23.05 GB during setup alone.

[Page snapshots](residency.jsonl) from mincore counted 952,711 of 1,406,333 table
pages present during the RAM inference trial, 826,283 before the standalone reader
tests, and all pages afterwards. Pages here are 16 KiB. A memory map allows reclaim.
It does not impose a hard cap on the system cache. No pages were purged, locked or
forced out. For a fair cold-start comparison, sample naturally cold machines with
disjoint input sets and change trial order across starts.
