# Seymour on trained weights

These trials use the same local [Qwen4-35B-A3B oQ8e checkpoint and independent text implementation](../../eyelinux/qwen4/README.md). All text and token requests are generated. This page measures selected operations on this Mac. It does not score model quality, agent reasoning or interactive conversation. The weights and raw inputs stay on the machine. Linux can run the [generated model](METAL.md) and [layout](STORAGE.md) controls without a copy. Keep results from these two models separate.

## Leave the n-gram table file-backed

One generated position selects 16 rows. Each row consists of 128 bytes of quantized weights and two 8-byte auxiliary fields. A single lookup needs just 2,304 logical bytes. The original layout can scatter those bytes across 48 pages. A read-only mapping lets the operating system keep actively used pages resident. It does not enforce a small working set.

I replayed 24 generated demands with the [locality probe](../../match/locality.py). Each size had eight demands with distinct seeds. For each demand, two mappings touched the same rows. The first mapping alternated between ordinary and `MADV_RANDOM` in ABBA order. The second inherited warm data. Both then had 12 repeated copies from their own mapping. Every copy had to match the same digest and an independent positional read. There was no global cache eviction.

| Positions | Requested pages | Already resident | Ordinary first ms | Random first ms | Ordinary / random read MB | Random repeat µs |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 48 | 7.3% | 6.24 | 5.12 | 2.03 / 0.71 | 0.59 |
| 128 | 6,111 | 17.0% | 431.57 | 384.03 | 224.78 / 81.70 | 17.81 |
| 1,024 | 46,042 | 56.5% | 1,682.29 | 1,530.84 | 940.58 / 324.80 | 335.35 |

Entries are medians. Each first-use column has **four different prompts** per size. Process read accounting includes read-ahead and other process activity, without controller-level telemetry. The 128-position case read about 64% fewer bytes with random advice. The speed difference was much smaller. A newly opened second mapping still took 4.22–4.78 ms for that size, with median zero additional read bytes. Repeating on the first mapping cost less than 18 µs. Disk I/O, establishing mappings and copying hot rows are separate costs.

Page residency grew from 31,044 to 438,132 of 1,406,333 measured 16 KiB pages. Longer prompts were tested later. Do not extrapolate a linear cost per position or assume the same hits on Linux. Replaying the 128-position IDs in a hypothetical aligned layout with complete rows per page reduces the median page count from 6,111 to 2,046.5. That projection alone cannot predict storage speed. The [scratch experiment](STORAGE.md) separately checks byte equality and actual timing on generated rows. The checkpoint has never been rewritten for this test.

## Overlap CPU work with GPU execution

The [submission interval probe](../../match/stride.py) changed only calls to `mx.async_eval` during single-position evaluation. The independent decoder used MLX 0.32.3, 40 layers, mapped lexical rows, a split before the final input position and the established padded decode path. One warmup preceded six balanced blocks. Each policy occupied each position in the block once. One synthetic 128-position input and 64 greedy outputs per job. Each output had to match the pinned digest from the previous visit. All **2,304 timed selections** passed. Each row gives medians over six jobs.

| Submit every | Async calls per single-position step | Tokens/s after first | First ms | Total s | System J incl. 6 s |
| --- | ---: | ---: | ---: | ---: | ---: |
| No intermediate calls | 0 | 55.20 | 224.64 | 1.366 | 265.22 |
| 1 layer | 39 | 64.44 | 220.18 | 1.198 | 260.90 |
| 2 layers | 19 | 63.93 | 221.25 | 1.207 | 264.33 |
| 4 layers, existing choice | 9 | 63.14 | 221.81 | 1.220 | 263.52 |
| 8 layers | 4 | 58.41 | 219.97 | 1.298 | 265.70 |
| 20 layers | 1 | 58.28 | 223.64 | 1.307 | 263.16 |

The one-layer setting beat four in all six paired blocks by 1.70–3.98% with a median gain of 2.08%. Compared to no intermediate calls, the paired median gain was 16.9%. The measured MLX peak increase was 295.6 MiB at every interval. It excludes already resident weights and OS file cache. The energy differences are too small to use as a selection criterion here. The number of API calls need not equal the number of hardware submissions.

**Implication for Linux.** Separate early, nonblocking submission from waiting for completion. Early submission can let the device start while the host prepares more work. A host wait between every operation can remove that overlap. Try the [expert replay](METAL.md) and inspect the actual backend before changing command boundaries. Do not set a new system-wide interval based on one model trace.

## First token through the full model

I next measured [the reader inside the decoder](../../match/sparse.py). The table stays file-backed. The experiment changes only the lexical mapping advice and how many callers copy a large request’s rows. A four-reader group has one caller and three helpers. They validate indices, hold the table open and write disjoint portions of the output. They join before any result is consumed. Gathers smaller than 256 rows, including ordinary single-position decode, stay serial.

### Scattered inputs

The model was already loaded. A warmup was followed by 32 distinct 128-position synthetic token sequences, eight per policy. Each four-policy block rotated first exposure to control order. We observed the starting residency without purging the cache. Each trial generated five greedy positions, then repeated on the same mapping, then ran an ordinary serial control on that same prompt. The test compares the original row bytes against independent read-only positional reads after timing. All 96 passes agreed, covering 480 timed selections. The four first-exposure columns compare **different** prompts. Repeats are within the same prompt.

