# Packing Qwen4 n-gram rows on the CPU

The optional C extension replaces the inner loop of [Lexicon.gather](../checkpoint.py).
It accepts the same list of global row IDs and returns three bytearrays in the same order.
On the M5 Max, a repeated 128-token lookup saved **0.80 ms** and one generated token saved
about **7 µs**. [Full inference](../../../results/macos-2026-12-11-eyelinux/qwen4/README.md)
on this Mac moved from 45.35 to 45.61 tokens/s for one lane and from 171.71 to
172.90 aggregate tokens/s for four. Changes under 1% in these trials do not establish
a repeatable improvement in generation. The extension stays opt-in.

## What the Mac does

**Confirmed by static analysis on macOS 26.6.2, build 25G83.** The arm64e slice of
`/usr/bin/cmp` has a file mapping helper at image offset `0x11f4`. It pairs a file mapping
with sequential-access advice. LLVM places the mapping and advice calls at `0x1230` and
`0x1248`. I checked the advice argument against the installed SDK's `sys/mman.h`.
[REA](https://github.com/morluto/rea) 6.4.0 inspected the Mach-O metadata. Its socket
bridge could not run inside the sandbox, so the local Ghidra 12.1.4 provider decompiled
the helper directly. LLVM independently confirmed the call sites. The findings describe
one utility's file access, with no inference about system-wide policy or MLX internals.
All binary copies and analysis output stay private.

**Hypothesis tested.** The same idea of telling the OS the expected access pattern
suggests [random-access advice](https://man7.org/linux/man-pages/man2/madvise.2.html)
for hashed n-grams. The control uses ordinary read-only mappings. The experiment
advises only those mappings in the benchmark process. The first 128-token control
lookup took 8.947 ms with default advice and 9.096 ms with random advice, with zero
major faults recorded in both series. There is no demonstrated gain here. The normal
decoder keeps default advice. Neither condition establishes storage performance on
a cold system.

**Change retained.** The original Python path repeatedly locates the shard, slices three
buffers and extends three outputs for every row. The extension uses
[CPython buffer views](https://docs.python.org/3/c-api/buffer.html) to validate the
read-only spans once and keep their owners alive. It allocates the three exact-sized
outputs and copies each selected row directly into its slot. No sorting, worker pool,
page locking or extra table copy. It validates integer bounds, preserves duplicates,
and releases the views before the maps close. The public C implementation is original.

## Local Mac results

**Measured on 11 December 2026.** M5 Max, 128 GB, AC, `pmset` AC mode value 2,
macOS 26.6.2, CPython 3.12.13, Apple clang 21.0.0 with `-O3`.
The [per-process results](macos-2026-12-11.csv) cover four fresh processes per
condition in default, random, random, default order twice for each shape. Each first
access used Python. Both paths then saw the same hot rows for 30 alternating pairs.
The table shows medians of process medians under default advice.

| Lanes × tokens | Logical rows | Python µs | C µs | Saved µs |
|---|---:|---:|---:|---:|
| 1 × 1 | 16 | 6.844 | 0.188 | 6.657 |
| 1 × 128 | 2,048 | 818.77 | 18.57 | 800.20 |
| 4 × 128 | 8,192 | 7,299.24 | 202.64 | 7,096.60 |

Every paired result matched byte for byte. Each row contains 128 packed weight bytes
and two eight-byte parameter fields. Initial binding cost about 14–18 µs per model
across these shapes. Very short timings include timer and function-call overhead.
The real decoder integration also matched the single-lane 128-token digest.
Page cache was neither flushed nor pinned. Independent generated tokens will usually
touch new rows. Repeated rows here isolate packing cost.

## Linux ARM64 guest

**Measured in [job 115](../../../../virtualization/jobs/115-eyelinux/run.sh)**, kernel
`7.1.6-vzrun2`, Python 3.14.8. Each test used 128 tokens, one lane, default advice,
five alternating pairs. Each output digest matched the Mac for the same data.

| Table | First Python lookup ms | Subsequent Python median µs | Subsequent C median µs |
|---|---:|---:|---:|
| Small generated fixture | 0.782 | 734.208 | 11.625 |
| Pinned oQ8e, read-only virtiofs share | 229.956 | 1,037.916 | 34.166 |

The real table's first lookup incurred 5,748 guest major faults. A warm copy loop
cannot eliminate the cost of acquiring pages. This guest result establishes that
the extension works on Linux ARM64. Native v10 storage, energy and generation
speed remain unmeasured.

## Build and verify

From the checkout root, use the same CPython and headers for the build and trial.
Set `MLX_PYTHON` to the interpreter you plan to use for inference if it differs from `python3`.
Run as a normal user in a private directory outside any checkpoint. No installation,
model download or administrative access is required.

```sh
q=benchmarks/eyelinux/qwen4
py="${MLX_PYTHON:-python3}"
mkdir -p build
g=$(mktemp -d build/eyelinux-gather.XXXXXXXX)
"$py" -I -B "$q/gather/build.py" "$g"
"$py" -I -B "$q/gather/bench.py" "$g" --reps 5
```

The default uses a small generated table. Each invocation checks first and last
rows, a shard boundary, repeated rows, empty input, malformed layouts, writable
buffers, invalid indices and parameter overflow. Missing headers or a failed check
stop the trial. Use the original Python path if the extension cannot be built.

With the local, verified [oQ8e checkpoint](../oq8.json), set `MODEL` to its directory.
The generator and logical row count match [lexbench](../lexbench.py). The hint test
is optional and applies only to file-backed mappings.

```sh
for hint in default random random default default random random default
do
    "$py" -I -B "$q/gather/bench.py" "$g" --model "$MODEL" --batch 1 --tokens 128 --reps 30 --hint "$hint"
done
```

Change the batch to 4 or token count to 1 for the other shapes. Compare hashes
across processes only when inputs match. For full inference, pass
`--native-gather "$g"` to [run.py](../run.py) with the same interpreter and
ordinary mmap mode. Omitting the flag restores the Python implementation.
The adapter also accepts the explicit RAM mode. It cannot borrow buffers from
the pread backend. Rebuild the extension after changing Python versions.

## Bounded readers for sparse prefills

The experimental `parallel(handle, ids, readers)` path accepts 1–8 readers including the caller. It validates every ID before starting, keeps the table bound, fills disjoint slices in request order and waits for all workers before exposing any output. The normal decoder still uses the serial path. The [first-token experiment](../../../match/MAC.md) uses reader groups only on large gathers.

To check the extension offline on generated data, run the following from the repository root with a trusted local C compiler and CPython headers.

```bash
g=benchmarks/eyelinux/qwen4/gather
d="$PWD/build/match/gather"
python3 -I -B "$g/build.py" "$d"
python3 -I -B "$g/bench.py" "$d" --readers 1 --reps 5
python3 -I -B "$g/bench.py" "$d" --readers 8 --reps 5
```

Both invocations check shard edges, duplicates, empty batches, an uneven final slice and invalid arguments. They time repeated rows after the Python baseline has read the data. Extra workers can cost more than a single hot copy. Keep this control separate from the first-use measurement.

The optional integration is available on the ordinary decoder command. First select the same trusted interpreter and checkpoint as in [the Qwen4 instructions](../README.md). The build directory must match that interpreter. Keep the application closed to concurrent tests.

```bash
q=benchmarks/eyelinux/qwen4
d="$PWD/build/match/gather-local"
py="${MLX_PYTHON:-python3}"
m="${QWEN4_MODEL:-build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp}"
"$py" -I -B "$q/gather/build.py" "$d"
"$py" -I -B "$q/gather/bench.py" "$d" --readers 8 --reps 5
"$py" -I -B "$q/run.py" "$m" --quality --quality-rest 2 --lexical random --native-gather "$d" --prefill-readers 8
```

The interval between submissions remains four layers in this example. Test changing it independently. The control omits the reader and mapping options. Start a fresh process for each policy. No service, shell profile, model file or system memory policy is changed.
