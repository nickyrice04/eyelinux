# M5 Max on battery · 90 minutes on macOS

**Charge fell from 99% to 68%.** Mean system power was **19.15 W**.
The instantaneous system power signal integrated to **28.73 Wh**.
This is one awake session with a fixed sequence of workloads. Do not extrapolate
it to an all-day runtime, a clean login or sleep.

[Aggregate data](summary.json) · [Measurement protocol and Linux comparisons](../../match/battery/README.md) · [Earlier AC study](../macos-2026-12-12-match/README.md)

## Where the energy went

| Elapsed minutes | Activity | Mean W | System Wh | Charge at end | Peak °C |
| --- | --- | ---: | ---: | ---: | ---: |
| 0–15 | Open desktop, no foreground test | 16.60 | 4.15 | 94% | 58.0 |
| 15–30 | Scrolling a local article | 15.13 | 3.78 | 90% | 56.2 |
| 30–45 | Silent 4K30 playback | 16.28 | 4.07 | 86% | 56.0 |
| 45–55 | Two build and test cycles per minute | 17.02 | 2.84 | 83% | 57.6 |
| 55–70 | Intermittent local 35B inference | 24.24 | 6.06 | 76% | 68.0 |
| 70–80 | Timed CPU and GPU work with recovery | 30.06 | 5.01 | 71% | 74.2 |
| 80–90 | Open desktop after load | 16.93 | 2.82 | 68% | 61.2 |

The last five minutes averaged **16.61 W**. Both fans read zero again about four
minutes into recovery. Peak observed fan speeds were 1,461 and 1,597 rpm.
The thermal state stayed nominal. The swap-in and swap-out counters did not
increase.

**Measurement uncertainty.** Interpolating the much slower pack voltage and
discharge current gave **31.97 Wh**. The current value changed only 106 times
over the 5,400 seconds, compared with 5,396 changes in the system signal.
The largest difference occurred during the short inference bursts, where
the pack estimate was 8.33 Wh and system power gave 6.06 Wh. The channels
have different timing and measurement boundaries. Use the same system
channel on both operating systems. Keep these figures separate and retain
the gauge endpoints. Neither channel establishes precise battery capacity.

## What the machine completed

### The open desktop deserves a control

The scrolling test drew **1.48 W less** than the first desktop interval.
The GPU channel fell from 2.56 to 1.87 W, memory from 1.49 to 1.13 W
and median panel power from 1.68 to 1.60 W. The GPU spent about 66% of the
opening interval in active states. The desktop was occupied throughout.
The foreground window changed what was visible. This sequence does not
separate window coverage, content, redraws and other background activity.
Check those factors before comparing a bare Linux login to this result.

The [page](../../match/battery/work.html) scrolled 478,001 CSS pixels in
895.002 seconds. WebKit delivered 53,702 animation callbacks with a maximum
gap of 21 ms. This was a local rendering workload with no remote page loads.
The second window played a silent 3840 × 2160 AVC source at 30 fps in the
same 1440 × 810 CSS viewport at 2× scale. Each 900-second window included
launch and teardown. Neither page reported a hidden transition.

The video produced 26,652 frame callbacks in 895.008 seconds, or 29.78/s,
and 74 observed loop seeks. The last browser quality counter was 26,641
frames. Its lifetime disagreed with the callback count, so a dropped-frame
rate is unavailable. The browser test did not establish decoder selection
or physical display presentation. The separate [decoder study](../macos-2026-12-12-match/VIDEO.md)
verified an explicit VideoToolbox path on AC.

### Short builds

Twenty serial cycles each compiled and linked four project C programs with
Apple clang 21, then executed a checked, single-thread memory test with
8 MiB arrays. All 80 builds and all 20 checks passed. Median cycle time
was 0.598 s and p95 was 0.618 s. The rest of each 30-second slot was
deliberately quiet. Do not use this as a sustained compile or IDE benchmark.

### Seymour and the 35B decoder

One local MLX 0.32.3 decoder loaded the verified Qwen4-35B-A3B-oQ8e-mtp
checkpoint in 1.193 s, with memory-mapped lexical rows. It ran the backbone
with a split before the last prompt position, padded single-position decode,
128 generated input IDs, 64 greedy output IDs and no prompt cache or MTP.
One warm-up and **56 timed requests** all reproduced the earlier input and
output digests. The repeats measure the same synthetic question. They add
no new answer-quality evidence.

