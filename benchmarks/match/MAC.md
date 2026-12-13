# Reproducing the M5 Max controls

Run the [shared protocol](README.md) from this repository as an ordinary user with the internal panel, AC, the chosen macOS power mode and no unrelated intensive work. Use the existing quiet lock when sharing the laptop with other tests. Each run gets a private folder. The controller leaves the power profile, screen settings, system libraries and device configuration alone. The display-link test requests callbacks on its own run loop only.

## Native build

Use the installed Apple toolchain, Python 3 and the existing project dependencies. All commands below require prior approval for the corresponding inputs. No third-party source, model, instrumented binary or transfer bundle is in this checkout.

```bash
umask 077
b=benchmarks/match
o="$PWD/build/match"
mkdir -p "$o/tmp"
export TMPDIR="$o/tmp" CLANG_MODULE_CACHE_PATH="$o/clang-cache"
caffeinate -i bash "$b/check.sh"
caffeinate -i bash "$b/build.sh"
caffeinate -i bash "$b/experts/build.sh"
caffeinate -i python3 -I -B benchmarks/eyelinux/qwen4/gather/build.py "$o/gather"
```

The optional [prefix build](prefix/README.md) needs the installed b10280 llama.cpp and GGML libraries. The Mac plan uses `build/eyelinux/fixture.gguf`. The fixture-only throughput plan requires `llama-bench` in the search path. Confirm the fixture size and SHA-256 before either. The paired Metal profiling build remains private. See the [summarized measurements](../results/macos-2026-12-12-match/METAL.md) for its scope.

For synthetic codec tests use a previously verified private runtime at `build/match/video/bin/ffmpeg`. The optional [build recipe](video/build.sh) accepts the pinned release source and the pinned static x264 library already present under `build/match/video`. Do not install either system-wide. The media controls use no personal content, microphone, display window, speaker or network input.

## Run a single plan

The default controller deadline is one hour. Use a fresh, simple run name and a separate terminal for watching the log. Keep the workload fixed. Avoid builds, guests and competing benchmarks during measurement. Record the monitoring and desktop activity. Stop on higher thermal state, missing data or any output discrepancy. The Linux and Mac controllers have different sensors. Neither requires administrator access.

```bash
caffeinate -i python3 -I -B "$b/mac.py" idle ac01 --interval-ms 1000
python3 -I -B "$b/readout.py" idle "$o/raw/ac01" --json
```

The general analysis entry point is `windows.py`. Use `readout.py PLAN RUN_DIRECTORY --json` for checked, matched plans. The run folder argument must point to one finished plan with intact outputs. It rejects incomplete measurements. Preserve the raw time series privately for investigation.

| Interval | Selected matched plans |
| --- | --- |
| 1 s | idle, cpu, gpu, mixed |
| 500 ms | calibrate, priorities, tiles, gaps, experts, tools, storage, transactions |
| 250 ms | prefix, fixture, forks, submit, fixed, layout, peak, memory, graphics, decode, uhd, encoding |

Use `series_report.py` and `phases.py` on each of the three work series. Run `tiles_report.py` for every stage and deadline. The Mac-only `display` plan accepts no input. `display_report.py` reports the middle ten seconds of each 12-second run, comparing actual callback intervals, CPU completion and target timestamps. Callbacks may arrive at a lower frequency than requested. The test draws no content. A display link that cannot start in the local session is an unavailable measurement.

## Trained model controls

Use the previously verified [Qwen4 environment](../eyelinux/qwen4/README.md) and checkpoint. Set `MLX_PYTHON` to the absolute path of the trusted Python executable with MLX. Set `QWEN4_MODEL` only to point to that local, verified oQ8e model directory. The runner never downloads weights or runs code shipped with a model.

| Plan | Workload and verification |
| --- | --- |
| `locality` | First observed page residency, two mapping orders and 12 repeats checked against positional reads. Use `locality_report.py`. |
| `sparse` | 32 fresh generated prompts and 96 full MLX passes. Compare one ordinary reader and one, four or eight readers with random advice. Use `sparse_report.py`. |
| `inventories` | Same reader experiment on 32 generated English lookup questions with exact answers. Check answer and stop counts separately from byte equality using `sparse_report.py`. |
| `answers` | Test the opt-in reader and submission interval independently and together on the original 20 cases. Check 160 whole-input evaluations and a separate command-line run with `eval_readers.py --report RUN_DIRECTORY`. |
| `resume` | Keep one decoder loaded. Repeat a scored one-token answer and stop in 32 pairs after 0, 250, 1,000 and 5,000 ms pauses. Inspect the actual gaps, paired first-token delays and process reads with `resume.py --report RUN_DIRECTORY`. |
| `trained_experts` | Real weight slices through an anonymous pipe in the one-block model. Use `experts/report.py RUN_DIRECTORY --source oq8e`. |
| `trained` | Three initial rotations through one, two and four simultaneous questions. |
| `grouped` | Adds a first-answer path with one then three questions, eight balanced blocks. Use `branch_report.py`. |
| `isolation` | Two similar documents, wrong-prefix attempts and cancellations. Check the final counts and next answers. |
| `stride` | Six ways to schedule asynchronous evaluation, six balanced rounds on 128 input positions and 64 greedy outputs. Use `stride_report.py`. |

