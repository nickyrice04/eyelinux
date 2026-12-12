# Qwen4 routed experts on Linux Vulkan

This experiment replays the routed part of one [Qwen4 feed-forward block](../qwen4/network.py)
for one token. The question is how much time a Linux backend can save by keeping
intermediates on the GPU and submitting the whole sequence once.

| Schedule | Dispatches | Host waits | Change being tested |
| --- | ---: | ---: | --- |
| `separate` | 5 | 5 | Up, gate, SiLU product, down, weighted sum |
| `recorded` | 5 | 1 | Same shaders recorded together |
| `fused` | 3 | 1 | Read activations once for up and gate, write only their activated product |
| `down-mix` | 2 | 1 | Apply routing weights while projecting down, then reduce once per output channel |
| `fused-subgroup` | 3 | 1 | Reduce dot products with subgroup arithmetic and one workgroup barrier |
| `down-mix-subgroup` | 2 | 1 | Combine both fusions with the subgroup reduction |

Every schedule uses a single coherent mapped buffer, preferring device-local memory.
The [compute barriers](https://docs.vulkan.org/guide/latest/synchronization_examples.html)
keep intermediates visible across dispatches. The last two variants require
[compute subgroup arithmetic](https://docs.vulkan.org/guide/latest/subgroups.html)
and handle the implementation's subgroup width dynamically. No driver settings change.

## Down projection and routing

Each of the eight experts produces 2,048 outputs. The three-dispatch path
reduces 16,384 dot products into a 64 KiB array before weighting them. In
`down-mix`, a group of 64 lanes owns one final output channel. Each lane
computes eight partial products per expert, applies the corresponding routing
weight and sums across all eight experts. One final reduction combines the
lanes. That leaves 2,048 workgroup reductions and removes a dispatch, a
compute barrier and a 64 KiB write followed by a 64 KiB read per block.

These counts describe the shader. The benchmark still reserves the array to
support all schedules in one allocation. The candidate must leave every word
of the omitted scratch arrays at its poison value. Physical memory traffic
depends on caching. Doing more work per lane exposes fewer parallel groups
and repeats the routing multiply in each lane. Native timing will determine
which trade wins. The FP32 summation order changes, so the independent FP64
comparison still applies.

## Run offline

From the checkout root, use a Linux ARM64 guest with Vulkan headers and loader,
a software Vulkan device, a C11 compiler, `glslangValidator`, `spirv-val` and Python 3.
The fixture is deterministic and needs no model.

```bash
v=benchmarks/eyelinux/vulkan
mkdir -p build
out=$(mktemp -d build/experts.XXXXXXXX)
python3 -I -B "$v/test_layout.py"
bash "$v/run.sh" --check "$out/fixture"
```

For a local [pinned checkpoint](../qwen4/oq8.json), verify all hashes before first use.
The optional third argument streams eight selected experts from layer zero into the
process through a pipe. It leaves the checkpoint read-only and writes no weight files.

```bash
m=build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp
python3 -I -B benchmarks/eyelinux/qwen4/checkpoint.py "$m" --full
bash "$v/run.sh" --check "$out/model" "$m"
```

Use the [native batch](../native.sh) for the attended v10 desktop tests. Its
Vulkan step uses `bash "$v/run.sh" --native "$out/experts"` with a fresh work
directory. The same optional third argument selects verified local weights.
Native measurements require an ordinary user on J716c, kernel `7.3.0-1-58-ARCH`
and one matching Apple integrated GPU. The software check emits no timings.

### Offline shader fallback

When both SPIR-V tools are present, the runners build and validate locally.
A failure stops the run. If either tool is missing, a staged `build/astra-lab/`
can supply `routed.spv`, `vkcompute.spv`, `basic.spv`, `subgroup.spv` and the
[pinned SDK archive](../headers.py) `vulkan-headers.tar.gz`. The ARM VM compiled
the modules with glslang 16.6.0 and validated all four with `spirv-val`.
Check the set from the checkout root without opening a GPU device.

```bash
python3 -I -B benchmarks/eyelinux/vulkan/shaders.py --check
```

[The verifier](shaders.py) pins SHA-256 for the four modules, three GLSL
sources and shared layout header. It reruns `spirv-val` when available.
Missing or altered inputs stop staging. The benchmark loads only verified
copies in its new results directory. The C programs still compile locally
and all device, timing and numerical checks apply. Without either a staged
bundle or a full toolchain, the native batch reports the Vulkan tests skipped.

## Reading the comparison

The native batch saves `experts.jsonl` and [checks](../verify.py) the schedule
set, operation counts, errors and raw samples before writing
`expert-comparison.json`. The `submission` pair groups the same five shaders under
one wait. The `gate_fusion` pair compares recorded with fused work at one wait.
The final pairs compare `down-mix` with `fused` using the same reduction method. `median_speedup` divides the control median by
the candidate median, so a ratio above one favors the candidate. Check both
host p95 times as well. These use nearest rank on just 24 samples. A missing
timestamp facility gives `null` for `gpu_command_speedup`. A software replay
cannot produce a native comparison. The command leaves the selected engine
and driver configuration alone.

## What the numbers mean

Each replay uses 26,738,688 bytes of logical weights and coefficients. Up and gate
each have 512 rows of width 2,048 per expert. Down has 2,048 rows of width 512.
The [MLX affine format](https://ml-explore.github.io/mlx/build/html/python/_autosummary/mlx.core.quantize.html)
packs four unsigned bytes low-first per word. Each group of 64 weights has separate
BF16 scale and bias entries. The shader uses FP32 activations and arithmetic.

The CPU oracle expands bytes and accumulates in FP64. Two inputs and permutations
of the same eight experts exercise the recorded commands. Every run poisons scratch
first and checks every materialized stage. Relative L2 must stay at or below
`5e-5` and maximum absolute error divided by peak reference magnitude at or below
`2e-4`. The first two schedules must also produce identical final bits.

## Correctness results

On 2026-12-12, [job 115](../../../virtualization/jobs/115-eyelinux/run.sh)
passed all six schedules on both inputs in the offline ARM64 VM. The software
device reported Vulkan 1.4.354, subgroup width 4 and 64-bit timestamp queries.
Each cell gives the maximum error across the checked stages and replays.
The first three schedules had identical error metrics on each input.

| Schedule | Generated relative L2 | Generated peak ratio | Qwen4 oQ8e layer 0 relative L2 | Qwen4 oQ8e layer 0 peak ratio |
| --- | ---: | ---: | ---: | ---: |
| `separate`, `recorded`, `fused` | 1.141e-7 | 1.412e-7 | 1.329e-7 | 1.713e-7 |
| `down-mix` | 1.143e-7 | 1.120e-7 | 1.340e-7 | 1.119e-7 |
| `fused-subgroup` | 1.259e-7 | 1.889e-7 | 1.660e-7 | 2.439e-7 |
| `down-mix-subgroup` | 1.257e-7 | 1.709e-7 | 1.623e-7 | 2.439e-7 |

Both two-dispatch schedules preserved the poison in all three omitted
intermediates. Native M5 Max latency, power and token parity remain unmeasured.

## Native timing

Native `median_us` covers fence resets, submission and completion over 24 runs in
rotating order, excluding compilation, loading and validation. When the queue
supports [timestamp queries](https://docs.vulkan.org/samples/latest/samples/api/timestamp_queries/README.html),
a separate 12-run pass reports `gpu_command_median_us`. Each sample sums top-to-bottom
intervals per command buffer, excluding host gaps between submissions. Treat this as
an approximate device interval. The two passes are independent.

The working set can stay warm. Routing and mixture weights are deterministic test
inputs. The shared expert, attention, cache, embeddings and token selection are
outside this test. Use full decoder parity and energy measurements before deciding
whether to adopt a schedule. These microseconds cannot predict tokens per second.

### Admission check

The first JSON line gives the [storage descriptor limit](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceLimits.html)
and [maximum individual allocation](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceMaintenance3Properties.html)
in bytes. It also samples the selected coherent heap before allocating the replay
buffer. A missing [memory budget extension](https://docs.vulkan.org/refpages/latest/refpages/source/VkPhysicalDeviceMemoryBudgetPropertiesEXT.html)
produces null usage and budget values. A budget can change during execution.
Compare with [Aurora accounting](../../../tools/eyelinux-hardware/README.md) separately.

The software VM reported a 128 MiB storage range and 2 GiB allocation limit.
This block fits one binding. The entire 23 GB sparse table would exceed both.
Take the native device's values before choosing shard sizes. This Vulkan 1.1
path uses ordinary storage descriptors and no 64-bit indexing extension.
