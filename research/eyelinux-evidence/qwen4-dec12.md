# Qwen4 on M5 Max · December 12, 2026

## What the video changes

[Execute Automation's December 6 comparison](https://www.youtube.com/watch?v=3Qt7Y_wrsYo)
uses Pi with Splash, oMLX and Strata on a 128 GB M5 Max. I reviewed its chapters and
visible benchmark slides. The caption request returned no text, so I can't verify
spoken caveats, the chassis or identical settings across engines.

The [speed slide](https://www.youtube.com/watch?v=3Qt7Y_wrsYo&t=100s) lists
published rates. The [footprint slide](https://www.youtube.com/watch?v=3Qt7Y_wrsYo&t=110s)
shows around 34–35 GB, whereas the local 8-bit files total 62.06 GB. The figures
below describe one example in the video. The first numeric column comes from a
different measurement than the others.

| Engine | Published tok/s | Generated | Uncached input | Sum of those tokens | Tool calls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Splash | 246 | 33,015 | 53,776 | 86,791 | 13 |
| oMLX | 148.7 | 29,270 | 15,566 | 44,836 | 9 |
| Strata | 124 | 25,265 | 17,955 | 43,220 | 11 |

The slides separate [outputs](https://www.youtube.com/watch?v=3Qt7Y_wrsYo&t=1180s),
[uncached inputs](https://www.youtube.com/watch?v=3Qt7Y_wrsYo&t=1190s),
[fresh work](https://www.youtube.com/watch?v=3Qt7Y_wrsYo&t=1200s)
and [tool counts](https://www.youtube.com/watch?v=3Qt7Y_wrsYo&t=1210s).
The gap in input work alone was 38,210 tokens between Splash and oMLX.
A cached token, an uncached prompt token and a generated token have different costs.
Tool count also depends on what the agent chose to do. These totals cannot establish
elapsed time, model quality, energy or the cause of the difference.

**Experiment here.** Give the same decoder the same four questions and require
correct answers. Time the complete group, including construction of shared state,
then compare the wait for the first visible text on subsequent questions.
[Results and raw trials](../../benchmarks/results/macos-2026-12-12-eyelinux/README.md)
include both the usual whole-prompt control and a control that preserves the split.
A real coding test should additionally check passing builds, tests, tool retries and
cost per accepted patch. Keep external agents and private conversations out of this fixture.

## What Linux can change on this machine

1. **Measure memory admission before selecting a layout.** This Mac reported unified
   memory, 128 GiB physical, a 107.52 GiB [Metal working-set recommendation](https://developer.apple.com/documentation/metal/mtldevice/recommendedmaxworkingsetsize)
   and an 80.64 GiB [maximum single buffer](https://developer.apple.com/documentation/metal/mtldevice/maxbufferlength).
   The first Metal number is a performance estimate. Both numbers exceed the
   complete checkpoint. A switch to Linux alone has no demonstrated capacity advantage.
   The [v10 driver](../../tools/eyelinux-hardware/README.md) has different accounting,
   including a 62,511 MiB limit on one client's unreclaimable allocations. Sample the
   actual Vulkan heap, descriptor range and driver counters before growing the cache.
   Keep the 23.04 GB sparse table on disk, use one copy of the decoder, and allocate
   per-request state separately. If paging stalls appear, try the random-access hint
   on the lexical mappings only, then compare faults, bytes read and time to first text.
2. **Reduce synchronization.** The [Linux Vulkan block](../../benchmarks/eyelinux/vulkan/README.md)
   compares the same computation with five host waits versus one, then combines
   projections and activation. This backend can record and reuse command buffers
   without going through Metal. Grouping submissions is also possible on macOS.
   If most of the improvement is in host time, prioritize command reuse. If the GPU
   interval falls with fusion, test more fused layers. Reject token drift, increased
   tail latency or higher joules per correct task. A warm 26.74 MB replay cannot
   represent a 40-layer decoder.
3. **Keep recurrent work on the device.** The [pinned Linux wheel](../../benchmarks/eyelinux/README.md)
   includes a route from the gated DeltaNet update to its own fast paths for
   single-token and prompt inputs. Check the selected path on native Vulkan,
   including the 30 recurrent states, before rewriting it. Isolated import succeeded
   in the ARM guest. The release runtime returned no usable Vulkan device when
   querying its default device, even in development mode. The standalone software
   Vulkan checks below that layer passed. Full Linux MLX inference remains open.
4. **Control desktop wakeups first.** The v10 trace already shows WFI after startup.
   The [Seymour test](https://github.com/nickyrice04/local-llm-harness/blob/c4a9ec9af904c77ad7ac4f5b21b06b79d0cf12b9/scripts/check_desk_idle.py)
   exercises the idle, hidden, reduced-motion and resume paths. A simulated 56 seconds
   with the dialog closed dropped 80 animation callbacks to zero. A hidden tab also
   dropped seven polling callbacks. These are browser events. Measure idle watts,
   interrupts, GPU activity and memory stalls on the same static desktop before and
   after opening Desk, with the screen and charger held constant.
5. **Defer speculation until the reference agrees.** The local checkpoint includes
   prediction weights, but this experiment does ordinary greedy decoding. To evaluate
   speculative decoding, save the same recurrent, convolution, attention and n-gram
   state at the last accepted token. Verify each accepted token against the reference,
   test rollback on rejection, then report accepted tokens per verification, end-to-end
   speed and energy. Measure the four-bit model separately if it becomes available.

The [native checklist](../../native/boot/linux-agent-next.md) groups the hardware
checks in one future visit. No driver limits or boot settings were changed.