Build the optional reader with the same interpreter used for MLX. The directory is distinct from the system Python build that `locality` uses.

```bash
g=benchmarks/eyelinux/qwen4/gather
"$MLX_PYTHON" -I -B "$g/build.py" "$o/gather-mlx"
"$MLX_PYTHON" -I -B "$g/bench.py" "$o/gather-mlx" --readers 8 --reps 5
```

The sparse test assigns the first exposure of each generated prompt to a single method. It rotates the four methods in each block and reverses the first four blocks in the second half. A second pass repeats the same method. The last pass uses the ordinary single reader. All three must produce identical IDs and identical affine rows, also checked against independent positional reads. Only gathers of at least 256 rows can use multiple readers. The request logs contain no tokens. Cache state is observed without eviction. Interpret the comparison across prompts separately from the within-prompt repeat cost.

Use the same 250 ms sampler and temperature limit for the large model plans. Between scored trials the scattered input test rests ten seconds. Three 311-position document evaluations require 20 seconds of recovery after an earlier ten-second interval reached the thermal cutoff. The eight-block grouped test uses 23 seconds between batches. The shorter three-block historical control used 16. Record a rejected run and an already warm cache on any retry.

The answer replay compares four configurations on the existing 20 questions, then repeats them in reverse order. The stock path uses ordinary Python mapping and a submission interval of four. The reader path combines random advice with eight native readers. The layer path changes only the interval to one. The fourth combines the changes. This test touches both row mappings before each block and scores whole prompts with no split. It checks the prior text digests, answer length, objective scores and exact agreement of generated IDs including stops. The separate CLI uses the combined path with two seconds of recovery before every task.

All language tests use generated data and explicit checks. An exact result on this fixture does not prove equivalence for arbitrary prompts. Each cache belongs to one process, one model and one request group. No actual user requests, chats or account sessions enter the experiment.

## System controls

- The CPU, memory and file tools use Apple Clang with `-O3 -mcpu=apple-m4` on this Mac. The Linux build uses `-O3 -mcpu=native`. Record compiler versions and the available instructions. The scheduled service program uses the platform compiler's default target with `-O3`.
- In `priorities`, default leaves both threads alone. Background lowers the integer worker's priority. The Mac interactive condition keeps that worker in the background and also requests user-interactive QoS for the foreground timer. Compare the latter two to isolate the foreground request. The separate `foreground` test has no integer worker.
- For `fixed`, count whole-machine energy through completion plus six seconds. Also integrate the same 15 seconds from each work start to include the idle time available after early completion. Omit the latter for every class if any job exceeds 12 seconds, crosses the next launch, lacks bracketing telemetry or has a flat power reading. This extra comparison uses the existing traces and leaves the work schedule unchanged.
- `meter.m` uses read-only SMC keys and IOReport state deltas. It fails closed on unavailable required sensors. Cluster estimates require six known cores per CPU cluster or one GPU counter. Missing energy channels are left unavailable. Do not treat an absent channel as zero.
- `fixed` measures the same validated integer work under the calling process's default priority and named classes. The Mac class is scoped to the worker. Linux lowers priority only on the background worker. [Apple QoS](https://developer.apple.com/library/archive/documentation/Performance/Conceptual/EnergyGuide-iOS/PrioritizeWorkWithQoS.html) and Linux nice values provide different controls.
- `metal` uses the existing Apple-only compute and memory probes. `graphics` uses the portable OpenGL tests on an Apple hardware renderer. A different API or library implementation can change the amount of work. Always keep the API with the result.
- Use `encodecheck` for the short frame-type and quality check before `encoding`. The Mac encode-quality comparison applies the same process-local background class to both encoders. Reference x264, utility and background runs are separate policies with a seven-second tail. Never combine them after an interrupted attempt.

Keep all binaries, original traces and profiler outputs local. Share only reviewed aggregates and reproducible original test source.

## Optional battery visit

The [longer protocol](battery/README.md) measures seven fixed-duration phases. Its [December 13 report](../results/macos-2026-12-13-battery/README.md) includes checks on work completion and a comparison with earlier AC measurements. Keep that run separate from the short crossover below.

Use the two [desktop commands](README.md#optional-battery-visit) from the Mac checkout, with `caffeinate -di` immediately before `python3` for both runs to hold off idle display and system sleep for the duration only. Build the current meter first. Keep connected equipment unchanged and have the owner handle the charger. Treat brightness and power-mode changes as possible causes of a difference. Voltage and current readings are optional diagnostics. Their product can lag. The primary comparison uses the system power signal.
