# Matched prefix reuse on Metal and Vulkan

One process compares four synthetic questions on the same Apple GPU under each OS. The previous Linux record preserved the shape and fixture digest. Its original input IDs and all runtime options were unavailable. **Run this protocol on both systems before making a cross-OS claim.** Its seeded token stream is new. The generated weights cannot tell us whether a trained model answers well, or how Qwen's hybrid caches behave.

| Mode | First question | Each of three follow-ups | Prefill positions per group |
| --- | --- | --- | ---: |
| `whole` | 1,079 together | Clear and recompute 1,079 | 4,316 |
| `split` | 1,050 then 29 | Clear and recompute both parts | 4,316 |
| `reuse` | 1,050 then 29 | Keep 1,050 and compute only 29 | 1,166 |

Every group begins with an empty logical KV cache. Each question takes five greedy selections. The first comes from the prompt logits. Four more decode calls feed the first four selections back to the model. The controller checks positions, removes [1,050, end) before a hit and compares all 20 selections with a full recomputation. The Python report also requires identical digests across operating systems. It rejects skipped, truncated, malformed, duplicated or mismatched jobs. No generated text, token IDs or personal prompts are emitted.

## Build and regenerate

Run from the repository root on the native target. Use a trusted existing shared build of llama.cpp b10280 at commit `61881b1f7`, matching GGML libraries, Python 3, and a C++17 compiler. The Linux build needs OpenSSL's libcrypto development headers. The default roots are Homebrew on Apple Silicon and `/usr` on Linux. A Linux source checkout with shared artifacts in `build/bin` can use these overrides.

```bash
export LLAMA_ROOT=/path/to/llama.cpp
export GGML_INCLUDE="$LLAMA_ROOT/ggml/include"
export LLAMA_LIB="$LLAMA_ROOT/build/bin"
export GGML_LIB="$LLAMA_LIB"
```

Use `GGML_ROOT` for a separate installed prefix. The build pins the public header hash and links `libllama-common`, `libllama`, `libggml` and `libggml-base`. The executable verifies the runtime build number and commit. If a source archive or shallow checkout reports a different build ID, use the verified b10280 build with intact build metadata. Do not relabel a mismatched binary.

The commands below write only to an ignored directory. Choose a new output directory each time. A preexisting generated fixture with the exact SHA-256 below works too.

```bash
set -eu
umask 077
mkdir -p build/match
b=benchmarks/match/prefix
out=$(mktemp -d build/match/prefix.XXXXXXXX)
bash "$b/build.sh" "$out/llama-prefix"
python3 -I -B "$b/test_prefix.py"
"$out/llama-prefix" --check
python3 -I -B tools/synth_gguf.py --preset llama3.2-1b --quant q4_0 --out "$out/fixture.gguf"
"$out/llama-prefix" "$out/fixture.gguf" --smoke
python3 -I -B "$b/gate_smoke.py" "$out/llama-prefix" "$out/fixture.gguf" "$out/gate-smoke.jsonl"
```

The no-GPU `--check` verifies the runtime ID and the deterministic input digest. CPU-only tests independently regenerate all positions and exercise result validation. `--smoke` loads the exact 914,081,088-byte fixture, requires the Apple GPU and 17/17 layers offloaded, and runs one full group of each mode. It reports a digest after all three agree. `gate_smoke.py` checks the controller handshake and enforces the pinned Metal output digest. Both are preflight checks. Exclude them from measured runs.

| SHA-256 target | Digest |
| --- | --- |
| Generated file | `6e1c1553d0709e2c3f06513b3d32e2d18fbba812a0d6f884e03acfabaebb14b6` |
| Four expanded prompts | `4a8524276e11731ec6fff49f7b6f3fd12c8579727ae969ddca6e932567574ae0` |
| 20 reference selections | `852b2797b990ddac66efe8fe592a1dea3213cde8d77be666bed140ebeaa2effc` |

Start the shared prefix with BOS. Advance xorshift32 with shifts 13, 17 and 5 from `0x45594531`, mapping into [259, 128256) by modulo and rejecting repeats. Draw the remaining 1,049 shared positions followed by four disjoint suffixes of length 29. Hash 32-bit little-endian IDs in question-major order. The same group repeats without inter-group KV hits. Greedy ties resolve to the lower ID. All logits must be finite. No early stop on special tokens.

## Measure latency

The program fixes context and batch at 2,048, microbatch at 512, six threads, one sequence, 99 requested GPU layers and F16 KV. It enables KQV offload, disables Flash Attention and memory maps the model. Keep the machine and power mode, display brightness, refresh rate, charger, background activity, thermal state and build provenance in a separate run record. Submit only runs with matched external conditions to the same report. The report cannot infer those conditions.

```bash
"$out/llama-prefix" "$out/fixture.gguf" all 1 > "$out/latency.jsonl"
python3 -I -B "$b/report.py" "$out/latency.jsonl"
```

