# Eyelinux inference lab

This directory works with an existing local MLX runtime and llama.cpp. The controller, data
generator, verifier and tests use the Python standard library. Model execution needs MLX and
mlx-lm. The optional text mode needs a local tokenizer. Only use trusted local model directories.
There is no installer, automatic model download, network service or custom model code loader.

For the real [Qwen4 35B text decoder](qwen4/README.md), use the dedicated runner. It reads
the 8-bit checkpoint with an SSD-backed n-gram table. See the [measured results](../results/macos-2026-12-11-eyelinux/qwen4/README.md)
for throughput, power and the separate prompt partition test that still fails.

## Measured path

1. [fixture.py](fixture.py) writes a deterministic 64,806,144-parameter Qwen3 MoE test network.
   It has six blocks, 16 experts per block, two active, grouped query attention, 64-wide affine
   groups and 8-bit routers. No downloaded weights, vocabulary or training. Its 4-bit and
   8-bit fixtures test two packed layouts. They have different weights and **cannot** answer
   a quality question or project Qwen4 speed.
2. [engine.py](engine.py) loads standard local MLX language models through the installed
   architecture registry. It checks a packed affine product, warms up, and greedily decodes
   a fixed input with full caches and fresh caches. The control synchronizes every step. The
   candidate queues the next token before reading the current result back. It keeps the
   model loaded across one- and four-lane batches. The batch is synchronous. A separate
   streaming text mode uses mlx-lm's generator and the model's end-of-sequence rules.
3. [compare.py](compare.py) checks repetitions and exact output digests before comparing.
   Keep all runs including misses. A different token is a stop for parity, even when small
   floating point differences might be the reason. Compare power, display and thermal state
   in the metadata manually. The checker does not assert environmental equivalence.
4. [energy.py](energy.py) measures total system energy per generated token by integrating
   PSTR at approximately 4 Hz over repeated complete requests. Startup, warm-up, ten seconds
   of cooldown and model loading are excluded. The host, screen and repeated prompts count.
   Incomplete or stale telemetry fails the run. No battery-hours inference from AC samples.

## Reproduce on macOS

Run from the Eyelinux checkout root. The reference used MLX 0.32.3 and mlx-lm 0.32.0.
If your MLX interpreter differs from `python3`, set `MLX_PYTHON` to its absolute path
before running these commands. Each trial creates a fresh directory under `build/`.

```bash
PY="${MLX_PYTHON:-python3}"
b=benchmarks/eyelinux
mkdir -p build
o=$(mktemp -d build/eyelinux-run.XXXXXXXX)
export TMPDIR="$PWD/$o"
clang -O2 benchmarks/src/smcread.c -framework IOKit -o "$o/smcread"
for bits in 4 8; do
  python3 -I -B "$b/fixture.py" "$o/moe$bits" --bits "$bits"
  caffeinate -i "$PY" -I -B "$b/engine.py" "$o/moe$bits" > "$o/$bits.jsonl"
  python3 -I -B "$b/compare.py" "$o/$bits.jsonl" --reference "benchmarks/results/macos-2026-12-11-eyelinux/metal$bits.json"
done
caffeinate -i "$PY" -I -B "$b/engine.py" "$o/moe8" --energy 30 --tokens 256 --smcread "$o/smcread"
```

To try a real text model supported by the installed mlx-lm, pass a trusted directory with
its config, tokenizer and safetensors and a **nonprivate** text completion with `--prompt`.
Add `--chat` to apply the tokenizer's chat template. The prompt is a command line argument. Generated text goes to the terminal on stderr.
Timing to first nonblank text includes token decoding but excludes tokenization and model
load. Do not use generated text to identify tool calls or authorize actions. The fixed-token
benchmark reports first token, which can include reasoning. Prefill timing includes one
greedy selection. Cold means a fresh prompt cache on an already loaded model. Cached runs
populate all but the last input token before the timer starts. Prompts up to 16,384 tokens
are supported subject to model limits. Cache sizes and model memory remain the operator's
responsibility. The fixture has an 8,192-token context including outputs.

Use `--balanced` with `--energy` to repeat both orders with the same checkpoint. See the
[real checkpoint results](../results/macos-2026-12-11-eyelinux/README.md) for the 16K,
cached and energy checks, the [quality suite](quality/README.md) for instruction following
and the [game comparison](games/README.md) for a second use of the power integrator.

