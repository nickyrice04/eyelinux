# Where the 8.33 ms goes

**Measured on the [Mac reference](README.md).** The next Linux experiment should keep track of work done, timer wakeups, command generation, submissions, time spent waiting and completed responses. Saving time in one of these places can move the delay elsewhere. Start with the [dispatch group](../../match/README.md), then test the [routed expert block](../../match/experts/README.md) and [real application behavior](METAL.md).

## One dependency chain

Five integer dispatches. Each stage consumes two words per output. All schedules keep the same dependencies, computation, intermediate storage, content checks and guard regions. Record fresh commands for every trial. Each table entry is the median of three process percentiles, in microseconds of host time. The [procedure](../../match/submit/README.md) and [reference](submit.json) include 16,200 verified samples across the three sizes and policies.

| Bytes per stage | Five waits p50 / p95 | One final wait p50 / p95 | One command buffer p50 / p95 |
| --- | ---: | ---: | ---: |
| 4 KiB | 794 / 931 | 179 / 394 | 166 / 281 |
| 256 KiB | 772 / 868 | 166 / 227 | 149 / 302 |
| 4 MiB | 965 / 2,273 | 263 / 1,250 | 257 / 1,473 |

With five submissions unchanged, moving to one wait improved p50, p95 and p99 at every size in every process. Consolidating those submissions improved p50 again in all nine cases. At 256 KiB and 4 MiB it worsened p95 in all six cases. Keep wait placement and buffer consolidation as separate decisions. A host wait can overlap useful device work. [Process-local inference measurements](METAL.md) show why the improvement here cannot be multiplied by a model's kernel count.

## First call after a pause

Each burst submits three chains of 4 MiB per stage. The input stays in place and a changing salt detects stale results. Two policies, seven requested delays, 108 bursts per combination, 4,536 chains in all. Below are the final-wait medians in microseconds. The last column uses paired observations and counts how often the first call took longer than the third. See [both policies](gaps.json).

| Requested pause | Observed pause | First | Second | Third | First slower out of 108 |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | <1 | 498 | 477 | 463 | 72 |
| 250 | 388 | 549 | 456 | 445 | 86 |
| 1,000 | 1,514 | 990 | 462 | 439 | 101 |
| 4,000 | 6,014 | 906 | 446 | 440 | 101 |
| 8,333 | 12,496 | 1,491 | 483 | 440 | 101 |
| 16,667 | 22,888 | 1,204 | 480 | 464 | 100 |
| 50,000 | 57,616 | 1,386 | 536 | 497 | 98 |

A request to pause for one 120 Hz interval produced a much longer gap. With that request, the median paired excess of the first call over the third was 1,076 µs, compared with 31 µs without a pause. Compare **observed** gaps before attributing differences to the driver. The first call includes user-space and runtime activity. Its duration alone cannot identify a GPU power-state transition. Keep idle behavior intact. Avoid dummy work to keep the GPU awake.

## Repeated service deadlines

The [90 per-minute summaries](periods.jsonl) keep the order of each series so you can see short reversals and late bursts. They contain counts, timing percentiles, power, energy and peak temperature. Each record covers 5,400 opportunities. Use `series_report.py RUN_DIRECTORY --periods-only` for the same fields in Linux. Compare distributions within a load. Minute numbers mark elapsed cycles in separate sessions, with different initial temperatures and background activity.

The [CPU](cpu.json), [GPU](gpu.json) and [mixed](mixed.json) plans each ran 30 cycles. Each cycle began with a new process, then 45 seconds of scheduled work and the remainder of a minute for recovery. Extra cooling, if required, sits outside the cycle. Each series had 162,000 opportunities. Per-period p99 values include serviced ticks only, with skipped ticks counted separately. A serviced tick finishing past its deadline is late.

- CPU uses one continuously busy integer worker plus the foreground check. It measures sustained single-worker performance alongside a small regular task.
- GPU keeps that foreground check, copies four 4 MiB inputs per serviced tick and runs one chain at a time, each in its own command buffer with a wait. It checks individual stages and the full result every second.
- Mixed combines the same worker and GPU paths. These are compute deadlines on a live desktop. No frames were presented by this test.

| Series | On time | Late | Skipped | On time % | Wake p99 ms | Response p99 ms | GPU host p99 ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CPU | 161,993 | 0 | 7 | 99.996 | 3.74 | 3.74 | — |
| GPU | 142,336 | 19,652 | 12 | 87.86 | 3.20 | 10.27 | 7.00 |
| Mixed | 132,941 | 29,044 | 15 | 82.06 | 3.28 | 9.05 | 6.36 |

