# Qwen4 routed experts on Linux Vulkan

This experiment replays the routed part of one [Qwen4 feed-forward block](../qwen4/network.py)
for one token. The question is how much time a Linux backend can save by keeping
intermediates on the GPU and submitting the whole sequence once.

| Schedule | Dispatches | Host waits | Change being tested |
| --- | ---: | ---: | --- |
| `separate` | 5 | 5 | Up, gate, SiLU product, down, weighted sum |
| `recorded` | 5 | 1 | Same shaders recorded together |
| `fused` | 3 | 1 | Read activations once for up and gate, write only their activated product |
| `fused-subgroup` | 3 | 1 | Reduce dot products with subgroup arithmetic and one workgroup barrier |

Every schedule uses a single coherent mapped buffer, preferring device-local memory.
The [compute barriers](https://docs.vulkan.org/guide/latest/synchronization_examples.html)
keep intermediates visible across dispatches. The last variant requires
[compute subgroup arithmetic](https://docs.vulkan.org/guide/latest/subgroups.html)
and handles the implementation's subgroup width dynamically. No driver settings change.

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

In the offline ARM64 VM on 2026-12-12, all four schedules passed with Mesa
`vulkan-swrast` 26.2.4, subgroup width 4 and 64-bit timestamp queries. Maximum
errors across all checked stages and schedules were as follows.

| Input | Relative L2 | Peak error ratio |
| --- | ---: | ---: |
| Synthetic | 1.259e-7 | 1.889e-7 |
| Qwen4-35B-A3B-oQ8e-mtp layer zero | 1.660e-7 | 2.439e-7 |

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
