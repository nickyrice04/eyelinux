# How much do four extra CPU waits cost?

This benchmark measures five dependent integer kernels on one queue. Run it with
Metal in macOS and native Vulkan in Linux on the same M5 Max. Every schedule
records fresh commands before submission. Each kernel reads two 32-bit values
and writes one. Sizes are 4 KiB, 256 KiB and 4 MiB **per stage**. Six regions
hold the input and each intermediate result. The largest working set is about
24 MiB plus guards. Caches influence these measurements. They do not establish
peak DRAM bandwidth, model throughput or desktop frame latency.

| Mode | Dispatches | Command buffers | Queue submissions | Host waits |
| --- | ---: | ---: | ---: | ---: |
| `many` | 5 | 5 | 5 | 5 |
| `final` | 5 | 5 | 5 | 1 |
| `batch` | 5 | 1 | 1 | 1 |

Compare `many` with `final` to isolate the wait policy. Compare `final` with
`batch` to see what consolidating command buffers adds. A Metal compute
encoder still ends after each dispatch. Each Vulkan dispatch retains the same
pipeline bindings, push constants and memory barrier.

## Run on Linux

Use the checkout root, an ordinary desktop user on the native J716c, a quiet
system, the same AC power state, and comparable display and thermal conditions.
Record the kernel and Mesa version locally. Keep other heavy workloads and
validation layers out of timed passes. Start each new build in fresh private
storage. No network access, settings changes, models or credentials are needed.

Keep the same source revision for both builds. The embedded fixture hash
covers `harness.h`, `step.inc`, `chain.metal` and `chain.comp`. It identifies
the shared workload. Record the revision separately to track backend changes.

The build uses Bash, Python 3, a C11 compiler, Vulkan 1.1 headers and loader,
`glslangValidator` and `spirv-val`. An offline fallback is described below.

```bash
set -euo pipefail
umask 077
b=benchmarks/match/submit
mkdir -p build/match/submit
out=$(mktemp -d build/match/submit/linux.XXXXXXXX)
export XDG_CACHE_HOME="$out/cache" MESA_SHADER_CACHE_DISABLE=true
bash "$b/build.sh" test "$out/test"
bash "$b/build.sh" vulkan "$out/bin"
export TMPDIR="$out/bin/tmp"
timeout -k 5 90 "$out/bin/submit" --smoke > "$out/smoke.jsonl"
python3 -I -B "$b/report.py" "$out/smoke.jsonl"
```

The smoke report must say `correctness_only` with 54 verified samples and
prefixes zero through five. For the native measurements, allow cooling between
runs. Keep each trace intact. Repeat the host pass three times, using fresh
filenames, before drawing a conclusion.

```bash
timeout -k 5 90 "$out/bin/submit" --run > "$out/host-1.jsonl"
python3 -I -B "$b/report.py" "$out/host-1.jsonl" > "$out/host-1.json"
```

If `meta.valid_bits` is positive, run this separate timestamp pass after cooling.
It adds Vulkan query commands. Keep its timings separate from the host passes.

```bash
timeout -k 5 90 "$out/bin/submit" --run --queries > "$out/queries.jsonl"
python3 -I -B "$b/report.py" "$out/queries.jsonl" > "$out/queries.json"
```

### Offline ARM guest

Use the same build commands. In a Linux guest with an existing CPU Vulkan ICD
such as lavapipe, replace the native smoke with these checks. A second check
exercises timestamps if the ICD exposes them. If the Khronos validation layer
is installed, repeat the smoke with `VK_INSTANCE_LAYERS=VK_LAYER_KHRONOS_validation`
and review stderr. Any validation error blocks promotion.

```bash
timeout -k 5 90 "$out/bin/submit" --smoke --software > "$out/cpu.jsonl"
python3 -I -B "$b/report.py" "$out/cpu.jsonl"
timeout -k 5 90 "$out/bin/submit" --smoke --software --queries > "$out/cpu-queries.jsonl"
python3 -I -B "$b/report.py" "$out/cpu-queries.jsonl"
```

The CPU backend and translated Vulkan on macOS are restricted to smoke tests.
Timed Vulkan runs require an integrated Apple GPU. Software traces carry no
performance conclusions.

### Offline shader and SDK fallback

If either shader tool is missing, [offline.py](offline.py) requires
`build/astra-lab/chain.spv` from this checkout's validated build. The source
and module hashes are pinned in that script. The local shader build used
glslang 16.6.0 targeting Vulkan 1.1. A failed local compilation or validation
stops the run. The fallback copies only bytes it verified and reruns
`spirv-val` when available. A missing or changed module stops the build.

With no system headers, the build can unpack the project's existing
`build/astra-lab/vulkan-headers.tar.gz` using the
[pinned header extractor](../../eyelinux/headers.py), or use a previously
prepared sibling `include/vulkan/vulkan.h` if that archive is absent.

## Run on macOS

Use native Apple clang and the installed Metal and Foundation frameworks. The
program compiles its embedded Metal kernel at startup, before measurement. Use
the same quiet window and thermal checks as other native Mac runs.