These rates use **all** opportunities. The timing columns give the median of 30 within-period percentiles. Medians across the periods give different miss rates, especially in the GPU series. The mixed workload had a lower response p99 than GPU alone, yet it missed more deadlines. Count both.

| Series | Median worker blocks/s | Active Super cluster MHz | Active GPU MHz | Median work W | Mean cycle W | Total cycle kJ | Hottest °C | Fan maxima RPM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| CPU | 41,821 | 4,599 | 411 | 34.11 | 31.15 | 56.08 | 74.33 | 1,363 / 1,472 |
| GPU | — | 2,156 | 580 | 21.72 | 21.29 | 38.31 | 60.84 | 1,361 / 1,471 |
| Mixed | 41,752 | 4,599 | 458 | 36.75 | 33.09 | 59.57 | 76.83 | 1,416 / 1,518 |

Clock estimates use active residency across the machine. The desktop was active in every test, including the CPU control. Within each series the panel stayed awake. Its brightness controller read 60.6%, 57.7–62.9% and 62.2% respectively. The fans were already moving at the start of the GPU series and stopped during it. All observed thermal classes were nominal. Zero observed swap-ins or swap-outs in a work period does not establish spare memory under a different load.

The CPU worker's first and last five periods had median rates of 41,846 and 41,803 blocks/s. In the mixed control those figures were 41,748 and 41,762. For mixed work the median system reading was still 37.52 W half a second after work ended and fell to 19.27 W by 3.5 seconds. A quick sample at exit can mislead. The 60-second integral includes this recovery.

### Look inside the changing miss rate

The ten GPU periods with fewest misses had a median 5.28% miss rate. The ten with most misses had 17.50%. Their wake delay p99 went from 1.64 to 3.23 ms. Time in GPU calls at p99 stayed at 7.00 ms in both groups. Median work power was 21.82 and 21.88 W. In mixed work the corresponding miss rates were 8.36% and 26.06% while wake delay p99 was 3.28 and 3.29 ms. Wake delay alone cannot account for all behavior.

Within each GPU work period, the eleven seconds with the highest estimated active GPU clock had a lower miss rate than the eleven lowest seconds in 30 of 30 comparisons. The median paired difference was −6.67 percentage points. For mixed work this held in 24 of 30 periods with a median paired difference of −9.47 points. These are descriptive associations. Demand, previous work, wakeups, queueing and clock choice can all interact. They do not establish a case for forcing a high clock.

In a separate short control with four GPU chains and no integer worker, the default foreground class missed 299 of 4,800 deadlines. Requesting interactive priority missed 298 and skipped one. Four periods per class give no evidence of a gain in useful responses. Use executable work and measured deadlines before tuning scheduling.


## Four independent tiles on a timer

The [four-tile control](tiles.json) uses four independent chains per tick. Each chain has five dependent stages and its own storage. Four ten-second runs per mode yield 4,800 scheduled ticks per mode. Preflight drains zero through four submitted commands, checks every result and untouched region and reuses them immediately. The timed test alternates salts to detect stale outputs, checks stage and guard words after every tick, then compares every final region. The first three policies copy 16 MiB of input per tick. The last starts from the same immutable inputs already in place.

| Mode | On time / 4,800 | Late | Service alone > budget | Response p99 ms | Service p99 ms | Thread CPU p50 µs | J incl. 6 s |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Wait after each of four | 4,422 | 378 | 36 | 10.54 | 8.66 | 741 | 338.07 |
| Four submissions, one wait | 4,739 | 61 | 8 | 7.67 | 6.60 | 701 | 336.53 |
| One submission, one wait | 4,619 | 181 | 3 | 8.92 | 6.99 | 740 | 340.18 |
| One submission, immutable inputs resident | 4,703 | 97 | 7 | 7.51 | 6.19 | 97 | 327.80 |

There were no skipped ticks. Timing and energy columns are medians across four runs. The wait-only change delivered more on-time completions in each of the four rounds. The timing spread matters. One final wait missed 48, 6, 3 and 4 times. The single buffer missed 4, 56, 117 and 4 times. Power varied by less than the timing effects. Do not assume an energy improvement from this short test.

