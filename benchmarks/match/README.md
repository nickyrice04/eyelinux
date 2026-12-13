# Measure one change on the M5 Max

Start with [the native visit](../../native/boot/linux-agent-next.md), including the startup observations, pointer and listening checks. Use a healthy desktop on the internal panel and AC. Keep the original firmware, thermal daemon, display mode, governor and CPU limits. Stop on a login, display, fan, thermal or power issue. Follow the owner's command approval process. Nothing here needs administrator rights, networking, reinstallation or a restart.

The [Mac reference](../results/macos-2026-12-12-match/README.md) describes synthetic workloads, conditions, known differences and measurements. The [experiment queue](EXPERIMENTS.md) puts the short tests first. Comparing two versions **within Linux** is the main test. The Mac is a separate target. Store all raw data, code under test and intermediate results locally in ignored build directories. Review only original source and summarized, non-sensitive results for publication.

## Check the laptop

Use the ordinary desktop user from the root of a clean Eyelinux checkout. Inspect local changes first. Keep a separate clone or local patch if modifying the runner. Leave the legacy batch alone.

```bash
cd ~/eyelinux
git status --short
git rev-parse HEAD
python3 -I -B benchmarks/match/linux.py check
```

This checks the physical J716c, AC, 18 online cores, three frequency policies, the v10 thermal service and its fresh heartbeat, SMC temperature, both fans and system watts. Record observed policy limits, panel mode, refresh, brightness, ambient conditions, running applications by category, charging and whether the screen sleeps. Never record identifiers or app content. Allow the machine to cool below 65 °C. This check is necessary for native work. A guest or a different laptop can run only the offline tests.

## Build only from existing dependencies

```bash
cd ~/eyelinux
umask 077
bash benchmarks/match/check.sh && bash benchmarks/match/build.sh
```

The offline checks use Python 3, its standard library, Bash and a C compiler. The full build also needs the local Vulkan loader, headers and validated shaders, as detailed in [submit](submit/README.md). OpenGL is optional. If Vulkan development files are unavailable, use `bash benchmarks/match/build.sh --cpu-only` for the CPU, memory, disk, tools and idle tests. Use a fresh build directory when changing the toolchain. Leave unsupported cases explicitly unmeasured. Do not install, bind or download anything to satisfy a benchmark.

Run `python3 -I -B benchmarks/match/visit.py pilot v1` to see the schedule. No test runs until the owner approves the command containing `--run`. Each invocation covers only the named group and stops at the first failure. Use a fresh label and avoid concurrent benchmarks. The checkout lock does not cover a different clone or other applications.

```bash
cd ~/eyelinux
python3 -I -B benchmarks/match/visit.py pilot v1 --run
```

| Group | Plans in order | Decision |
| --- | --- | --- |
| `pilot` | idle, priorities, fixed | Start here. Leave the occupied desktop quiet. |
| `dispatch` | calibrate, submit, gaps, tiles | Needs the native Apple Vulkan path. Verify every stage before timing. |
| `experts` | experts | Run `bash benchmarks/match/experts/build.sh` first. See [the replay guide](experts/README.md). |
| `steady` | cpu, gpu, mixed | Reserve at least 90 minutes. Qualify the short tests first. |
| `cache` | prefix, fixture | Requires the b10280 shared build and pinned generated fixture. |
| `forks` | forks | Same dependencies. Rebuild this revision's prefix helper. It checks cancellation before timing 128 groups. |
| `tools` | tools | Short-lived, burst and persistent stateless Python workers. |
| `disk` | transactions, layout, storage | Temporary generated files on local SSD. Keep at least 4 GiB free. |
| `memory` | memory, peak | Anonymous working sets followed by brief bursts up to 18 workers. |
| `gl` | graphics | Verify the hardware renderer. No display surface. |
| `video-check` | fingerprint | Two short CPU encodes with source and decoded image checks. |
| `decoders` | decode, uhd | Only with VAAPI already available and approved. No presentation or driver changes. |
| `encoders` | encoding | Only with a working approved V4L2 encoder. Verify 1,440 frames, GOP, bitrate and SSIM per job. |

