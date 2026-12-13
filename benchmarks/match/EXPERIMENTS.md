# Native Linux experiments for Astra

Use the [visit checklist](../../native/boot/linux-agent-next.md) and [runner](README.md). The user chooses when to enter Linux and which command groups to authorize. Stay in the same healthy session. Keep the original v10 paths usable. The first objective is one **verified, reversible improvement to a real task**. Leave proposals with unresolved tradeoffs as separate opt-in experiments.

## Before spending the session

1. Record the existing kernel, Mesa, compiler, desktop mode, active AC profile, charging, brightness, room conditions, relevant applications by category and the repository revisions. Never identify accounts, devices, private projects or documents. Preserve previous work. No package upgrades, firmware binding or startup edits.
2. Verify the pilot. Leave the machine alone for its idle interval. Use the same foreground apps and panel throughout all controls. Compare the 8-second worker test with the identical 131,072-block fixed job. Compare the first 8, 64, 512 and 4,096 blocks separately. The latter test excludes launching the process and includes a six-second tail only for energy.
3. Check that the scheduled foreground service meets its 8.33 ms deadline under the light controls. Save a separate run with the GPU active before assigning delays to CPU placement. Run the GPU, cache and expert groups if supported. Use the longer series once the short tests and thermal state are clean. Optional controls should not delay a supported high-value test.

## 1 · Queue waits, then real inference

**Hypothesis.** Some operations stop the CPU after each submission even though only the final answer needs host access. The previous Linux synthetic result favored a final wait. The new [Mac numbers](../results/macos-2026-12-12-match/README.md) provide an independent API and additional controls.

