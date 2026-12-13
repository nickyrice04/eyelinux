# CPU scheduling, memory, graphics and desktop power

## Scheduling a fixed amount of CPU work

Two questions give different energy conclusions. How long until the job and its recovery finish? How much does the laptop use over the same length of time if the person keeps using it? The Mac trials held power mode fixed and assigned priorities per worker. Linux nice levels have different semantics. Compare changes within Linux.

### Fixed time

Four eight-second periods per condition, 960 deadlines each. With one busy integer worker the [priority control](priorities.json) gave the following measurements. The third row adds foreground priority to the second. It leaves the integer worker in the background.

| Condition | Worker blocks/s | Work W | Response p99 ms | Late / skipped across 3,840 ticks |
| --- | ---: | ---: | ---: | ---: |
| Default | 41,942 | 30.78 | 4.02 | 0 / 0 |
| Background worker | 12,677 | 20.20 | 4.05 | 0 / 1 |
| Background worker and interactive foreground | 12,586 | 19.66 | 4.12 | 0 / 3 |

Lower watts came with around 70% less work in the same time. The handful of skips is too small to establish a difference.

### Fixed work

All 16 jobs produced the same checksum at 131,072 blocks. Four runs per class in a rotated order. The [full results](fixed.json) include milestones, thread time, minima and maxima. No other benchmark began during any 15-second window. This equal-duration analysis was added during collection, before examining the energy totals.

| Worker class | First 512 blocks ms | Finish s | J through finish + 6 s | J over 15 s |
| --- | ---: | ---: | ---: | ---: |
| Default | 20.35 | 3.135 | 219.91 | 329.25 |
| Utility | 21.99 | 3.133 | 221.15 | 335.40 |
| Interactive | 22.56 | 3.134 | 221.63 | 331.89 |
| Background | 44.69 | 10.434 | 324.33 | 295.66 |

Against default, background took an extra 7.27–7.50 seconds in the four matched rounds. System energy through each finish plus six seconds increased by 97–109 J. With the same 15 seconds observed in both conditions, the background choice saved 26–42 J, about 10% comparing the medians. The faster condition spent more time back at its ordinary desktop load. Include that time when the user will stay at the computer. A fixed-duration trace alone cannot predict battery life.

**Linux experiment.** Preserve the foreground response time. Try lower priority for a bounded, deferrable queue with a known service deadline. Compare the same jobs and ambient conditions, the number completed on time and energy across the same fixed horizon. In the previous Linux trial CPU pinning harmed foreground timing. Leave affinity and frequency policy unchanged. A failed 15-second bracket is unknown. Do not infer the missing energy from idle watts.


## Active state and recovery

The [30-period controls](SCHEDULING.md) leave the desktop open. The columns below describe the **entire machine** during the 45-second work interval of each period. Medians across 30 periods. The first percentage uses wall-clock changes in aggregate CPU tick counters. The following four use the time reported in active performance states for each six-core cluster and the GPU. The GPU can remain in an active state without saturating its execution units. Display and other processes contribute to activity even in the CPU case.

| Control | CPU busy | First performance cluster | Second performance cluster | Super cluster | GPU active | CPU W | GPU W | DRAM W |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Single worker | 10.37% | 10.8% | 2.8% | 20.3% | 55.6% | 10.25 | 2.39 | 1.91 |
| GPU chains | 8.73% | 0.3% | 19.2% | 9.1% | 90.6% | 1.40 | 3.06 | 1.69 |
| Both | 10.75% | 7.5% | 6.3% | 21.3% | 74.1% | 10.64 | 2.81 | 2.20 |

IOReport channel estimates overlap. Do not sum them, subtract them from PSTR to estimate an unknown device, or equate them to a single process. The [meter](../../match/meter.m) requires the expected number of cores and a known state table. The observed active-state tables on this Mac spanned 1,344–4,380 MHz on the two performance clusters, 1,308–4,608 MHz on the Super cluster and 338–1,620 MHz on the GPU. These bounds describe the table, with no recommendation to force a clock. Record the actual Linux limits and the thermal service’s decisions throughout the comparison.