## Linux and the M5

Use [native.sh](native.sh) as in the [handoff](../../native/boot/linux-agent-next.md).
The GPU test includes our [routed kernel](routed.comp). It selects eight of 16 matrices
and computes 768 dot products of width 2,048 for each. It compares one invocation per row
to 32 cooperating invocations. Half scales and biases share a word for the benchmark.
Weights use the [MLX affine packing order](https://ml-explore.github.io/mlx/build/html/python/_autosummary/mlx.core.quantize.html).
This exercises a single projection with an exact CPU oracle. It is **separate** from
the model runtime. The measured rate counts logical weight and scale bytes. Repeated
dispatches may hit cache. Neither this kernel nor the FMA test measures matrix units.

**Confirmed in upstream sources.** [omarchy-mlx](https://github.com/joshuaswarren/omarchy-mlx)
is an MIT-licensed Vulkan backend. The authors
[measured an M5 Max](https://github.com/joshuaswarren/omarchy-mlx/blob/main/receipts/2026-12-08-m5-nvfp4-gather-w2-default/README.md)
with a different wheel and model. The project VM probe used
[v0.7.56](https://github.com/joshuaswarren/omarchy-mlx/releases/tag/v0.7.56), Linux aarch64
CPython 3.14, wheel version 0.32.4.dev202612031906+9a89fad90, SHA-256
`24ca7106debc543ab1cbcbc673a3cade1b3c342693b7d56d23ceb0c7b2adb9a0`. The unprivileged VM
could import it but the backend declined to fall back to CPU without supported Vulkan.
Keep it in a separate environment from upstream mlx. No channel switches or system Mesa
replacement. Leave MLX_PYTHON unset until that environment and its dependencies are verified.
Test the fixture through [mlx-lm](https://github.com/ml-explore/mlx-lm) first. The installed
0.32.0 has no qwen4_moe class. Longer context, hybrid caches, n-gram lookup, MTP and the
Neural Engine remain unverified. See the [model study](../../research/eyelinux-evidence/models.md).

The GGUF control uses [llama.cpp](https://github.com/ggml-org/llama.cpp) and the existing
synthetic generator with deterministic SHAKE-256 bytes. Regenerate older random fixtures.
Compare build 10280 (61881b1f7) on both sides. Do not average unlike engines or models.

## Same-machine report

The [native batch](native.sh) runs [parity.py](parity.py) after the hardware
checks. It writes `mac-comparison.json` alongside the raw results in the
private run directory. The [December 11 controls](../results/macos-2026-12-11-eyelinux/README.md)
and test code ship in this checkout. A Linux agent needs no Apple binaries,
private disassembly or additional download for this comparison.

Each row gives the actual values, unit and relative speed. A value of 1.2
means Linux was 20% faster by that metric. For time measurements this is
macOS time divided by Linux time. Missing optional suites get explicit skips.
Partial runs, mismatched dimensions and invalid measurements stop the report.
The reference includes four FMA thread counts, four STREAM operations, five GL
workloads and seven Vulkan measurements. The Mac Vulkan path uses MoltenVK.
All comparisons are exploratory. The slowest relative metric is a lead,
and its importance depends on how much of a real workload it occupies.

| Observation | Check during the same session |
|---|---|
| Slow GL draws with strong arithmetic | Compare submit-and-wait p50 and p90. Look at `submission` in `expert-comparison.json` to isolate five waits versus one with the same shaders. |
| Slow uploads with fast STREAM | Separate the graphics upload path from CPU memory bandwidth. Check whether readback is slow too. |
| Long device times on routed work | Compare one lane with 32 at each bit depth, then gate fusion and down projection with the same reduction method. Report both p95s alongside the median. |
| High idle draw | Record PSTR, display rail and deep idle residency. Test the sampler on/off/on. The earlier brightness settings were uncontrolled, so no power ratio is calculated. |

All variants run in user space. No driver or system settings change. Keep
[private analysis](../../native/boot/research-lab.md) on this laptop. For any unexplained gap, send
back the workload, versions, units and a specific hypothesis. Test the
hypothesis with original code and fresh measurements. A boot or kernel
change still needs separate verification.