| Mapping, readers | Bulk pages resident | Bulk gather ms | Process read MB | First token ms | Range ms | Repeat first ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Ordinary, 1 | 73.7% | 146.57 | 84.83 | 362.02 | 357.40–373.57 | 192.30 |
| Random, 1 | 73.6% | 126.55 | 27.16 | 344.17 | 329.63–355.15 | 191.21 |
| Random, 4 | 73.2% | 36.90 | 27.13 | 254.37 | 247.72–259.75 | 192.81 |
| Random, 8 | 73.6% | 21.83 | 26.99 | 236.13 | 231.61–244.75 | 190.60 |

The bulk measurement covers 127 positions. One final position is evaluated separately. Read bytes cover the whole five-position generation pass. Medians include startup of the additional threads and exclude loading, prompt construction, snapshots, verification and the ten-second rests. The first-token reduction of about **126 ms or 35%** combines two changes. Most of the reduction in read bytes already came from random advice. Moving from one to eight readers under that same hint reduced first-token time by about 108 ms with nearly unchanged byte counts.

The larger residency fraction than in the earlier locality test is material. The model and file cache had seen prior workloads. Neither series simulates a freshly booted system. Repeated first-token medians were within 2.3 ms across the four paths and median process read bytes were zero. On a separate fully resident synthetic table, packing 2,048 rows took 16.2, 42.3 and 69.8 µs with one, four and eight readers. Launching workers can cost more than copying hot bytes.

### Inventory questions

A second test used 32 generated English inventories. Each question gave 16 device records and asked for a specific three-digit code in bold. The target moved through eight positions with every reader policy represented at each position. All prompts used 311 input positions, five answer positions and one stop. I checked all generated ID sequences across the first pass, the repeat and the serial control. **32 out of 32 exact answers and correct stops**, with 576 timed selections across 96 passes. All gathered bytes also matched independent positional reads.

The initial ten-second rest between trials was too short for three passes over these longer prompts. The controller stopped during the last recovery at 85.64 °C. The entire attempt is excluded from timing. The repeat used the same inventory, 20 seconds between trials, the same 85 °C limit and a new process. The maximum was 77.7 °C. All pages selected for bulk input were resident before every scored trial. Process read counters reported **zero bytes on all 32 first observations**.

| Mapping, readers | Bulk gather ms | First token ms after rest | Immediate repeat ms |
| --- | ---: | ---: | ---: |
| Ordinary, 1 | 0.47 | 464.57 | 440.48 |
| Random, 1 | 0.58 | 463.09 | 438.21 |
| Random, 4 | 0.31 | 462.44 | 439.33 |
| Random, 8 | 0.35 | 463.17 | 439.84 |

The entire spread in first-token medians was about 2 ms. The 23–25 ms paired median delay after a rest remains even with the whole input table selection resident. That delay cannot be explained by the measured bulk copy alone. The experiment does not identify its cause. This is a warm-file comparison. The first-use speedup for scattered tokens does not predict a typical chat speedup.

**Decision.** The [decoder](../../eyelinux/qwen4/README.md) offers an explicit `--prefill-readers` setting, with one reader still the default. Rebuild the trusted extension for the active Python interpreter before trying it. Use `--lexical random` only on lexical mappings. Keep the dense weights and ordinary single-position decode separate. No production service was reconfigured.

## One answer now or four together?

The trained [document trial](../../match/branches.py) gave all four requests to the model at the same time. Each group had a new 1,050-position prefill, four separate 29-position suffixes and an independently restored history and cache per suffix. Each response consisted of five required tokens and a stop. This tests one fixed split on a generated inventory. A different split on this model previously [changed greedy output](../macos-2026-12-11-eyelinux/qwen4/README.md). Avoid arbitrary prefix reuse in interactive use.

After a three-round pilot, a separate expanded trial rotated all four policies across eight blocks with 23 seconds of recovery between groups. Question order also rotated. Every timed group started from an empty request cache and had to return the expected code, matching token digest and a valid stop for every lane. **32 groups, 640 answer tokens and 128 stop checks** passed. The table gives the medians of eight groups per policy in the expanded trial. Time starts before prefill. Energy includes six seconds after each group. The model stays loaded.

| Request widths | First token ms | First answer ms | Mean answer ms | All four ms | System J |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1, 1, 1, 1 | 1,531 | 1,611 | 1,827 | 2,043 | 445.3 |
| 2, 2 | 1,569 | 1,667 | 1,768 | 1,868 | 431.1 |
| 1, 3 | 1,540 | 1,622 | 1,812 | 1,876 | 434.1 |
| 4 | 1,629 | 1,748 | 1,748 | 1,748 | 421.0 |

**For an interactive request**, answer the leading question separately if the other three are already known. In paired differences within each block, one then three finished the set 116–240 ms earlier than serial, with a median 171 ms saving. The first answer moved between 61 ms earlier and 26 ms later, with a median 7 ms delay. System energy fell in eight of eight pairs by a median 11.4 J. Use the measured spread if the first answer has a deadline.