```bash
set -euo pipefail
umask 077
b=benchmarks/match/submit
mkdir -p build/match/submit
out=$(mktemp -d build/match/submit/metal.XXXXXXXX)
caffeinate -i bash "$b/build.sh" test "$out/test"
bash "$b/build.sh" metal "$out/bin"
export TMPDIR="$out/bin/tmp"
caffeinate -i "$out/bin/submit" --smoke > "$out/smoke.jsonl"
python3 -I -B "$b/report.py" "$out/smoke.jsonl"
caffeinate -i "$out/bin/submit" --run > "$out/host-1.jsonl"
python3 -I -B "$b/report.py" "$out/host-1.jsonl" > "$out/host-1.json"
```

When both traces are available in private local storage, compare like schedules
with `python3 -I -B benchmarks/match/submit/report.py LINUX_HOST_JSONL --reference METAL_HOST_JSONL`.
The `vulkan_over_metal_host_time` values divide Linux host duration by macOS host
duration at each percentile. Lower than one favors Linux. The comparison
requires complete native runs using this fixture. It omits GPU time ratios
because timestamp boundaries differ between APIs.

For repeated host runs on one OS, use
`python3 -I -B benchmarks/match/submit/report.py HOST_1_JSONL HOST_2_JSONL HOST_3_JSONL`.
This prints each run's host percentiles, their medians and the number of runs
favoring each candidate at each percentile. It keeps runs separate and rejects
mixed backends or timestamp passes.

## What the harness verifies

* [step.inc](step.inc) defines the same unsigned wraparound arithmetic and
  neighbor permutation for C, Metal and GLSL. Each workgroup has 128 lanes.
  Later steps read across workgroups. A fresh seed is shared by all three
  schedules within each round.
* CPU setup fills all six active regions and their guards with poison, then
  copies the input. After completion a byte comparison checks the input,
  **all five outputs** and 16 guard words on both sides of every region.
  A compact check in each JSON row lets the Python report independently
  reconstruct selected oracle words and detect fixture drift. The C comparison
  covers the entire active allocation.
* Before warmup the harness encodes five commands, enqueues only the first
  zero through five on successive trials, drains the submitted subset, checks
  the written prefix and untouched suffix, and immediately reuses the buffer.
  This exercises early cancellation between submissions on a single queue.
  Multi-queue execution, device loss recovery and concurrent model eviction
  require separate tests.
* Metal uses [tracked hazards](https://developer.apple.com/documentation/metal/mtlhazardtrackingmode/tracked)
  on shared storage. The final policy [waits for the last command buffer](https://developer.apple.com/documentation/metal/mtlcommandbuffer/waituntilcompleted%28%29)
  and checks every completion before reading. Vulkan uses coherent mapped
  storage and [compute and host memory dependencies](https://docs.vulkan.org/guide/latest/synchronization_examples.html).
  Its [one wait covers every submitted fence](https://docs.vulkan.org/refpages/latest/refpages/source/vkWaitForFences.html).
  Commands and resource references survive the wait. A timeout, failed status,
  mismatch or incomplete output fails the run.
* The host-only test backend corrupts the input, an intermediate, the final
  output, a guard and an unsubmitted stage in separate tests. Each must fail.
  The parser also rejects reordered, truncated and mixed traces.

## Reading a report

Each size has 12 warmup rounds followed by 600 measured rounds. Every six
rounds visit all permutations of the three schedules. Each schedule runs
first, second and third equally often. A completed timed run contains 5,400
verified samples. Raw times are nanoseconds. Summaries under `sizes_bytes` give
nearest-rank p50, p95 and p99 in microseconds. A p99 estimate at this sample
count has only six observations above its rank. Check all runs for tail
stability.

| Field | Interval |
| --- | --- |
| `encode_us` | Command creation or pool and fence reset plus recording |
| `submit_us` | Sum of queue submission or commit calls |
| `wait_us` | Sum of host blocking calls |
| `host_us` | Elapsed time from encoding through last wait, including loop and clock overhead |
| `thread_us` | CPU time on the submitting thread, excluding driver worker threads |
| `poison_us`, `write_us` | Full active allocation fill, then input memcpy, both outside host timing |
| `read_us` | Full compare against the CPU oracle after the waits, outside host timing |
| `gpu_span_us` | First command start to last command end, including any idle gaps |
| `gpu_sum_us` | Sum of command durations, which can overlap |

Metal reports [command-buffer times](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime)
when available. Check `gpu_samples` for coverage. Vulkan uses separate
[top and bottom timestamp queries](https://docs.vulkan.org/samples/latest/samples/api/timestamp_queries/README.html)
with the selected queue's valid bits and period. Both intervals include work
around the shader. Neither interval measures shader occupancy. The report
does not add separate phase percentiles.

For each pair, speedup equals control time divided by candidate time in the
same round. Higher than one favors the candidate. Inspect paired savings,
candidate wins, the distribution of six-round block medians and median time
by schedule position. Block spread describes run variation without assuming
independent samples. A good candidate should also hold up at p95 and p99
across runs.

For Seymour, next repeat the winning wait policy on the existing
[routed-expert workload](../../eyelinux/vulkan/README.md). Retain descriptors,
weights, temporary uploads and output mappings through retirement. Test early
exits and immediate buffer reuse. Require exact intermediate checks, numerical
evaluation, time to first token and decode latency under realistic contention
before changing defaults.
