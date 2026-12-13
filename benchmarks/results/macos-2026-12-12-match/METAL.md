# Why document reuse helped on this M5 Max

**Measured on the generated 1B fixture.** Most of the improvement came from shortening the processing of the next three questions. The first question took longer. Use a per-request evaluated prefix for a group of related questions when the user values the complete set. Check the first answer and the total time independently. Results on the trained 35B path are a separate experiment.

## What the user would wait for

Each group had four prompts of 1,079 positions, including 1,050 shared positions and 29 distinct positions. Five greedy outputs per prompt. The [controller](../../match/prefix/README.md) checked 1,920 selected IDs across 12 timed jobs. Each mode had four separate processes, each measuring eight groups after warmup. All modes used the same generated weights, token positions and runtime. Each group began independently. Timing excludes model loading and teardown. Energy includes one shared six-second tail per job and is divided by eight.

| Path | Group ms | First token, Q1 ms | First token, Q2–4 ms | Subsequent token ms | System J per group |
| --- | ---: | ---: | ---: | ---: | ---: |
| Whole prompt four times | 386.94 | 83.52 | 83.54 | 3.38 | 69.80 |
| Split at 1,050 and recompute | 429.47 | 94.02 | 93.84 | 3.35 | 73.08 |
| Same split and reuse the prefix | 186.41 | 94.14 | 13.24 | 3.33 | 38.41 |

The [machine-readable reference](prefix.json) gives the median of four job medians for group time. Pooling all 32 groups per path instead yields 386.66, 429.39 and 186.35 ms. Counts are different for Q1, later questions and subsequent tokens. A split on its own increased work. Actual reuse avoided processing 3,150 repeated positions. Compared with whole prompts, the median group took around 52% less time, the first token of question one took about 11 ms longer and observed system energy per group fell about 45%. Re-run on the intended runtime before making it a product default.

The previous Linux experiment showed the same direction but did not retain a complete record of its prompt IDs. The new seed and digest are the point of comparison for the next native run. [Separate stock llama-bench controls](fixture.json) use the same generated file and b10280 with 99 requested GPU layers, six CPU threads, batch 2,048 and microbatch 512. Their three process averages have medians of 16,922 and 14,588 prompt tokens/s at 512 and 2,048 positions and 400.58 generated tokens/s over 128 tokens. Use those figures solely for that fixture.

## A separate, process-only timing study