For example, after the pilot, the next short GPU block can run independently.

```bash
cd ~/eyelinux
python3 -I -B benchmarks/match/visit.py dispatch v1 --run
```

Each group writes `build/match/raw/LABEL-PLAN/comparison.json` and a Markdown comparison beside it. The video fingerprint instead writes equality flags for the source, bitstream, packet categories and decoded frames. The version, configuration, samples, decisions, errors and outputs remain private. Never concatenate aborted, patched, different-power-mode or differently configured runs. Keep a rejection count and reason. A missing result is unknown.

### Individual plans

Use this form to retry a failed plan **after** correcting the cause, repeat one control, or stop after a shorter comparison.

```bash
cd ~/eyelinux
python3 -I -B benchmarks/match/linux.py tiles drain1
python3 -I -B benchmarks/match/readout.py tiles build/match/raw/drain1
```

The single runner verifies the measurement boundaries. Use `readout.py` for the workload-specific checks, or add `--json` to that command for aggregate data. Run `series_report.py build/match/raw/v1-cpu` with Python for the per-minute record. Optional `--gpu-stats` belongs on a separate GPU run. Reading extra counters can disturb idle. Never pool timestamp-query runs with ordinary host timings.

## If the desktop misses deadlines

```bash
python3 -I -B benchmarks/match/phases.py build/match/raw/v1-gpu
python3 -I -B benchmarks/match/tiles_report.py build/match/raw/v1-tiles
```

The first report compares the ten periods with the fewest misses against the ten with the most. It omits this comparison when a tie crosses a cutoff. Inspect the wakeup, host-call and temperature distributions as independent clues. A delayed wake can include unfinished work from the previous tick. Percentiles from two different distributions do not add.

The second report uses a separate workload. It computes service time per tick by subtracting the actual wake delay from the response time. `long_service` counts completed ticks whose service alone exceeded the entire budget. `late_with_short_service` counts late completions with service inside the full budget. Their sum is `late`. Add `skipped` to count all missed opportunities. This decomposition cannot prove why the process woke late. Verify the result with a single, reversible change to the application.

## Repeating the cache and video checks

See [the shared prefix protocol](prefix/README.md) for the pinned header, command-line checks and existing shared library paths. Use the same local b10280 checkout and fixture as the previous visit if available. Set `LLAMA_ROOT`, `GGML_INCLUDE`, `LLAMA_LIB` and `GGML_LIB` as needed. Set `MATCH_GGUF` and `MATCH_LLAMA_BENCH` to absolute local paths. From the repository root, build the helper in its standard location.

```bash
bash benchmarks/match/prefix/build.sh
build/match/prefix/llama-prefix --check
python3 -I -B benchmarks/match/visit.py cache v1 --run
```

After the shared document control, run the four-sequence experiment separately.

```bash
python3 -I -B benchmarks/match/visit.py forks v1 --run
```

The fixture is 914,081,088 bytes of synthetic weights. Its hash is pinned. The four questions and output ID checks are deterministic. Timing starts after load and ends before teardown for the prefix jobs. If Linux produces consistent but different selections, keep them separate and investigate the first differing position. Never edit the expected digest to make a run pass.

Use `video-check` before any full encode. Keep FFmpeg and x264 versions, source image hashes, packet metadata, slice contents and decoded hashes distinct. The long Mac and Linux encoder digests have differed. See [video](video/README.md). A correct decoder check requires all 360 decoded frames in order on both local paths before the eight paced runs. A silent decode to a sink cannot establish visible smoothness.

## Guardrails and measurement scope