One process warms up in the same whole, split, reuse order for every job. The timed `all` mode also follows that order. Use `all 1` for a functional check or a quick first comparison. To control drift, prefer single-mode runs in balanced order with a separate fresh file per invocation. Pass 1–8 groups per mode. The cap limits job size. There is no built-in thermal sensor. On Linux use the existing external temperature guard, start below 57 °C and abort at 85 °C. Recover below the start threshold between jobs and never disable a system protection. Keep aborted results out of reported medians. Record limits or missing telemetry on each OS.

Timing starts before clearing or trimming KV. First-token latency includes constructing the batch, evaluating the prompt, synchronizing and scanning all logits on the CPU. Total question time includes the remaining four decode calls and the final position check. Group timing spans all four questions. Job wall time includes the flushed start marker and ID comparisons. Per-group hashes and JSON serialization occur after the end marker. Initialization, fixture hashing, warm-up, gating waits, cooldown and teardown are excluded. Offloading all layers does not measure GPU-only time.

Use `python3 -I -B "$b/report.py" FILE1.jsonl FILE2.jsonl ...` for one complete stdout file per process. The report keeps single-mode and serial schedules, group counts, backend and GGML versions separate. It calculates pooled medians, per-question timing, per-job group medians and job wall times in input order. The first-token follow-up median pools questions 2–4. The after-first figure divides each question's remaining time by four before taking the median. Compare independent jobs for uncertainty. Repetitions within a job share the same warm-up and thermal state.

## Coordinate an energy meter

Run one mode at a time. For example, launch the following from a controller with piped stdin and stdout.

```bash
"$out/llama-prefix" "$out/fixture.gguf" whole 8 --gate
```

1. Read the flushed `ready` record. Check its digests and metadata. Allow the warm-up load to subside. Start collecting baseline samples.
2. Once the meter is ready, send `go\n` and flush stdin. Read `start` and `end` markers. Both contain nanoseconds from the process's `CLOCK_MONOTONIC`. Use the same clock in the controller or establish its offset. Record sampling intervals and uncertainty.
3. Drain the group rows while recording the tail. Send `done\n` and flush after the desired tail so the model remains resident until then. Require `complete`, 160 checked timed IDs for eight groups, and zero process exit status. Bound the operation with a timeout and interrupt it if the thermal guard trips.
4. For a matched power trial, alternate whole, reuse, reuse, whole with eight groups per job and six seconds of tail. Integrate on the same meter boundary and divide total job-plus-tail joules by eight. Keep idle-subtracted and device-only estimates separate from whole-system energy. State the sensor, resolution, sample interval, clock mapping, baseline and any differences between machines or operating systems.

The helper in [gate_smoke.py](gate_smoke.py) shows how to exchange markers without an energy meter. Standard output is JSONL. Keep stderr separate and retain private traces only in ignored local storage. The test cannot authorize deployment or validate cancellation, isolation across different users, prefix invalidation after model or template changes, or trained-model quality. If digests diverge, retain the mismatched metadata locally and investigate correctness before comparing speed.

## Four known requests arriving together

The separate `forks` plan uses the same b10280 library, device checks, input digest, generated weights, token positions and 20 required greedy selections. Rebuild `llama-prefix` from this revision before running. Keep the original three-policy reference separate. The four-sequence test explicitly enables unified KV storage with four sequence IDs in 2,048 positions. Each independent group clears the context, verifies the entire common token span, processes it once and shares only that prefix. Suffixes and generated tokens retain independent sequence IDs. No user input, dynamic prompts, stop prediction or other requests.

| Policy | Request widths | Intended choice |
| --- | --- | --- |
| `serial` | 1, 1, 1, 1 | First answer as soon as possible |
| `pairs` | 2, 2 | Two answers per group |
| `four` | 4 | All four at once |
| `lead` | 1, 3 | First answer alone, then the remaining three |

**Preflight.** Compare fresh whole prompts against every schedule in each new process. In the first process, cancel each sequence after 0, 1, 3 and 5 greedy selections. Drain before removing that sequence. Finish all siblings, reuse the freed ID from exactly the first 1,050 positions, then verify all 20 IDs. Also reject a one-token change at the last shared position and check recovery. This tests logical cancellation between completed steps. Interrupting an in-flight kernel, arbitrary lengths, concurrent sessions and application routing are outside this proof.

**Timing.** Run four balanced blocks of four jobs. Each job times eight independent groups with the leading question rotated twice through all four choices. This yields 128 timed groups and 2,560 selected IDs. All requests are assumed ready when the group starts. Record delivery at the batch boundary after all selected logits are checked. Measure time from that common start to the first token, first completed answer, average completed answer and completion of the group. Use the median of four job medians. System joules per group divide a complete timed job plus six seconds by eight. A first answer that arrives later matters even when all four finish faster.

Run through `visit.py forks LABEL --run` after the [shared checks](../README.md). If outputs, sequence boundaries or cancellation checks fail on Vulkan, reject the timing and keep the unmodified control. Do not lower the output requirement. This is an experiment on fixed, generated prompts. The trained 35B path has a different model, cache layout and implementation.