### System watts around each work interval

The [phase analysis](../../match/phases.py) uses medians at the midpoints of five seconds before work, seconds 6 through 41 of work and seconds 8 through 12 of recovery. The three early recovery columns use individual half-second offsets across all 30 periods. Power is interpolated between one-second readings without time-shifting the meter.

| Control | Before | During | +0.5 s | +1.5 s | +3.5 s | Late recovery |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Single worker | 19.57 | 34.30 | 37.06 | 31.66 | 19.19 | 19.38 |
| GPU chains | 18.51 | 21.50 | 20.93 | 20.76 | 21.01 | 18.49 |
| Both | 19.42 | 36.51 | 37.52 | 27.81 | 19.27 | 19.43 |

The first post-job sample can exceed the median reading during work. Sampling delay, previous load and other activity are hard to disentangle. Preserve the recovery interval in paired measurements and consider the sensor cadence before attributing a joule change to a small kernel. No battery discharge trial is included.

## Cache and display geometry

The two processor tiers reported by this particular Mac have different private cache sizes. Six CPUs share each reported L2. Compare Linux's observed cache topology before choosing a tile size or worker count. The table does not establish thread placement during a test.

| Reported tier | CPUs | L1 instructions per CPU | L1 data per CPU | L2 per group | CPUs per L2 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 0 | 6 | 192 KiB | 128 KiB | 16 MiB | 6 |
| 1 | 12 | 128 KiB | 64 KiB | 8 MiB | 6 |

The internal panel reported 3,456 × 2,234 physical pixels and 1,728 × 1,117 logical points. Its selected mode and maximum callback rate were 120 Hz. Reported refresh intervals spanned 8.33–41.67 ms. One full four-byte surface contains about 30.9 MB of pixel data. Updating the whole surface 120 times per second would move about 3.71 GB/s for just one pass. This is geometry arithmetic. It excludes padding, extra surfaces, compression, damage tracking, composition and panel behavior. Test actual redraw area and visible pacing under native Hyprland before changing the compositor.

## Measurement correction