**For offline work**, batching all four finished 273–355 ms earlier in all eight pairs, median 296 ms, and saved 21.6–29.6 J, median 25.5 J. The first answer arrived 77–160 ms later, median 136 ms. These paired medians differ slightly from subtracting the table columns.

The common prefill took around 1.44 seconds regardless of policy. Median time left for suffixes and outputs fell from 603 to 307 ms with four lanes. The measured MLX peak increase was 1,329 MiB in each policy. No extra requests were admitted after the group started. This experiment cannot tell us how long to wait for a future request. Leave production scheduling unchanged until native trials verify isolation, model accuracy, variable lengths, response deadlines and cancellation.

### Isolation and cancellation

A separate [two-document check](../../match/isolation.py) used the original inventory and a second one with four code assignments permuted. Fresh runs of each question established the correct answer and exact stop for each document. Both prefix snapshots stayed in one process. All eight attempts to use the other document’s cached prefix were rejected without changing the empty active history.

Cancellation occurred before work, after queueing the first selection and after 1, 3 or 5 selections, once per document and condition. In the queued case the consumer was cancelled, outstanding work was drained and only then was state reset. After each of the ten cancellations the other document and then the original were evaluated in four lanes. All 80 recovered answers, 400 generated IDs and 80 stops matched their fresh controls.

This checks logical separation and reuse for these two fixtures. It cannot establish multi-client isolation, physical erasure, arbitrary continuation correctness or safe interruption of a running kernel. Keep the request boundary and the finite-value, token, stop and state checks.

## Whole-prompt quality and the cost of being first

The [quality replay](../../match/eval_readers.py) tested the same 20 tasks as the [earlier single-prefill result](../macos-2026-12-11-eyelinux/qwen4/widequality.jsonl). Four configurations ran on each question, then the question and configuration orders were reversed. Each configuration used exactly the same complete user turn, with its own empty attention history. Both lexical paths were primed before the five-second rest at each block. The decoder was loaded throughout.

| Change from stock | Whole-prompt path | Intermediate submission | Paired total change ms | Questions faster out of 20 |
| --- | --- | --- | ---: | ---: |
| Every layer | Ordinary mapping, Python | Every layer | −2.38 | 10 |
| Reader | Random mapping, eight native readers for large gathers | Every four layers | −1.94 | 19 |
| Both | Same native path | Every layer | −3.32 | 10 |

Total changes are medians across questions. Each question contributes the mean of the two passes per method minus its corresponding stock mean. The reader change combines mapping advice, native packing and concurrent reads. It does not isolate thread count. The improvements on these short questions were small.

The first condition in each block incurred a large timing penalty. Comparing the **same question and configuration** in first and fourth position across opposite orders, first-token time was higher in all 40 pairs. The median extra time was 113.2 ms, with a 70.7–133.4 ms range. The corresponding second-versus-third difference had a median of −0.25 ms. Do not interpret the small per-layer differences on this suite as a reproducible speedup. Include the first response after a pause as its own case.

All **160 checks** agreed on 784 selected IDs including exact stops across the tested configurations. All published text hashes and scores matched. A separate invocation of the normal decoder command using the combined options also reproduced the prior report. Quality remained **16/20**. Lookup, arithmetic and rule questions passed. Two JSON and two code questions still failed. Use independent checks for any consequential output or permissions. No agent was granted additional access.

### A controlled pause on one loaded model

The [pause replay](../../match/resume.py) held the prompt, loaded decoder, ordinary mapping, padded decode and four-layer submission interval fixed. Every query started with fresh attention state. The scored input had 41 positions. After a warmup, eight balanced blocks each tried four pauses. Every pause was followed by two immediate identical replies. Each reply had one answer ID and the stop, giving **128 timed IDs** across 32 pairs. All answer digests and IDs agreed. The counter attributed zero bytes of disk reads to this process during every timed pair.

| Requested pause | Actual gap ms | First token ms | Immediate repeat ms | Paired extra ms | Observed range ms | First slower |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| None | 0.07 | 79.54 | 79.45 | 0.07 | −0.87 to 0.96 | 4/8 |
| 250 ms | 258.89 | 86.76 | 81.03 | 5.61 | 3.91 to 6.94 | 8/8 |
| 1 s | 1,007.28 | 101.51 | 80.52 | 20.90 | 11.05 to 45.80 | 8/8 |
| 5 s | 5,005.59 | 196.21 | 79.67 | 116.38 | 108.36 to 119.37 | 8/8 |

Times are medians. Compute the difference inside each pair before taking its median. This reproduces the large first-position cost without changing the question. It also shows why a warm throughput benchmark can miss what the user notices.

The replay cannot separate hardware state, scheduler policy, runtime setup, caches and other activity. The read counter covers the timed process and interval only. In Linux, begin with the short GPU gap test, then separate time from arrival to first submission, device completion and first returned token for the same loaded model. Check output and recovery on every request. Report idle watts alongside latency. Avoid polling or dummy inference to keep the GPU awake.