The Mac used a verified private build of [GGML v0.18.1](https://github.com/ggml-org/ggml/tree/v0.18.1) with the b10280 test. The archive SHA-256 matched the installed formula at `e9679cc9a8f0480ddc137b0a650df31b7c955e53ac6fdded1967aac36790c5e3`. The installed backend was left in place. Only this synthetic workload's buffers were recorded. No system-wide trace, other applications, prompt content or token text.

Three paired controls per path, four groups per job, with recording off and on. The recorded change in job median ranged from −0.42% to +2.53% across nine pairs. Keep these observations separate from the larger timing study. The extra instrumentation has a small, variable cost.

| Per group, median | Whole | Split | Reuse |
| --- | ---: | ---: | ---: |
| Elapsed ms | 388.47 | 431.56 | 188.46 |
| Union of GPU intervals ms | 369.34 | 411.16 | 172.13 |
| Fraction of group covered | 95.09% | 95.31% | 90.97% |
| Gaps between GPU intervals ms | 17.01 | 17.92 | 14.73 |
| Longest interior gap ms | 2.25 | 2.21 | 1.14 |
| Buffer commits | 76 | 84 | 66 |
| Kernel dispatches | 8,984 | 10,236 | 7,419 |
| CPU encoding ms | 6.56 | 7.58 | 6.95 |
| CPU commit calls ms | 0.197 | 0.234 | 0.194 |
| CPU wait calls ms | 361.65 | 402.54 | 169.12 |
| CPU wait outside GPU intervals ms | 2.38 | 2.65 | 2.14 |

The timestamps use [Metal GPU start](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpustarttime) and [end](https://developer.apple.com/documentation/metal/mtlcommandbuffer/gpuendtime) values after completion. The controller checks status, clock alignment and interval ordering. Clip command intervals to the operation, merge overlaps, and count the time covered by that union once. The rest is setup, interior gaps and trailing time. CPU encoding, commits, waits and GPU execution can overlap. Each column contains independently computed medians. A gap means this process had no measured GPU command covering that interval. Other workloads and activity inside a command buffer remain unknown.

| Selected operation | Cases | Median ms | GPU-covered ms | Dispatches |
| --- | ---: | ---: | ---: | ---: |
| First prompt, whole | 12 | 83.83 | 81.19 | 950 |
| Later prompt, whole | 36 | 83.81 | 80.84 | 950 |
| First prompt, reuse | 12 | 94.57 | 91.57 | 1,263 |
| Later prompt, reuse | 36 | 13.15 | 12.37 | 324 |
| One later decode step, whole | 192 | 3.25 | 2.48 | 324 |
| One later decode step, reuse | 192 | 3.34 | 2.49 | 324 |

**Implication for Linux.** The apparent 362 ms of CPU wait in the whole-prompt group overlaps the command intervals almost entirely. Subtracting 362 ms would grossly overstate the opportunity. Removing redundant prompt work has a measured effect. For independent operations, run the [bounded wait experiment](../../match/submit/README.md) and [routed block replay](../../match/experts/README.md) before changing queue behavior. A faster microbenchmark earns a full application trial with correctness and cancellation checks.

## Can final waits help a routed expert block?

**Yes, in this replay.** Run the [expert experiment](../../match/experts/README.md) in native Linux before deciding where to implement this. Both Metal tests used eight active experts, width 2,048 and hidden size 512. One used generated weights. The other used the verified local oQ8e checkpoint's layer-zero slices over a private pipe. Inputs and routing were controlled in both. These are individual blocks, outside the full model, with hot buffers and fresh command recording. Linux can repeat the [generated control](experts.json) without the checkpoint.

Each source used four independent processes, each with two validation inputs, 32 rounds of host timing and eight separate rounds of device timing. Eight schedules yield 1,024 ordinary and 256 profiled samples per source. All checked outputs agreed with a double-precision oracle within tolerance. The worst relative L2 error across both tests was below 1.3 × 10⁻⁷. The three schedules with five dispatches also agreed bit for bit within each test. Omitted intermediates had to keep their poison values.

Times are in µs. The central host and GPU values are medians of four process medians. The host p95 pools all 128 ordinary samples per schedule. GPU span runs from first measured start to last end. A sum of command durations can differ from this span. Instrumented samples are separate.

| Submission schedule | Generated host / p95 | Generated GPU span / sum | Trained host / p95 | Trained GPU span / sum |
| --- | ---: | ---: | ---: | ---: |
| Wait at all five | 908 / 1,809 | 707 / 56.8 | 884 / 1,910 | 681 / 56.5 |
| Five submissions, wait once | 233 / 1,179 | 57 / 56.7 | 221 / 952 | 57 / 56.6 |
| Record five together | 227 / 678 | 53 / 52.8 | 220 / 498 | 52 / 52.3 |
| Fuse up, gate, activation | 226 / 763 | 47 / 47.2 | 216 / 555 | 46 / 46.3 |
| Also fuse down and mix | 215 / 475 | 38 / 38.4 | 199 / 419 | 38 / 37.9 |
| Subgroup up, separate down and mix | 218 / 592 | 46 / 45.9 | 210 / 368 | 46 / 45.8 |
| Subgroup up and down, separate mix | 215 / 347 | 44 / 44.3 | 207 / 338 | 44 / 44.4 |
| Both fused, subgroup sums | 202 / 516 | 38 / 37.7 | 204 / 432 | 37 / 36.9 |

Waiting once won 116/128 matched ordinary samples on generated weights and 121/128 on trained weights. The sum of device durations barely changed. The long gap between device operations almost disappeared. Once a final wait was already in place, combining the five commands won 72/128 and 61/128 respectively. Its clearer benefit was the reduction in host p95. In the separate [integer chain](SCHEDULING.md) consolidating commands could make p95 worse. Test the intended operation.

**First candidate.** Preserve the five commands and resource barriers. Defer blocking until the index of the first CPU consumer, or until the last issued work must be drained on cancellation. Keep independent requests isolated. Check the same intermediate and final data again. The [experiment queue](../../match/EXPERIMENTS.md) spells out the decision and rollback. Only pursue fusion after establishing the queue behavior with real request timing and cancellation.


## Should the first answer wait for the other three?

The [four-request test](forks.json) pins all four questions as ready at the same time. All policies begin with one common prefill and a unified 2,048-position cache containing four sequence IDs. Each policy sees the same tokens, rotates the leading question and consumes four independent suffixes. This is a new control with 128 timed groups. The serial row here uses four sequence IDs. The earlier one-sequence results at the top of this page stay separate.

| Sequence widths | First token ms | First complete ms | Mean answer ms | All four ms | System J per group |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1, 1, 1, 1 | 94.74 | 108.44 | 147.70 | 187.02 | 38.78 |
| 2, 2 | 96.11 | 113.07 | 128.60 | 144.38 | 35.13 |
| 4 | 99.07 | 122.04 | 122.04 | 122.04 | 32.58 |
| 1, 3 | 95.07 | 108.64 | 136.55 | 145.93 | 35.04 |

Medians of four jobs, eight groups per job. The mean-answer column first averages the four completion timestamps within a group. All latency clocks start at group arrival. Energy includes one six-second recovery period per job, shared across its eight groups.

**For a first answer with priority**, one then three cut about 41 ms from group completion. The 0.20 ms difference in first-answer medians lies within the run-to-run spread. **For a batch**, all four reduced group time by about 35% and measured system energy by about 16%, with a 13.6 ms later first completion. Pairs are another compromise if two results should appear early. None of these times include queueing for a future arrival.

All 2,560 timed selections matched. Before timing, each sequence was cancelled separately after 0, 1, 3 and 5 greedy selections. In all 16 cases, the remaining requests completed and the same sequence ID could be reused from the shared prefix. The test rejected an altered final shared token and verified recovery. Cancellation was at synchronized step boundaries. A native implementation must still verify ownership, partial or failed work, unequal lengths and prompt isolation. Use the [protocol](../../match/prefix/README.md) before comparing [the trained decoder](SEYMOUR.md).