Subtract wake delay **on the same tick** before dividing late responses into the two service categories. For serial waits, 342 of 378 late responses spent less than a full budget in service. For one final wait, 53 of 61 did. Timer delivery, previous work and the service cost all matter. Neither total host wait nor p99 wake delay alone is a prediction of the gain from a change.

Reusing inputs with a single buffer brought the median input staging interval from 652 to 1 µs. Median thread CPU time fell about 87%. This is relevant to static assets and immutable weight data. Fresh frame contents still require an update, synchronization and a lifetime guarantee. The strongest initial experiment is four submissions and one final wait. Do not presume that adding the benefits of independent changes predicts the combined result.

## Why the short pilot is useful

The [calibration](calibrate.json) exercises the same timer under six loads. There is just one eight-second period per row, with 960 scheduled opportunities and a six-second tail for energy. The one- and two-worker controls process independent integer blocks. The GPU jobs run one or four chains with serial waits.

| CPU workers | GPU chains | Late or skipped | Response p99 ms | Worker blocks/s | System J incl. 6 s |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0 | 0 | 3.98 | — | 265.3 |
| 1 | 0 | 0 | 3.92 | 41,791 | 382.9 |
| 2 | 0 | 1 | 4.00 | 83,530 | 466.6 |
| 0 | 1 | 76 | 9.31 | — | 267.5 |
| 0 | 4 | 144 | 10.17 | — | 268.7 |
| 2 | 4 | 3 | 7.79 | 83,810 | 492.0 |

The last row had fewer misses than the preceding row and used about 83% more energy. The extra work also changed scheduling, CPU state and heat. The peak rose from 59.35 to 82.47 °C. This unreplicated result is a warning against optimizing from one short run. Never add load just to keep the machine awake. In Linux, begin with the timer-only control, inspect the actual workload under both idle and occupied conditions and repeat any proposed improvement with the same work and recovery.

## When the display sets the deadline

**19,199 of 19,200 loaded callbacks completed by their target time.** The [Core Animation test](../../match/display.m) used the internal display link to drive the same four chains, sizes, input modes and per-stage checks as the timer replay. No window, screen capture, user input or display settings change. Each of 22 jobs ran for 12 seconds. The [report](../../match/display_report.py) analyzes the middle ten seconds and counts a completion past the callback's target timestamp as late.

Two passive checks per request delivered 120.0 Hz with the automatic choice, 60.0 Hz at a 60 Hz request and 120.0 Hz at a 120 Hz request. No passive callback missed its target in the 6,000 counted. Every loaded run delivered 120.0 callbacks/s. None arrived after the indicated deadline.

| Loaded 120 Hz mode | Late / 4,800 | Remaining at entry p50 / p01 ms | Work p50 / p99 ms | Arrival spacing p99 ms | J incl. 6 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| Wait after each of four | 0 | 8.205 / 8.142 | 4.606 / 7.720 | 8.420 | 372.13 |
| Four submissions, one wait | 0 | 8.210 / 8.147 | 2.261 / 6.998 | 8.412 | 370.33 |
| One submission, one wait | 0 | 8.203 / 8.149 | 2.309 / 6.952 | 8.412 | 362.29 |
| One submission, immutable inputs resident | 1 | 8.202 / 8.145 | 1.173 / 2.455 | 8.418 | 364.91 |

Timing columns are medians of the four within-run percentiles. Energy covers the full 12 seconds plus six seconds of recovery. Do not directly compare those joules with a ten-second work interval. One late event in the fastest median mode illustrates why tail behavior matters.

In the separate timer replay the four modes missed 717 deadlines combined. For serial waits the median time left upon waking was 6.768 ms and the first percentile was 5.346 ms. The display link left more of each interval available and much less variation. Serial work itself took **longer** at the median in the callback test (4.606 vs 3.008 ms). This is evidence to test the source and timing of the wakeup. The API, instrumentation, warmup, deadline definition and run times also differ. This was not a randomized comparison of clocks, and neither test measures pixels appearing on the panel.

**Native Linux experiment.** In a separate test client, compare the existing timer with scheduling from compositor frame callbacks. Use presentation feedback when the compositor provides it. Record requested, delivered and actually presented rates, callback budget, CPU and GPU times, submissions, misses and energy. A client with no content changes should stop requesting updates. Keep the compositor, panel mode and power policy unchanged. Check the effect on visible motion and input separately before adopting a patch.