The older iLinux power monitor allocated only 512 channel and state slots. This could silently truncate the M5 Max report before later cores and the GPU. The corrected [collector](https://github.com/nickyrice04/ilinux/blob/90cb11da3e97940ad9f67d14d7c2c50d26dd92af/benchmarks/src/powermon.c) grows the table and stops on allocation failure. Its test output contained nonzero residency records for all 18 cores and the GPU. The campaign used the separate [matched meter](../../match/meter.m) with checks on the expected number of sources. Treat missing channels in older results as unknown.

## Tool startup can dominate small requests

The [stateless worker](../../match/dispatch.py) sorts 512 generated integers, computes summary values and checks a digest. A parent process verifies every byte of each reply. No shell, external tool, network, agent context or user file is involved. The experiment used CPython 3.15.2 in isolated mode. Six different policy orders, eight bursts of six requests per run and a requested 0.8-second rest between bursts gave 864 checked replies.

| Process lifetime | Launches per 48 | Total service ms | First of burst ms | Reply p50 ms | Reply p95 ms | Child CPU ms | System J |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| One request | 48 | 1,341.0 | 42.73 | 22.00 | 43.13 | 1,222 | 266.6 |
| Six requests | 8 | 349.0 | 42.51 | 0.055 | 43.09 | 314 | 231.9 |
| Entire test session | 1 | 39.5 | 0.32 | 0.134 | 0.343 | 36 | 226.8 |

[Table entries](tools.json) are medians across jobs. First of burst uses the median of the eight leading replies in each run. The **very first** reply took 25.0, 25.0 and 25.2 ms respectively. Keeping a worker alive amortizes the initial cost and offers little benefit for a single call. Total service includes process shutdown and excludes intentional gaps. Reply time stops before shutdown. Energy includes the gaps, final process exit and six-second recovery. The two longer-lived policies have overlapping energy ranges.

**Linux experiment.** Start with a pure, bounded operation inside a single trust boundary. Test a worker per burst or request group against the original implementation. Check request IDs, stale state, timeouts, exit and recovery. Keep sensitive operations and users isolated. Nothing here justifies reusing a privileged process or sharing agent history.

## Memory and worker count

Three 1 GiB arrays of doubles. Each worker initialized its own slice. One warmup followed by nine measured repetitions per operation. One point in every worker’s slice was checked after timing. [Reported bandwidth](memory.json) counts the requested bytes read and written by the loop. Cache traffic and controller bandwidth can differ. No affinity was set.

| Workers | Copy GB/s | Scale GB/s | Add GB/s | Triad GB/s |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 133.23 | 120.96 | 124.93 | 125.20 |
| 6 | 367.66 | 358.45 | 335.16 | 333.43 |
| 18 | 344.81 | 350.84 | 330.08 | 333.53 |

The median triad rate at six and 18 workers was essentially identical. The six-worker copy median was higher in this sweep. These are short jobs and one sweep per count. On Linux, repeat the worker-count sweep on the critical operation, then measure foreground response, including concurrent GPU work, before allocating all cores to a streaming loop.

Creating a 1 GiB anonymous map and writing one byte per 16 KiB page took about 33.6 ms equivalent at the median of seven runs. That corresponds to 31.98 GB/s of **address range touched**, about 1.95 million pages/s. Median unmap was 5.46 ms. This measures allocation and first touch, a different workload from copying a gigabyte of data.

### Serial dependencies

A shuffled ring of pointers spaced 128 bytes apart was traversed once, then timed three times per size. The best duration per dependent load is shown below. The full reference includes 22 sizes. This is a single-thread, warmed latency floor. It does not expose the parallelism available to independent memory operations.

| Working set | 128 KiB | 192 KiB | 1 MiB | 8 MiB | 16 MiB | 24 MiB | 64 MiB | 512 MiB |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Best ns per load | 0.67 | 2.43 | 4.24 | 10.58 | 42.94 | 90.82 | 104.80 | 112.96 |

Use these changes as candidate working-set sizes for testing tiled data. CPU placement, address translation and competition affect this curve. Avoid identifying precise cache boundaries from it alone.

## Offscreen OpenGL

Three passes per test, with the middle order reversed. The Apple renderer and the 2592 × 1458 target were fixed. Each process warmed one batch, then repeated the operation for about two seconds with a completion wait after each batch. All 15 processes passed the renderer and GL error checks.

| Operation | Median | Low to high |
| --- | ---: | ---: |
| Small draw calls with a uniform update | 2.102 million/s | 1.952–2.262 |
| Blended fill | 178.8 Gpixel/s | 177.9–180.9 |
| Fragment arithmetic, nominal | 10.37 TFLOP/s | 10.27–10.40 |
| Upload 2048 × 2048 RGBA8 and sample | 43.00 GB/s | 42.61–44.92 |
| Read back 2048 × 1458 RGBA8 | 11.28 GB/s | 11.20–11.31 |

The readback rate corresponds to about 1.06 ms per rectangle at this batch size. The upload and readback rectangles differ. This is a throughput estimate with synthetic pixels. A real readback can also wait for pending rendering. On native Linux, require a hardware renderer, audit any synchronous copies to the CPU and try keeping intermediates on the GPU. Validate image output and frame timing in the application before changing it. This test measures neither compositor latency nor scanout.

## What a private GPU copy costs

The [Metal baseline](../../src/gpubench.swift) ran each group three times with the middle pass reversed. The numbers below are medians of run summaries. The 1 GiB transfer, read and copy probes use GPU command-buffer time. A copy counts the bytes read and written. The transfer counts the payload once.

| Operation | Median | Run range |
| --- | ---: | ---: |
| Shared to private transfer | 4.84 ms/GiB | 4.81–5.01 |
| CPU fill of a shared buffer, one thread | 135.16 GB/s | 130.34–135.39 |
| GPU shared read | 555.91 GB/s | 512.31–567.13 |
| GPU private read | 563.04 GB/s | 546.96–564.04 |
| GPU shared copy | 445.21 GB/s | 444.14–482.54 |
| GPU private copy | 454.66 GB/s | 436.82–470.99 |

At the measured read rates, reading a full GiB took about 1.93 ms shared and 1.91 ms private. The ranges overlap. A one-time transfer can cost more than two complete reads. Test a mapped, directly visible allocation in Linux where supported. Keep buffer lifetime, CPU visibility, ordering and validation explicit. Compare the full operation including preparation and the first consumer. Check sustained reuse separately.

The host round trip to create, encode, submit and wait for a one-thread dispatch took **154.9 µs** at the median and **456.3 µs** at the median of the three p99 values. Each pass discarded the initial 100 of 2,000 calls. The [dependency-chain and expert tests](METAL.md) measure more realistic work.

### Dense arithmetic controls

Nominal TFLOP/s for square matrix multiplication, using 2n³ operations. The first two columns use MPSMatrixMultiplication command-buffer timing. The graph columns use wall time around MPSGraph execution after two warmups. A dash means unmeasured.

| Side | MPS FP32 | MPS FP16 | Graph FP32 | Graph FP16 | Graph BF16 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 2,048 | 13.09 | 58.56 | — | — | — |
| 4,096 | 13.08 | 56.70 | 12.05 | 41.93 | 45.20 |
| 8,192 | 13.01 | 51.74 | — | — | — |

The independent vector FMA loops gave nominal 13.17 TFLOP/s FP32 and 15.83 FP16. Dense kernels have different shapes, implementations and timing boundaries. This diagnostic checked command and rate output, with no end-to-end numerical oracle for these matrices. It cannot establish model correctness, physical memory traffic, use of a particular hardware unit or expected token throughput. Require the exact-output and finite-value tests in the [experiment queue](../../match/EXPERIMENTS.md) before advancing a real change.

## Brief CPU scaling

The [CPU reference](peak.json) contains five passes through 17 cases, reversing the order on even passes. No workers were pinned. The Mac build used Clang, `-O3 -mcpu=apple-m4`. The Linux build uses its local compiler with `-O3 -mcpu=native`. Save the exact compiler and instruction support with the results. A preliminary single-thread calibration targets 0.35 seconds in the timed loop. Aggregate rates span the first worker start through the last worker finish. These short jobs cannot support per-kernel power claims.

| Threads | Integer mix Gop/s | 256-square SGEMM GFLOP/s | FP32 NEON FMA GFLOP/s |
| ---: | ---: | ---: | ---: |
| 1 | 20.72 | 58.14 | 122.53 |
| 6 | 114.94 | 323.41 | 687.39 |
| 12 | 191.12 | 523.04 | 1,160.39 |
| 18 | 259.76 | 696.31 | 1,613.19 |

Going from six workers to 18 improved these rates by 2.15–2.35×. The streaming triad was already close to its best at six. On Linux, vary concurrency separately for arithmetic and data movement. Keep the same total work, then repeat under a foreground deadline.

The single-thread SME FP32 outer-product loop reached a nominal **2.154 TFLOP/s**. Use this as an instruction availability and throughput check. It exercises the accumulator with no corresponding full matrix load or result validation. Report missing compiler or runtime support explicitly. A dependent-add estimate gave 4.48 GHz assuming one-cycle latency. The branch-heavy sort gave 23.25 million elements/s. The two-thread pipe exchange took 4.08 µs round trip, and a loop of two million `getppid` calls averaged 92.8 ns per call at the median across five passes. The last result is specific to that API and implementation.

## Awake desktop and sampling overhead

The desktop remained occupied. The [selected reference](idle.json) is the final two-minute, one-second sampling window after the heavy work. The table preserves all four final windows in order. Each used the internal panel at a controller reading of 58.3%, with both fans at zero RPM and AC connected. The display power channel ranged from 2.51 to 2.59 W across the four medians.

| Interval ms | Average system W | Median W | CPU busy % | Time in sampler % | Power changes |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 16.23 | 15.72 | 6.10 | 0.83 | 121 |
| 250 | 16.65 | 16.03 | 6.39 | 3.17 | 120 |
| 250 | 16.92 | 16.13 | 6.38 | 3.30 | 121 |
| 1,000 | 18.27 | 17.45 | 8.10 | 0.87 | 121 |

Reading four times as often spent more elapsed time sampling and gave essentially the same number of changes in the power signal. The percentage is sampler time divided by elapsed time, with no claim about CPU utilization. Use the one-second interval for longer power measurements. The 250 ms interval is useful for observing short thermal changes. The changing CPU load and the difference between the two one-second controls limit what we can infer about the energy cost of the meter.

An earlier AC desktop control at a different brightness and fan state averaged 19.49 W, with a median of 18.84 W. The prior Linux desktop median was 15.585 W with chat applications open. Application state, power profile, actual panel luminance and background load differed. The Mac medians themselves span several watts. Do not rank the operating systems using these runs.

## What changed on battery

The [separate power comparison](../../match/desktop.py) recorded 410 samples on AC and 410 on battery. AC was restored and detected after the test. The charger was the only deliberate change. The internal panel stayed awake, with the brightness control left to macOS. The mode reading changed from 2 to 0. The backlight channel fell from 2.61 to 1.75 W during quiet periods. The display controller moved from 58.3% to 48.3%. These readings are fractions, with no matched luminance claim.

After at least 25 seconds of settling, four quiet (Q) and four timer (T) periods ran in Q T T Q T Q Q T order. Each lasted 45 seconds. The timer runs used an absolute 120 Hz deadline and a small verified CPU checksum on each serviced tick, with no additional worker, drawing, GPU chain or synthetic input. Both conditions used the same one-second meter. The per-period mean of the system power signal uses seconds 7–42 to leave room for transients. The table keeps **every** period in order.

| Source | Q1 W | T2 W | T3 W | Q4 W | T5 W | Q6 W | Q7 W | T8 W |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| AC | 18.15 | 18.18 | 18.26 | 18.32 | 18.38 | 18.48 | 18.46 | 17.82 |
| Battery | 16.03 | 16.06 | 16.16 | 28.01 | 20.24 | 16.71 | 16.42 | 16.47 |

| Source | Quiet median W | Timer median W | Paired timer minus quiet W | Pair range W | Skipped / 21,600 | Median response p99 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| AC | 18.39 | 18.22 | −0.08 | −0.64 to +0.03 | 1 | 4.03 |
| Battery | 16.56 | 16.32 | +0.04 | −11.85 to +3.53 | 2 | 2.06 |

No serviced tick was late. Pairwise differences use adjacent windows and preserve order. The quiet and timer medians are calculated independently. A transient in the fourth battery window raised CPU-domain power to 8.37 W from about 0.95 W in the first three windows. The fifth window also showed elevated activity. Its cause is unknown. No application content was inspected. Both observations remain in the results. The data do not resolve an energy benefit or penalty for this timer.

The battery gauge still displayed 100% at the end. The current estimate initially stayed at zero and later remained elevated into recovery. A short high-charge percentage measurement cannot estimate hours of use. The system power figures describe this occupied laptop and include the effects of the automatic settings. They do not isolate a charger effect or represent power at a wall outlet. For Linux, match panel output and desktop activity before testing a change. Use the [short variant](../../match/README.md#optional-battery-visit) where existing dimming or locking would interfere, and plan a longer unplugged workload only after confirming an improvement in repeated controls.
