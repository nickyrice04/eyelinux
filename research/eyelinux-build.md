# Eyelinux · integrated build

December 11, 2026 · [Plan](eyelinux-plan.md) · [Hardware baseline](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/research/software-roadmap-2026-12-11.md) · [Next native task](../native/boot/linux-agent-next.md)

**Confirmed.** The current SSD system is v10. The October desktop described in the original
README is a historical milestone. The one-start trial preserves the v10 default.
No native performance numbers for this build yet.

## December 12 · Focus

**[Focus](../tools/eyelinux-visuals/README.md)** is final. The selected cut uses orange for Seymour and the dot.
It draws a pixel eye around a violet iris. A miniature Seymour vaults across
the title and dots the i. The optional session zoom ends on opaque black
inside the pupil. The [guest trial](../tools/eyelinux-visuals/CADENCE.md#focus--december-12)
verified the title hold, all 41 zoom images and the black exit. Native login
timing remains unmeasured. The [startup test](../native/boot/README.md)
also exercised the temporary assets across switch_root on an ARM guest.

## December 12 · M5 Max performance

**Measured on macOS.** With the [Seymour worker](../seymour/docs/qwen4-desk.md)
the longest event-loop stall on a 1,450-token lookup fell from 1,918 to 11 ms.
Default first text regressed from 1,918 to 2,060 ms. A 64-token sequence went
from 62.1 to 68.3 tokens/s after first text. Reusing only the built-in instructions
cut the warm copy task from 331 to 53 ms relative to recomputing at the same
boundary. This remains opt-in because other prompt splits have changed outputs.

**Verified on software Vulkan.** The two [new schedules](../benchmarks/eyelinux/vulkan/README.md)
combine down projection and expert mixing. They reduce dispatches from three
to two and avoid one 64 KiB write and read per block. The shared allocation
still reserves this space. All six schedules passed with generated and actual
layer-zero weights. Native speed and energy remain unknown.

**Ready for the same sitting.** The [comparison report](../benchmarks/eyelinux/README.md#same-machine-report)
pairs up to 20 controls, and the [idle experiment](../tools/eyelinux-hardware/README.md#how-much-does-polling-disturb-idle)
tests how much the measurement itself disturbs the machine. A separate
[encrypted handoff](../native/boot/research-lab.md) lets the owner investigate
selected Mac performance inputs on this same laptop while Linux is running.
The offline ARM guest recovered all 20 inputs and verified the shader set.
Four representative three-function queries resolved in the isolated tool.
The guest also verified movement through a 98% stall, all 196 ordered poses
and the matching black exit. Native login timing remains open.

## December 12 · Iris

**[Iris](../tools/eyelinux-visuals/README.md)** remains available with
`--film iris`. Seymour keeps the galaxy inside his outline. The two e’s
blink in the lowercase wordmark. Plymouth holds this title until the display
manager takes over. When enabled in the user session, the optional Quickshell
transition waits for Omarchy's bar and wallpaper, then zooms through the second
pupil. The 41 transparent images live outside the boot theme. An offline preview
simulates the desktop. Native presentation across login remains unverified.
Boot configuration, Desk and Waybar are unchanged.

## December 12 · First Light

**[First Light](../tools/eyelinux-visuals/README.md)** remains available with
`--film firstlight`. A white line follows the boot estimate around a
standing pixel portrait of Seymour. The first 40% draws the outline. The
galaxy, three eyes, double blink and title then run on their own clock.
The [Plymouth test](../tools/eyelinux-visuals/CADENCE.md#first-light--december-12)
checked all 196 poses, progress jumps and stalls in the ARM guest. Use
`rehearse.html` in a preview build to try different boot estimates locally.
The installed boot theme, Desk and Waybar stay unchanged.

## December 12 · Nocturne

**[Nocturne](../tools/eyelinux-visuals/README.md)** remains available with
`--film nocturne`. A blue titanium shell curves into two small horns around an inset
glass face. Seymour follows one passing light and blinks. At 960 × 540 the staged
theme is 11.74 MB on the Mac, down from 27.56 MB for Stargazer. The closing pose
arrives at 4.80 seconds. [Plymouth in the guest](../tools/eyelinux-visuals/CADENCE.md#nocturne--december-12)
verified playback, interruptions, prompt handling and timing under stalls.
All three previous films are still selectable. The alternate Desk and Waybar
portraits are a local design study. The installed avatar and real boot are unchanged.

## December 12 · Stargazer, Qwen4 and desktop idle work

**[Stargazer](../tools/eyelinux-visuals/README.md)** opens a constellation like
an eyelid. Seymour catches a star, tosses it over the lettering and winks as it
settles over the i. The Linux guest exercised all three films and built the packages
twice. With 640 ms of artificial stalls, the [new film](../tools/eyelinux-visuals/CADENCE.md)
reached the final pose in 6.026 and 6.022 s. The two refresh-count controls took
7.634 and 7.582 s. Boot settings are unchanged.

**[Document reuse](../benchmarks/results/macos-2026-12-12-eyelinux/README.md)**
cut median wall time for four related questions from 6.28 s to 1.92 s on AC,
including staging. Each of the 36 measured answers matched exactly.
Two pairs of whole-system energy trials in opposite orders used 66–69% fewer
joules per correct group than recomputing at the same split. The
[video analysis and Linux plan](eyelinux-evidence/qwen4-dec12.md) separate
task latency from published token rates. The opt-in command keeps state within
one invocation. It does not expose a shared cache to Desk.

**[Vulkan expert block](../benchmarks/eyelinux/vulkan/README.md)** passed the
CPU oracle with eight actual Qwen4 experts on the software Vulkan device. Grouping
the five submissions cut host waits from five to one. Fusion brought dispatches
down to three. The [new hardware probe](../tools/eyelinux-hardware/README.md) pairs
the GPU's admission counters with pressure and system power. The matched native
run remains part of the single future Linux session. The SSD trial now includes
random access advice. The three readers returned the same bytes in the VM.

**[Seymour](https://github.com/nickyrice04/local-llm-harness/commit/c4a9ec9af904c77ad7ac4f5b21b06b79d0cf12b9)**
now stops avatar ticks outside a visible engine dialog and pauses board polling
while hidden. In 56 simulated seconds behind another tab, callbacks from these
timers fell from 87 to zero. Physical wakeups and power savings need measurement.

## December 11 · first integrated build

**Measured on macOS.** [Qwen4 35B oQ8e](../benchmarks/results/macos-2026-12-11-eyelinux/qwen4/README.md)
generated 70.66 tok/s for one request and 174.36 tok/s across four synchronous lanes,
up from 45.53 and 173.69 with queued work alone. Padding the four-row stream gate
on single-token Metal calls cut whole-system energy per output by about 18% in
two AC comparisons. Active power rose. Keep the 23.04 GB n-gram table mapped from
the SSD. Before padding, a full RAM copy gained only 0.69 tok/s for one request.
The [optional reader](../benchmarks/eyelinux/qwen4/gather/README.md) speeds up
cached row assembly, with less than 1% observed change in generation.
The model scored 16/20 on the small
instruction suite. The same checkpoint answered two live requests through the
[Seymour preview](https://github.com/nickyrice04/local-llm-harness/blob/main/omarchy/README.md)
with outbound browser requests blocked. The preview is single-user, temporary and text
only. It clears its own state at shutdown. The immediate next accuracy test is a check
against an independent engine. Changing the length of the first prefill changed a
greedy output on the third token. Keep arbitrary prompt reuse disabled.
In the launcher's own MLX environment, single-request decoding rose from 45.38
to 69.96 tok/s. The 20 short answers matched across environments. The longer
synthetic token sequences diverged across runtimes. Compare like versions only.

**Confirmed in an ARM Linux VM.** The reader returned identical bytes to macOS on
2,048 selected rows of the real model over a read-only share. The native GPU was
unavailable. [Parallax and One Small Step](../tools/eyelinux-visuals/README.md)
played through Plymouth's script plugin in memory. The two full runs verified
121 and 213 poses respectively, with final holds, password prompts and questions.
Under 640 ms of artificial stalls, the [elapsed time adjustment](../tools/eyelinux-visuals/CADENCE.md)
reached the final visible Parallax pose at 4.83 s, against 6.19 s without it.
A second run gave 4.82 s and 6.24 s. Actual startup time remains unknown.

**Desktop and Team.** The optional Linux host showed three independent Qt clients
in a single Wayland window in the VM. Tab focus and resizing passed both with
Desk and with the third pane selected at startup. The installed Chromium also
rendered Desk inside this host with a synthetic backend and two Qt test clients.
On macOS, two local MCP test
clients used the generated Claude and Codex connections. The real 35B answered
a checklist task. An owner-approved handoff crossed to the other test client
and returned after separate review. Desktop apps, provider accounts, native
graphics and sign-in were outside these tests. Keep those checks in the planned
batch. No additional boot is needed for the VM tests.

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
the [suspend plan](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/native/power/j716c-suspend-plan.md) have passed.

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
