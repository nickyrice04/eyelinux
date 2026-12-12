# Four questions on one document

December 12, 2026 · M5 Max 16-inch, 40 GPU cores, 128 GB · macOS 26.6.2
on AC, power mode 2 · MLX 0.32.3, mlx-lm 0.32.0 · Qwen4 35B A3B oQ8e,
greedy text, no reasoning or speculation, padded stream gates, SSD-backed n-grams.

The [video study](../../../research/eyelinux-evidence/qwen4-dec12.md) suggested measuring
the cost of a completed task. This small controlled test isolates prompt reuse.
It makes no calls to external tools or agents.

## Latency

[Raw JSONL](branch.jsonl) · [Runner](../../eyelinux/qwen4/branch.py) · [How to try your own document](../../eyelinux/qwen4/README.md)

| Processing 4 questions in sequence | Group, median seconds | Input positions evaluated | First text, question 1 | First text, questions 2–4 |
| --- | ---: | ---: | ---: | ---: |
| Whole prompt each time | 6.281 | 4,316 | 1,422 ms | 1,443 ms |
| Split at 1,050 and recompute each time | 6.092 | 4,316 | 1,474 ms | 1,444 ms |
| Same split, restore the shared state | 1.916 | 1,166 | 1,436 ms | 59 ms |

The first question still pays for the document. Median staging was 1.344 s and MLX
reported an increase of 86,163,456 active bytes during staging. That is a point-in-time
difference, excluding Python allocations and the system page cache. Reuse avoided
3,150 positions (73.0%), or 50,400 logical n-gram row lookups. The group finished
3.18× faster than the same split and 3.28× faster than whole prompts. Longer outputs
or less shared input would reduce the benefit.

**Protocol.** The [fixture](../../eyelinux/qwen4/branch.py) creates 64 synthetic inventory
entries and four distinct lookups. Every input has 1,079 tokens, including 29 tokens
after the split. Each output has five tokens plus a stop. A preliminary request for
plain digits produced the right codes in Markdown bold and failed the format check.
The measured fixture explicitly requests bold. It checks exact rendered answers after
trimming outer whitespace, requires a stop within 12 steps, and compares hashes of
all generated token IDs before the stop. All 36 timed answers matched, including the
whole-prompt control. A prior [boundary counterexample](../macos-2026-12-11-eyelinux/qwen4/README.md)
still applies. Desk keeps independent turns.

After one unmeasured split group, three rounds rotated the order so each path
ran first, second and last. Group times include building and restoring the snapshot,
generation, stop detection and Python validation. Model load, tokenization and warm-up
are excluded. The first-text medians include initial staging on question 1. Follow-up
medians use nine samples per mode. This metric counts any nonblank decoded text,
including Markdown punctuation. The median complete answer on follow-ups took 118 ms
with reuse versus 1,506 ms at the same split. The power source and mode matched
before, between and after measured groups. A separate run that crossed from battery
to AC was excluded from timing.

## Energy per correct group

[Raw JSONL](branch-energy.jsonl) · [Power integration](../../eyelinux/energy.py)

| Order | Mode | Groups | Seconds | System watts | Joules per 4 answers |
| --- | --- | ---: | ---: | ---: | ---: |
| 1 | Recompute split | 3 | 18.099 | 137.4 | 828.96 |
| 2 | Reuse | 8 | 15.650 | 130.7 | 255.63 |
| 3 | Reuse | 7 | 15.907 | 109.3 | 248.37 |
| 4 | Recompute split | 3 | 21.521 | 102.7 | 736.84 |

Reuse used **69.2% and 66.3% less energy per group** in opposite orders. One
complete untimed group warmed each window. Each timed group started with a new
document prefill. Each window ran for at least 15 seconds and finished its last
group. All 84 timed answers matched the split reference. The integrated samples
of SMC PSTR include the screen and other system activity, with no idle subtraction.
AC power and mode 2 were stable at the sample boundaries. Mean system watts changed
substantially over the session and were higher for reuse in the second pair.
These short runs do not establish an idle power improvement, battery life or Linux
performance. The saving here comes primarily from skipping repeated work.

## Reproduce

From the checkout root, follow the [model checks](../../eyelinux/qwen4/README.md)
first. On macOS with the verified checkpoint, run on a stable power source with
the same display settings, in an otherwise quiet session.

```bash
q=benchmarks/eyelinux/qwen4
py="${MLX_PYTHON:-python3}"
m="${QWEN4_MODEL:-build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp}"
mkdir -p build
o=$(mktemp -d build/branch.XXXXXXXX)
clang -O2 benchmarks/src/smcread.c -framework IOKit -o "$o/smcread"
caffeinate -i "$py" -I -B "$q/branch.py" "$m" --benchmark > "$o/branch.jsonl"
caffeinate -i "$py" -I -B "$q/branch.py" "$m" --energy 15 --reps 2 \
  --smcread "$o/smcread" > "$o/branch-energy.jsonl"
```

The offline [regression checks](../../eyelinux/qwen4/test_branch.py) cover branch
isolation, token merging, context and ownership errors, the published question and
token hashes and the relationship between energy, wall time and completed groups.
