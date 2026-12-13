# M5 Max · macOS reference for the next Linux visit

**Begin with the [native visit](../../../native/boot/linux-agent-next.md).** Keep the first observations for startup, trackpad and the passive sound check. Linux work can continue on the same healthy desktop. [Measure the stock configuration](../../match/README.md) before testing a candidate. The [experiment queue](../../match/EXPERIMENTS.md) includes the commands, paired comparisons, rejection criteria and return notes. No additional files from macOS are required for the first controls.

## What to try first

**For desktop feel, test when work starts.** In the [display-link control](SCHEDULING.md#when-the-display-sets-the-deadline), only 1 of 19,200 loaded callbacks finished after its target. The separate timer run missed 717 of 19,200 deadlines. The same four GPU workloads had more time left when called by the display link. Test a compositor-driven client in Linux and measure actual presentation separately. The Mac comparison alone cannot determine the cause.

| Priority | Result on this Mac | Next Linux decision |
| --- | --- | --- |
| 1. [Submit without waiting between every step](SCHEDULING.md) | Four chains at 120 Hz missed 378 of 4,800 deadlines with serial waits and 61 with one final wait. On trained expert weights the corresponding [five-step host time](METAL.md) fell from 884 to 221 µs. | Run the short Vulkan replays. Check cancellation and every stage, then profile the real caller before moving waits. |
| 2. [Reuse a common document](METAL.md) | Four generated requests took 386.94 ms with repeated prompts and 186.41 ms with reuse. The first request started answering about 11 ms later. | Check the identical b10280 fixture and the four-sequence test. Set separate targets for a first answer and the complete group. |
| 3. [Control first-use latency](SEYMOUR.md) | A 128-position lookup through an ordinary mapping took 432 ms on its first observed pass and 18 µs on the same rows again. | Compare file-backed gathering, residency and time to first token. [Test the actual access path](STORAGE.md) before investing in a new layout. |
| 4. [Schedule against a deadline](SYSTEM.md) | The background worker used about 10% less energy over 15 seconds but took 10.43 s to finish work that normally took 3.14 s. | Choose genuinely deferrable jobs. Track completion, responsiveness and energy for the same duration. |
| 5. [Check application and media work](VIDEO.md) | The matched software codec versions still produced different compressed bytes from the earlier Linux run. | Resolve source, metadata and pixel differences with the short control before any speed claim. |

## What Seymour should try

**Measure the first word after idle.** With the same model loaded, a short answer took 196 ms to start after a five-second pause and 80 ms on immediate repeat. All 32 pairs across four pause lengths reproduced the same answer and stop. The process read counter reported zero bytes during each timed pair. Include pauses when evaluating changes to the inference engine.

On the [trained 35B path](SEYMOUR.md), one answer first and three together saved a paired median 171 ms for the group at a 7 ms first-answer cost. All four together saved 296 ms with a 136 ms first-answer cost. Use these as separate policies for an interactive lead request and an offline batch. Only share a verified, request-local prefix. The optional eight-reader path brought scattered first-token time from 362 to 236 ms. Its advantage nearly disappeared when all relevant inventory pages were resident.

## What these comparisons mean

The earlier Linux agent measured 383.5 to 183.0 ms for its generated prefix test and 598.1 to 163.9 µs for a five-submission wait change. Both trends appeared independently on this Mac. The historical request IDs were incompletely recorded. This visit pins generated inputs, workload sizes and checks so the next comparison can be made directly. These examples do not establish overall OS parity.

The Mac met 99.996%, 87.86% and 82.06% of the scheduled compute deadlines in the single-worker, GPU and mixed series. Each series covered 162,000 opportunities in 30 one-minute periods with 45 seconds of active work per period. The [timing analysis](SCHEDULING.md) explains late and skipped work, timer delivery, GPU clocks, power and fans. These are application deadlines, with no claim about frames physically displayed.

## How the data was collected

- **Computer.** Apple M5 Max, 18 CPU cores, 40 GPU cores, 128 GiB unified memory and a 16 KiB system page. macOS 26.6.2 build 25G83, High Power mode on AC, built-in panel at 2×, selected 120 Hz mode. The live desktop and monitoring work remained present. Brightness was observed without adjusting it.
- **Workloads.** Generated video, text, arrays, task requests, files and databases. Selected inference checks use a previously verified local 35B model. The independent 1B fixture is generated. Neither contains user input. See [Mac reproduction](../../match/MAC.md) for the build, measurement and validation commands.
- **Power.** Integrate whole-system PSTR readings with monotonic timestamps and the stated recovery tail. Delayed readings and the desktop affect short runs. Do not add overlapping channel estimates, convert AC power into battery hours or rank unmatched energy intervals. Thermal monitoring stops a workload on a sampled breach. No protection or clock limit was changed.
- **Evidence.** A private offline study generated hypotheses about scheduling, synchronization, memory movement and power. The public implementation and measurements are original. The source of each quantitative result is a controlled probe or a previous agent report. No system binary, disassembly, model weight or raw capture accompanies these metrics.
- **Comparisons.** The JSON files hold reviewed aggregates and synthetic fingerprints. The runner shows local divided by Mac only for selected measures. A lower ratio helps latency and misses, a higher ratio helps throughput. Ranges are observed extrema. Sample counts refer to each named measure. A small difference or a single run is insufficient for changing a default. Benchmark-specific controls and the scope of each result are described in the linked notes.

## Coverage and limits

The main AC comparison includes **45 complete sessions, 462 jobs and 44,595 sensor samples**. Their non-overlapping windows span 4 hours 41 minutes of instrumented time, including setup, rest and validation inside the sessions. Of the job intervals, 352 qualified for whole-system energy including the selected tail. The highest sampled temperature in this accepted set was 82.94 °C. Every sampled macOS thermal class was nominal, the panel stayed awake and the brightness controller ranged from 57.7% to 62.9%. The separate AC/battery desktop experiment is counted independently. Windows between tests, development, private analysis and rejected attempts are outside those totals.

The 13 Linux groups use **25 reference files**, comprising 498 named aggregate measurements across 24 plans and one generated video fingerprint. The [90 minute-by-minute summaries](periods.jsonl) preserve the order of the long series. Measurements include medians, endpoints, totals and context values. The number of measurements is not a sample size or a count of statistically independent trials.

**Rejections matter.** The default and utility CPU video trials were stopped at sampled temperatures of 88.79 and 91.28 °C. The initial inventory run reached 85.64 °C during its final recovery and was excluded. The documented inventory repeat used longer rests and already-warm pages. An early row-layout attempt had insufficient timer resolution. The repeated layout used the corrected clock. Neither incomplete work nor failed trials contribute speed or energy results. Keep the same stop rules in Linux. A sampled guard can catch an overshoot only after it occurs.

**Outstanding evidence.** Native Linux is needed for its actual GPU driver, panel timing, power state, audio and touch behavior. The generated fixture validates the plumbing. Full trained-model parity needs its own exact output checks. No values here establish all-day runtime, sleep drain, the source of a buzz or pointer equivalence. The desktop checks, independent native controls and reversible patch tests remain separate decisions.

## Handoff verification

- The Mac regression suite passed 221 test cases across 26 suites, including the local model checks. Recomputing the 498 aggregates and the 90 per-period summaries from the private data reproduced the delivered values exactly. Both short video fingerprint runs matched the reference.
- An offline ARM64 Linux guest completed 99 unit test executions, including repetitions during builds. The test used the delivered comparisons, rejected missing native telemetry, checked the single and eight-reader paths, exercised CPU, memory, layout and storage, and compiled the pinned inference interface. The software Vulkan checks covered dependency order, intermediate results, cancellation and eight generated expert schedules. Guest timing is excluded.
- A separate private examination sampled 109 entries across six macOS components. It informed the test selection. No Apple implementation or diagnostic capture is part of the Linux checkout. The native pilot and every proposed optimization still need measurement on the actual Linux installation.