- A missing, stale, hot or out-of-order sample, loss of AC, a child error or timeout stops the plan. The cutoff is 85 °C at TCMb and the native Linux service must remain healthy. On Mac the thermal state must be nominal or fair. Do not raise these thresholds to finish a run.
- The controller starts new child process groups, closes them on ordinary interruption and never accepts an incomplete run as a reference. Generated scratch files normally clean up on exit. After a hard interruption inspect only the failed run directory for leftovers.
- Power is the instantaneous total-system PSTR reading. Integrate between adjacent monotonic timestamps with endpoint interpolation. Require a bracketed interval of at least six seconds and three observed changes. The counter may lag. Include the named tail only in the energy total. No subtraction of an estimated idle baseline. Other domains overlap and must never be summed.
- Scheduled ticks are compute deadlines at 120 Hz. A serviced tick finishing past its deadline is late. A tick already expired at wake is skipped. No presentation, cursor, input, compositor or photon timing is inferred. Each steady series covers 30 cycles with 45 seconds of scheduled work and about 15 seconds of recovery. Extra cooling extends wall time. The energy of the 30 one-minute cycles excludes that extra time.
- Report desktop, panel sleep and cap changes. Brightness fractions are controller readouts, not matched luminance. Mac cluster clocks are weighted by active residency. Linux cpufreq snapshots and ceilings have different meanings. Treat process start costs, compiler choices, screen state, package builds, file cache, QoS and thermal history as potential confounders.

See [the experiment queue](EXPERIMENTS.md) for paired controls and handback requirements.

## Optional battery visit

Run this only when the owner wants the comparison and can handle the charger. Complete the AC pilot first. All `visit.py` groups require AC. Use the same quiet desktop, internal panel and attached devices throughout. Review each command. Allow about seven minutes per source for the full crossover.

For comparisons with the [90-minute Mac discharge study](../results/macos-2026-12-13-battery/README.md), use the separate [one-minute periods](battery/README.md). Start with quiet and build. They cover two small builds per minute and include recovery. Check matched work and panel conditions before interpreting power.

**Check dimming and locking first.** The previous Linux session had a 90-second battery dimmer and a five-minute idle lock. Preserve both. If either will intervene, prefer independent periods on **both** sources. Start each from an awake desktop with the owner present. Each takes about 75 seconds on a cool system, including 25 seconds of settling. Use a new label for each command. For example, with the charger connected, start with these two.

```bash
python3 -I -B benchmarks/match/desktop.py ac quiet-a1 --single quiet
python3 -I -B benchmarks/match/desktop.py ac timer-a1 --single timer
```

Repeat in reverse order. For a longer check, add timer, quiet, quiet, timer. With owner approval and the charger disconnected, use `battery` in place of `ac` and fresh labels in the same order. Record the central 35-second `core_W` for each, plus brightness and panel power. A single period has no paired result. Compute each adjacent timer-minus-quiet difference separately, keeping the single-period design distinct. If the panel dims or the session locks, record the interruption and exclude that comparison. Never simulate input or suppress the lock.

**Full crossover** when the existing session will stay awake. With AC connected, leave the machine alone.

```bash
cd ~/eyelinux && python3 -I -B benchmarks/match/desktop.py ac desk-ac1
```

After a clean finish, ask the owner to disconnect **only the charger** and confirm battery power. Leave sound, brightness and the power profile alone. Skip the comparison if unplugging would remove a display, dock or network device. Keep at least 40% charge. Resolve any thermal, fan, power or display issue first.

```bash
cd ~/eyelinux && python3 -I -B benchmarks/match/desktop.py battery desk-battery1
```

Have the owner reconnect after completion or an abort. Confirm the original power source and settings. Keep the initial interval after reconnecting separate because charging can change consumption. Each completed folder in `build/match/raw` holds a checked `desktop.json`. Use `desktop.py report RUN_DIRECTORY` to recompute. Failed or interrupted runs are unusable. These measurements have a separate power-source check at every sample, a 75 °C stop and no heavy load. Unknown battery status, a missing panel reading, sleep or a source change invalidates the trial.

Compare the median of four adjacent timer-minus-quiet differences within each source, their spread, and the four quiet measurements. Inspect display and charging changes before comparing sources. The [Mac results](../results/macos-2026-12-12-match/SYSTEM.md) describe the conditions. This is a diagnostic of an awake desktop. Separate longer, matched work and sleep checks are needed for a battery-life estimate.
