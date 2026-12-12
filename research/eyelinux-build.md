# Eyelinux · first integrated build

December 11, 2026 · [Plan](eyelinux-plan.md) · [Hardware baseline](software-roadmap-2026-12-11.md) · [Next native task](../native/boot/linux-agent-next.md)

**Confirmed.** The current SSD system is v10. The October desktop described in the original
README is a historical milestone. These experiments leave the working installation and boot
chain alone. No native performance numbers for this build yet.

## What actually ran

**Measured on macOS.** [Qwen4 35B oQ8e](../benchmarks/results/macos-2026-12-11-eyelinux/qwen4/README.md)
generated 45.53 tok/s for one request and 173.69 tok/s across four synchronous lanes,
up from 40.93 and 155.92. Keep the 23.04 GB n-gram table mapped from the SSD. A full
RAM copy gained only 0.69 tok/s for one request. The model scored 16/20 on the small
instruction suite. The same checkpoint answered two live requests through the
[Seymour preview](https://github.com/nickyrice04/local-llm-harness/blob/4f5e74a/omarchy/README.md)
with outbound browser requests blocked. The preview is single-user, temporary and text
only. It clears its own state at shutdown. The immediate next accuracy test is a check
against an independent engine. Changing the length of the first prefill changed a
greedy output on the third token. Keep arbitrary prompt reuse disabled.

**Confirmed in an ARM Linux VM.** The reader returned identical bytes to macOS on
2,048 selected rows of the real model over a read-only share. The native GPU was
unavailable. [One Small Step](../tools/eyelinux-visuals/README.md) played through
Plymouth's actual script plugin in memory. The 216 PNGs yielded 213 distinct poses
in order. The last pose held and both prompt types cleared correctly.

## What changed

| Area | Built or measured | Next decisive test |
|---|---|---|
| Same-machine comparison | [Metal, CPU, memory, GL, SSD, llama.cpp and power controls](../benchmarks/results/macos-2026-12-11-eyelinux/README.md) with versions and replay steps | Run the matched CPU and graphics subset on v10. Schedule a separate bounded durable-write run. |
| Power | [SMC survey](../tools/eyelinux/README.md), idle-state counters and light-controller trial code. Both decoder and sensor inputs located and checked privately | Match display, charge and refresh first. Then change one input per trial, check binding and playback, measure watts again. |
| Inference | [MLX lab](../benchmarks/eyelinux/README.md), [Qwen4](../benchmarks/eyelinux/qwen4/README.md), [quality tasks](../benchmarks/eyelinux/quality/README.md) and independently checked Vulkan projections | Obtain actual Apple Vulkan timings. Establish native MLX support with one known-answer model, then match the real checkpoint, tokenizer and cache state. |
| Graphics and games | [Comparison tool](../benchmarks/eyelinux/games/README.md) rejects unequal settings and missing energy samples | Use owner-supplied games, retain raw frame intervals and compare native and translated runs separately. No FPS measured here. |
| External data | [83 observations from 13 sources](eyelinux-evidence/README.md), 63 matching screen size, chip, GPU and memory | Verify on-screen figures for the timestamped video leads. Check published targets on this particular Mac. |
| Desktop | Separate [Seymour Desk](https://github.com/nickyrice04/local-llm-harness/tree/main/omarchy) with an editable memory, agent handoffs, a user service and a themed status icon | Test the shortcut and icon in the installed Omarchy session. Cloud providers have only been exercised with stand-ins. |
| Apps | [ARM package and importer](../tools/eyelinux-import/README.md) with Windows setup and native alternatives | A read-only inspection recognized two real x64 binaries and one x86 example from Ghidra. Test launch and uninstall with trusted, owned apps on Linux. |
| Backgrounds and boot | [Local generator, still and video loops, Plymouth script and post-login bridge](../tools/eyelinux-visuals/README.md) | Verify unplug behaviour and the first real desktop frame. The prompt route requires local Wan weights. Use the one-time candidate flow for any boot change. |

**Decisions.** Keep stock 8-bit as a reference. The [model study](eyelinux-evidence/models.md)
explains the choice and the uncertainty in third-party comparisons. A faster small model and
a fast single projection are insufficient to predict full 35B performance. Keep permissions
in the harness. Keep voice for later. Leave lid sleep disabled until the attended stages of
the [suspend plan](../native/power/j716c-suspend-plan.md) have passed.

## How this Mac apportions work

**Observed on macOS 26.6.2.** The priority sweep in the [CPU results](../benchmarks/results/macos-2026-12-11-eyelinux/README.md#cpu-priority)
fell from about 125.5 GFLOP/s for interactive or utility work to 32.9 in the background class
with a different set of sampled cores. The next test should pair one foreground request with a
background job and compare completion time, delay to first text and total joules. Pinning
all background work to a cluster without this measurement could increase energy.

**Observed in bundle metadata.** [REA](https://github.com/morluto/rea) 6.4.0 inspected the
four bundle property lists and the G17X user library. These are declarations and dependency
records. They give no instruction-level evidence of a scheduling policy.

| Component | Declared match or dependency | What to check on Linux |
|---|---|---|
| AppleT6050PMGR and AppleT6050CLPC, bundle version 1 | The power manager matches an ARM I/O device. The control loop matches a power-manager nub and the T6050 CLPC service | Correlate deep idle residency, rail movement, effective CPU caps and temperature. Do not infer residency from the governor name. |
| AGXG17X 353.14 | Separate accelerator and graphics firmware mapper personalities | Distinguish device enumeration, correct command execution, upload cost and wait time. |
| AppleT6050ANEHAL 9.512.0 | Service published through IOResources | A device node cannot establish model coverage. Require a numerically checked inference operation. |
| AGXMetalG17X | The arm64e slice links IOGPU, IOSurface, IOKit and Metal among 14 linked libraries | Time command submission and shared buffer access independently. |

**Cross-check.** The first [Craft Anything](https://github.com/storytold/craft-anything)
0.7.0 triage selected the x86_64 slice of the universal user library. Local architecture
inspection also found arm64e. A repeat with just that slice reported a 64-bit ARM shared
library. The tool ran unprivileged without networking in the isolated ARM guest. Its dependency
list corroborates the interface boundary only. **Unknown.** Exact placement, work coalescing,
memory pressure and GPU power-gating algorithms remain open. No extracted file or disassembly
is needed to reproduce the public experiments.

## Update boundary

[Job 115](../virtualization/jobs/115-eyelinux/run.sh) builds three Arch packages. No live install.
The packaged control example stopped a protected package and a conflicting path in a disposable
package root while accepting a harmless control. It is intentionally inactive on disk. An
Omarchy migration or a package script can still write outside that check. Preserve the current
system, rehearse a complete transaction against a copy and verify fallback, both module trees,
speaker protection and settings before authorizing a real upgrade.