- Start with `dispatch`, then `experts`. Query-free submission tests isolate waits and buffer count. The 120 Hz tile replay adds repeated input copies, immutable resident inputs, cancellation checks and deadlines. The [expert replay](experts/README.md) introduces affine 8-bit weights and a full CPU oracle. Compare `separate → drain → recorded` within the same replay first. Compare fusion and subgroup sums separately.
- If a final wait helps, try one scoped patch in a disposable copy of the **existing user-space** inference backend. Count submissions, command recording time, waits, dispatches, prompt ingestion, first-token and decode time for that process only. Keep an uninstrumented paired build. Restrict the change to one known queue and dependency chain with no intervening host consumer. Keep barriers, dependencies and the last completion wait. Preserve all resources until completion. See [Khronos synchronization examples](https://docs.vulkan.org/guide/latest/synchronization_examples.html).
- Test cancellation before submission and after every submitted prefix. Reuse the same storage immediately after draining. Poison untouched regions. Check intermediate outputs, final bytes, delayed completion, failure cleanup and repeated cancellation. Stop on any validation error, device loss, hang, stale value, memory growth or unexplained output change. Never change the system loader, global environment or other apps to instrument this.
- If the GPU is already covered for most of the selected operation, eliminating a CPU wait can overlap work without materially shortening the critical path. Require an end-to-end win. Keep query-bearing timing passes separate. Intervals measure a particular queue and API. There is no evidence of global GPU idleness from an empty interval in one application.

## 2 · Seymour and four requests on one document

Run `cache` only with the existing pinned b10280 engine and generated fixture. Report all three paths, the first question and the following three. Check the output digest and processed positions. The historical Linux sequence did not retain all input IDs. Use the new seed on both sides. A generated 1B fixture measures a computation path. It cannot validate answer quality on the trained 35B model.

Next run [four known requests](prefix/README.md) with `forks`. Keep request order, suffix length and the shared prefix fixed. Score time to the first completed answer, mean answer time, time to all four and energy. Compare one at a time, two pairs, four together and one then three. Reject any loss of output equality, cancellation recovery or sequence separation. Treat a lead request with a deadline separately from an offline batch.

Use a request-local evaluated prefix only if complete token sequences actually share that prefix. Keep an independent history and cache per suffix. Do not share state across clients. Invalidate it on changes to document, conversation, tokenization, template, model, quantization, runtime, adapters, context position or cancellation. The private Mac experiment uses one decoder in one process. See [branches.py](branches.py) and [isolation.py](isolation.py). Preserve both the original single-request latency and time to the first completed answer in grouped scheduling trials.

If a trained engine and the model are already present and approved, rerun the [existing quality controls](../eyelinux/quality/README.md) and the different-document test. Check generated IDs, stops, objective answer correctness, first visible text and total time. The December 11 suite [documented 16/20](../results/macos-2026-12-11-eyelinux/qwen4/README.md) and a prompt split that changed greedy IDs. Investigate the first disagreement. Do not waive the check or use benchmark scores to grant tool privileges. If there is no verified native model path, use the generated fixture and keep trained Linux throughput unknown. Leave the weights on the Mac.

### After the user stops typing

On this Mac, a loaded decoder with a verified one-token answer and stop incurred an extra 116 ms after five seconds of silence. Use the [pause schedule](resume.py) as a design for a Linux comparison. The Mac script itself needs MLX. Keep one process and model loaded, reset the per-request state, run the same short prompt, wait 0, 250, 1,000 or 5,000 ms, and run two consecutive verified replies. Balance order across eight blocks. Record actual gaps and the within-pair difference in time to the first token. Compare process read bytes and the start of device work before attributing a delay to storage or clocks. If only the synthetic fixture is available, label it separately. Avoid keeping the device busy between requests.

## 3 · Desktop and CPU service

- Review `calibrate`, `priorities`, `fixed`, `tiles` and the three steady series. Read `series_report.py` and `phases.py` outputs. Separate lateness from skipped service, wake-up delay from compute time and clocks from throughput. The latter script pairs the eleven highest and lowest seconds inside a work window and omits indistinguishable splits. Treat those relationships as correlations.
- A previous Linux trial finished identical CPU encodes sooner with an owner-selected load-triggered profile. Energy differed less, and CPU pinning had regressed. Keep the current CPU policy unchanged. Find excess work, serialization, copies and wakeups before considering a policy experiment. With a future owner-approved comparison, separate cold response, time to ramp, completed work, recovery energy and foreground p99. Include a return to the baseline and verify all three limits. A [CPUFreq reading](https://docs.kernel.org/admin-guide/pm/cpufreq.html#policy-interface-in-sysfs) can be a requested state. [Utilization clamping](https://docs.kernel.org/scheduler/sched-util-clamp.html) is a scheduling mechanism, subject to the policy ceiling.
- In a local rendering test, batch repeated geometry and compare directly mapped updates with the existing path. Verify pixels, work count and frame pacing before integrating. Time compositor presentation separately with the owner's agreement. App callback cadence, offscreen throughput and actual scanout answer different questions. The Mac timing uses [Core Animation deadlines](https://developer.apple.com/documentation/quartzcore/cadisplaylink/targettimestamp) and records the delivered frequency because a [requested range](https://developer.apple.com/documentation/quartzcore/cadisplaylink/preferredframeraterange) is advisory.

After the AC series, offer the [desktop power check](README.md#optional-battery-visit). In the prior Linux session, automatic dimming and locking would have interrupted a long idle comparison. Keep both policies intact. Compare the same awake panel state, including brightness and backlight power. If repeated short CPU wakes cost power, try one event-driven update path for an idle component in a test process. Keep the displayed state current and compare wake-to-visible-update latency. Test any longer battery workload separately.

The [90-minute battery reference](../results/macos-2026-12-13-battery/README.md)
raises a specific desktop question. The local reading window reduced system,
GPU and memory power relative to the exposed desktop. After the AC pilot,
compare the same client fully visible and fully covered in both orders.
Keep window size, panel output, content and refresh fixed. Count redraws
and check the first correct frame on exposure. If hidden work persists,
try stopping unnecessary frame requests in a separate test client and
measure input latency on return. Use the [short battery periods](battery/README.md)
for a separate power check. The Mac sequence alone cannot identify the cause.

## 4 · Storage, media and tool overhead

- Use the [reader controls](../eyelinux/qwen4/gather/README.md) on synthetic rows if CPython headers are already present. On first use, many reads can overlap. On repeated rows, extra workers can cost more than the copy. If an approved real model is already local, track resident pages, process read bytes and time to the first token on fresh prompts. Keep ordinary serial decoding as a control. Compare every returned byte to positional reads. Leave checkpoint files unchanged.
- Run `disk` on the internal SSD. Compare page intersections, requested blocks, first observed and repeated reads. A new mapping can still hit cached data. [mincore](https://www.man7.org/linux/man-pages/man2/mincore.2.html) is a snapshot. [Access hints](https://www.man7.org/linux/man-pages/man2/madvise.2.html) apply to chosen mappings. Keep the original checkpoint intact. Avoid cache purges, RAM locking and storage rewrites. If testing a derived layout later, require a reversible disposable copy, an explicit space budget, equality of every returned row and a real first-token improvement.
- For independent application records compare durable transactions with grouped writes to a fresh synthetic database. Preserve the acknowledgement boundary, ordering, crash recovery and partial batches. Never combine unrelated users' data or weaken synchronization. Review wait-to-fill as well as transaction time.
- Run `tools` to bound startup overhead for synthetic stateless work. Try reusing a worker for a single request group only if startup cost matters. Test exit, timeout, fresh state, error recovery and memory. Do not pool actual credentials, execution environments or model sessions.
- Run `video-check` first. If source or decoded hashes differ, record the earliest divergent ten-frame block. If only metadata differs, still separate the full packet digests. Keep reference timing and video quality on different sheets. `decoders` requires an already available approved path. Keep temporary driver binding, display presentation and codec installation outside these tests.

## Deciding whether to keep a change

Use a fresh run name for each measurement. Choose a target, a regression metric and an output check **before** running. Save a local patch and clean control. Keep the same compiler, inputs, validation and meter settings. A is the control, B changes one thing. Run in A B B A order and reverse it with B A A B. Review paired differences and the raw spread. A few pairs do not prove a population effect. Count timeouts, cutoffs, unexpected drift and missing features. Never repeat until only favorable runs remain.

```bash
cd ~/eyelinux
python3 -I -B benchmarks/match/paired.py tiles build/match/raw/{a1,b1,b2,a2,b3,a3,a4,b4}
```

Use the actual chronological folders from the selected experiment. The script checks conditions, timing order and metric compatibility. It assumes the declared A/B builds were used, so keep the commit and build identities privately. Hand-review temperature and screen drift. A faster median with worse correctness, degraded first answer, p99, power, temperatures or usability needs a separate decision. Restore the working copy or keep the patch isolated. Never reset the owner's changes.

## Return one reviewed note

Use the owner-approved notes procedure only. Include startup observations, trackpad and listening results before the performance section. Summarize each tested candidate with the following small table. Leave traces, logs, addresses, private code, binaries, models, calibration and input in local ignored storage.

| Item | Record |
| --- | --- |
| Environment | Versions, revision, AC, panel, thermal range, limits before and after |
| Workload | Plan, exact variants, repeated inputs, successful and rejected counts |
| Correctness | Output equivalence, cancellations, stops, failures and recovery |
| Cost | Paired changes in first answer, total time, p99, throughput and tail-inclusive joules |
| Decision | Keep as experiment, reject, or blocked with the reason and next test |
| Restoration | Original settings verified, isolated patch location by short label only |

Do not send local data to upstream projects. Preserve all previous work. End in the same working desktop session unless the owner chooses otherwise.
