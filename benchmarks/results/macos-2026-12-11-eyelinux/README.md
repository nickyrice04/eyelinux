# Eyelinux measurements · December 11, 2026

**Measured** on the project 16-inch M5 Max, 18 CPU cores, 40 GPU cores, 128 GiB. macOS
26.6.2 (25G83), AC, battery full, pmset powermode 2 at the start and end of the matched
suite, Apple clang 21.0.0. Ordinary desktop work and parallel development remained active.
Display brightness and refresh were not controlled. All host benchmarks used caffeinate -i.
No native v10 result was available in this sitting. Use these as exploratory controls.

**[Real Qwen4 35B, oQ8e](qwen4/README.md)** has its own run sheet, including an SSD versus
RAM test and first visible text. The much higher figures below apply to small test models.

## First optimization

Three repetitions per cell on Metal with MLX 0.32.3 and mlx-lm 0.32.0. Medians below.
Greedy, 128 input tokens and 64 output tokens per lane unless indicated. No speculative
draft. First token is timed separately. Decode counts the remaining 63 tokens per lane.
The same generated IDs were required across control, candidate, repetitions and cache
conditions for each specific batch, input and model. All 144 timing rows, including a second real-model run at 16K, passed this
test. It says nothing about the quality of the answer. Four lanes share a synchronized
batch. Independent agent submissions still need latency and fairness tests.

| Model and metric | Synchronize every step | Queue one step ahead |
|---|---:|---:|
| Real Qwen2.5 0.5B 4-bit, one lane, tok/s | 455.72 | 609.71 |
| Same, four lanes combined, tok/s | 1,609.85 | 2,094.66 |
| Same, 2,048 input tokens, first token ms | 50.25 | 49.59 |
| Same, 2,047 tokens already cached, first token ms | 2.48 | 2.57 |
| Generated MoE, 4-bit, one lane, tok/s | 1,344.29 | 1,669.97 |
| Generated MoE, 8-bit, one lane, tok/s | 1,293.96 | 1,745.96 |
| Generated MoE, 8-bit, four lanes combined, tok/s | 5,089.93 | 6,909.09 |
| Generated MoE, 8-bit, sustained total power W | 44.168 | 51.770 |
| Same, millijoules per output token | 34.733 | 30.960 |

**Interpretation.** The 33.8% single-lane gain on the small real model does not carry over
automatically to a bandwidth-limited model. Cached first-token time was slightly worse in the
2K test. The 8-bit fixture drew more watts and used 10.9% fewer joules per token. One
control-first energy pair, 38,400 vs 50,176 outputs, each over about 30 seconds, 256 outputs
per request. This includes 128-token prefills and unrelated machine activity. Repeat in
reverse order on a quiet desktop before choosing defaults. The test path does not change
Seymour's default inference server.