| Send pending GPU work | Requests | Median decode tok/s | First token ms | Complete s | Whole 15 s slot J |
| --- | ---: | ---: | ---: | ---: | ---: |
| Every fourth layer | 28 | 61.485 | 232.35 | 1.258 | 371.68 |
| Every layer | 28 | 62.985 | 230.41 | 1.230 | 371.72 |

Changing only the asynchronous submission interval improved the median
decode rate by **2.44%**. The every-layer variant was faster in **28 of 28**
adjacent pairs, with a median paired time saving of 26.0 ms. Fourteen
pairs started each way. Paired median gains were 1.635 and 1.470 tokens/s
for the two orders. The [AC measurements](../macos-2026-12-12-match/SEYMOUR.md)
also favored every-layer submission, at 64.44 versus 63.14 tokens/s.

The paired system-energy difference was −0.89 J over 15 seconds, with a
range of −21.63 to +24.68 J. Its median changed sign with order. The CPU
channel rose by 0.61 J and GPU fell by 0.95 J at the paired medians.
These channels may overlap. A one-second meter and a fixed cadence can
misrepresent short bursts. There is no clear energy win. On Linux, test
submitting ready work earlier without adding a host wait. Check exact output,
first-token latency, waiting time and total energy before considering a default.

### Mixed CPU and GPU timing

Ten minutes each contained 45 seconds of timed work and a recovery interval.
One CPU worker ran alongside four verified GPU chains per serviced 120 Hz
tick. There were 54,000 scheduled ticks, 46,479 on time, 7,517 late and
four skipped. The aggregate late or skipped fraction was **13.93%**, with
individual periods ranging from 1.04% to 38.63%. This is a synthetic
compute deadline. It does not measure missed screen refreshes.

| Median across the first ten periods | Earlier AC | Battery |
| --- | ---: | ---: |
| CPU blocks/s | 41,750 | 41,747 |
| Power during timed work, W | 36.69 | 33.14 |
| Complete minute, J | 1,981.64 | 1,803.60 |
| Response p99, ms | 9.05 | 8.75 |
| Late or skipped ticks per period, % | 18.33 | 6.58 |

The [AC series](../macos-2026-12-12-match/periods.jsonl) ran 30 periods in
a different power mode with a brighter panel. Using all 30 gives 36.75 W
and 41,752 blocks/s at the medians. The battery run sustained similar CPU
throughput with lower observed power. The changed mode, screen conditions
and prior work prevent attributing the difference to the power source.

The worst three battery periods had 1.09–1.29 ms median wake delay and
1.62–3.11 ms median host time in GPU calls. The other seven had 0.75–0.80 ms
median wake delay and 5.65–5.81 ms in GPU calls. The shorter calls coincided
with *more* late responses. Record wake, queue, GPU completion and end-to-end
time on the same tick before trying a scheduling change.

## Conditions and next Linux visit

The 16-inch M5 Max ran macOS 26.6.2 with 128 GiB of unified memory,
an internal 3456 × 2234 panel, 120 Hz configured, Ethernet attached and
power mode reading 0 at both ends. Brightness stayed at 0.482897 on the
system control. The backlight channel changed with the foreground content.
Only temporary sleep assertions were used. No power policy was edited.

The [controller](../../match/battery/journey.py) held 5,400 seconds between
fixed monotonic boundaries. All 33 workers completed. The [verifier](../../match/battery/study.py)
checked 5,407 samples including the leading and trailing brackets. Exactly
5,400 fell in the measured window. The largest in-window interval was
1.012 seconds. No source change, dimming, display sleep or thermal stop
occurred. The phase integrals sum to the full trace integral. The individual
samples, Apple files, binaries, model and movie stay local.

Start the [next Linux visit](../../../native/boot/linux-agent-next.md) with
startup, input and sound observations, then the AC pilot. For the
[short battery periods](../../match/battery/README.md) compare quiet and
build first. Use `reference60` in the aggregate data to compare equal windows.
Preserve dimming and locking. Compare conditions within Linux in both orders.
The Linux battery observations and any resulting improvements remain unmeasured.