[Real weights](https://huggingface.co/mlx-community/Qwen2.5-0.5B-Instruct-4bit/tree/a5339a4131f135d0fdc6a5c8b5bbed2753bbe0f3)
were pinned to a5339a4131f135d0fdc6a5c8b5bbed2753bbe0f3, weights SHA-256
`ddffab9cbc7bf6dde941c6724841eeca8981fcfa81ca20ff8efff1396326d153`. The timing matrix
uses fixed input IDs. A separate fresh chat-template call on the same model asked
“What is 17 plus 25? Give only the number.” It produced “17 + 25 = 42” with 216.6 ms
to nonblank text, 44 prompt tokens and 11 generated tokens. Correct sum, wrong format.
[Full medians and hashes](qwen-small.json), [4-bit fixture](metal4.json),
[8-bit fixture](metal8.json), [power pair](energy8.jsonl). The fixture load_s fields in
the first two synthetic runs included a pmset probe, so disregard them. The runner now
stops that timer before collecting the environment.

## Recheck with real weights

With the same real model on AC, the [16K run](qwen16k.json) reached these medians over
three repetitions. Full-prefix timing includes the first greedy choice. The cached case
reuses exactly 16,383 tokens. The pipeline starts *after* the first token, so any variation
in first-token time between the two scheduling modes is noise, not an optimization.

| 16,384-token prompt | Synchronous | One step ahead |
|---|---:|---:|
| First token, fresh cache | 948.93 ms | 889.56 ms |
| First token, prefix already in cache | 4.84 ms | 4.57 ms |
| Full prompt rate | 17,266 tok/s | 18,418 tok/s |
| Single-lane decode after fresh prompt | 221.40 tok/s | 249.20 tok/s |

The decode gain shrank to 12.6% with the long prompt. In a separate [energy run](qwen-energy.jsonl)
the short 128-token prompt and 256 outputs ran in four windows of about 30 seconds in the order
synchronous, queued, queued, synchronous. Ten seconds of cooldown preceded each change of window.
All repeated outputs had one hash. Sum joules and divide by total output tokens within each mode.

| Whole system | Synchronous | One step ahead |
|---|---:|---:|
| Outputs | 25,856 | 35,840 |
| Outputs/s including prompts | 424.53 | 594.46 |
| Mean power | 81.31 W | 96.54 W |
| Millijoules per output | 191.52 | 162.39 |

The energy cost fell 15.2% per token while power rose 18.7%. Both orders favoured queuing.
Desktop work continued, including brief separate model checks. Retest with no other apps and
repeat on battery before making power policy. A separate [instruction test](../../eyelinux/quality/README.md)
found only two exact passes in 20 on this tiny checkpoint. Require external permission gates.

Run the [inference lab setup](../../eyelinux/README.md#reproduce-on-macos) first in
the same shell. Set `QWEN2_MODEL` to the local checkpoint directory if it differs
from the default below.

```bash
m="${QWEN2_MODEL:-build/eyelinux/qwen}"
caffeinate -i "$PY" -I -B "$b/engine.py" "$m" --length 16384 > "$o/qwen16k.jsonl"
python3 -I -B "$b/compare.py" "$o/qwen16k.jsonl" --reference benchmarks/results/macos-2026-12-11-eyelinux/qwen16k.json
caffeinate -i "$PY" -I -B "$b/engine.py" "$m" --energy 30 --balanced --tokens 256 --smcread "$o/smcread"
```

## Vulkan compiled to Metal

MoltenVK 1.4.2, Vulkan 1.1 request. All 6,144 outputs checked in each of 21 dispatches
per variant. Median submit-to-fence wall time excluding the first dispatch. Width 2,048,
eight selected experts, 768 rows each.

| [Projection](routed.jsonl) | One lane per row | 32 lanes per row | Speedup |
|---|---:|---:|---:|
| 4-bit affine | 835.0 µs | 182.5 µs | 4.58× |
| 8-bit affine | 522.5 µs | 219.5 µs | 2.38× |

The [FMA check](vkcompute.jsonl) produced zero absolute error, median 7.841 TFLOP/s with
512 iterations, seven repeats. A separate [Metal run](gpu-metal.jsonl) measured 14.71 TFLOP/s
FP32, 551.69 GB/s shared copy and 53.29 TFLOP/s MPS FP16 GEMM at 4,096. These programs use
different kernels and timing boundaries. There is no native Honeykrisp measurement here.

## Same-machine controls

| [Matched tests](native.json) | New macOS control | Older Linux evidence | Native v10 |
|---|---:|---|---|
| CPU FMA, 1 and 18 threads | 125.97 and 1,684.94 GFLOP/s | v9 near parity | Pending |
| STREAM triad, 18 threads | 344.55 GB/s | See prior runs | Pending |
| GL ALU | 12,490 GFLOP/s | v8 118% of then-current control | Pending |
| GL draws | 2.473 million/s | v8 41% | Pending |
| GL upload | 49.24 GB/s | v8 46% | Pending |
| 4 KiB durable writes, 1 and 4 threads | 260 and 296 IOPS | About 65% before v10 | Pending |
| Total power at rest | No qualified sample | v8 about 30 W against earlier macOS 8.7 W | Pending |

See the [historical comparison](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/research/omarchy-m5-upstream-check-2026-12-10.md).
Do not multiply the old ratios by the new baselines. The [storage control](storage.json)
used one 8 GiB file, one pass, 5 s per random workload. Compare Linux fdatasync with
macOS F_FULLFSYNC. The temporary file was removed. [llama.cpp](llama.jsonl) build 10280
on deterministic synthetic Llama 1B Q4_0 averaged 18,508 and 16,060 prompt tok/s at
512 and 2,048, and 444.2 tok/s for 128 outputs, five repetitions.

**Discard the nominal idle figure in native.json for parity.** The battery controller's
slow refresh gave 27.12 W in the last 25 s, above the next single-thread phase. Direct
[PSTR](power.jsonl) over a separate 65 s window averaged 15.02 W (median 13.95, range
11.37–39.64). PDBR averaged 7.11 W, versus [2.24 W in the older 50% display test](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/benchmarks/results/macos-2026-12-02-smc-power/README.md).
The display hypothesis needs a matched brightness sweep. Neither sample supports a
battery-life estimate.

## Reproduce

For the other controls, run from the Eyelinux checkout root. The storage test
writes an 8 GiB temporary file. Allow additional space for the GGUF fixture.

```bash
mkdir -p build
o=$(mktemp -d build/eyelinux-reference.XXXXXXXX)
export TMPDIR="$PWD/$o"
benchmarks/macos/run_native_parity.sh "$o/parity"
clang -O2 -pthread benchmarks/src/storbench.c -o "$o/storbench"
caffeinate -i python3 -I -B benchmarks/storage_parity.py run --durable --runs 1 "$o/storbench" "$o/durable" "$o/storage.jsonl"
clang -O2 benchmarks/src/smcread.c -framework IOKit -o "$o/smcread"
caffeinate -i "$o/smcread" -n 65 PSTR PDBR PHPC PDTR TCMb > "$o/power.jsonl"
caffeinate -i python3 -I -B tools/synth_gguf.py --preset llama3.2-1b --quant q4_0 --out "$o/fixture.gguf"
caffeinate -i llama-bench -m "$o/fixture.gguf" -ngl 99 -t 6 -p 512,2048 -n 128 -r 5 -o jsonl
```

For the shader build, keep the work directory above and set `VULKAN_SDK` to the
absolute path of an existing runtime with `include/` and `lib/`. Set `MOLTENVK_ICD`
if the MoltenVK driver manifest is elsewhere. The example uses `glslangValidator`
and `spirv-val` from your PATH. For the FMA test omit the routed define, use
`benchmarks/src/vkcompute.comp` and pass `512 7` after the SPIR-V.

```bash
RT="${VULKAN_SDK:?Set VULKAN_SDK to the local Vulkan runtime directory}"
icd="${MOLTENVK_ICD:-$RT/share/vulkan/icd.d/MoltenVK_icd.json}"
glslangValidator -V benchmarks/eyelinux/routed.comp -o "$o/routed.spv"
spirv-val "$o/routed.spv"
clang -O3 -DEYELINUX_ROUTED -I"$RT/include" -L"$RT/lib" -lvulkan -Wl,-rpath,"$RT/lib" benchmarks/src/vkcompute.c -o "$o/routed"
VK_ICD_FILENAMES="$icd" caffeinate -i "$o/routed" "$o/routed.spv"
```

## CPU priority

**Measured.** One FMA thread, five repetitions per process. AC, mode 2, same compiler and flags
as the matched CPU set. [Six runs](qos.jsonl) in forward and reverse order gave these medians.

| Requested QoS | Forward GFLOP/s | Reverse GFLOP/s | CPU indices sampled at the ends of the last repetition |
|---|---:|---:|---|
| User interactive | 125.395 | 125.564 | 12→17 and 13→16 |
| Utility | 125.746 | 125.358 | 12→12 and 14→17 |
| Background | 33.072 | 32.729 | 0→4 and 0→5 |

**Observed.** The local sysctl reports two CPU performance levels. Super has six logical CPUs
with 16 MiB L2 per six, Performance has 12 with 8 MiB L2 per six. This provides a reason to
test separate priorities for interactive and background work on Linux. **Unknown.** The
benchmark requests QoS without reading the effective value back. Sparse CPU samples do not
resolve residency, frequency or the mechanism behind the rate difference. The slowest class
may use more energy per completed task. Time the same amount of work, integrated watts and
foreground latency under contention before choosing an affinity or priority policy.

```bash
sysctl hw.nperflevels
for n in 0 1; do
  sysctl "hw.perflevel$n.name" "hw.perflevel$n.logicalcpu" "hw.perflevel$n.l2cachesize" "hw.perflevel$n.cpusperl2"
done
clang -O3 -mcpu=apple-m4 -pthread benchmarks/src/cpubench.c -o "$o/cpubench"
for qos in ui utility bg bg utility ui; do
  caffeinate -i "$o/cpubench" fma -q "$qos" -t 1 -r 5
  sleep 3
done
```
