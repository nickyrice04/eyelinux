# Eyelinux

Performance and desktop customization for native Linux on Apple silicon. The
reference machine is a 16-inch M5 Max MacBook Pro running Omarchy on Arch Linux
ARM, with a 40-core GPU and 128 GB of unified memory.

[iLinux](https://github.com/nickyrice04/ilinux) gets Linux running on the hardware.
It owns the kernel, boot chain, installation, drivers and recovery. **Eyelinux**
starts with that working system and asks how fast, efficient and pleasant it can be.
[Seymour](https://github.com/nickyrice04/local-llm-harness) supplies the optional
AI workspace. These repositories share a test machine and have separate release cycles.

[Build report](research/eyelinux-build.md) · [Measurements](benchmarks/results/macos-2026-12-11-eyelinux/README.md) · [Native test checklist](native/boot/linux-agent-next.md)

## Try it from source

A regular clone contains the experiments. Add the pinned Seymour submodule for
the complete desktop source. Neither command installs software or downloads a model.

```sh
git clone --recurse-submodules https://github.com/nickyrice04/eyelinux.git
cd eyelinux
```

For an existing clone, use `git submodule update --init seymour`. Check the
[desktop guide](https://github.com/nickyrice04/local-llm-harness/blob/deebd0af10a79742cbdbb2b4bf77c68c4765159f/omarchy/README.md)
before enabling any services. To see the boot film with Python 3 and a C compiler,
run the following from the root on macOS or Linux. Use a fresh output path.

```sh
python3 -I -B tools/eyelinux-visuals/build.py build/focus
```

Open `build/focus/rehearse.html` to try **Focus**. Drag the boot estimate to trace
a pixel eye. At 40% the outline closes and a violet galaxy fills the iris.
A tiny orange Seymour vaults across the letters to dot the i. Select **Pause before zoom**
to hold the title, then **Zoom in** to enter the black center of the eye.
Use `build/focus/preview.html` to inspect all 241 frames. Neither player changes
startup settings. To see an earlier film, use a fresh directory and add
`--film iris`, `--film firstlight`, `--film nocturne`, `--film stargazer`, `--film parallax` or
`--film waddle`.

**Boot design complete.** The orange cut is final. The separate
[one-start trial](native/boot/README.md) uses the existing v10 kernel,
keeps normal v10 as the default and leaves real display timing for the native batch.

## What lives here

| Area | Source and evidence |
| --- | --- |
| Visuals | [Focus, Observatory and the Plymouth handoff](tools/eyelinux-visuals/README.md) and [timing under stalls](tools/eyelinux-visuals/CADENCE.md) |
| Input and sound | [Temporary trackpad comparisons](tools/trackpad/README.md) and [idle buzz checks](tools/audio/README.md) |
| Local AI | [Qwen4 35B decoder](benchmarks/eyelinux/qwen4/README.md), [SSD-backed n-gram reads](benchmarks/eyelinux/qwen4/gather/README.md), [quality checks](benchmarks/eyelinux/quality/README.md) and [Vulkan tests](benchmarks/eyelinux/README.md) |
| Desktop | [Seymour source](seymour), [Linux window host](https://github.com/nickyrice04/local-llm-harness/tree/deebd0af10a79742cbdbb2b4bf77c68c4765159f/omarchy/host) and [Team tools for Claude Desktop and Codex](https://github.com/nickyrice04/local-llm-harness/blob/deebd0af10a79742cbdbb2b4bf77c68c4765159f/docs/team.md) |
| Power and packages | [Idle survey, light sensor and video experiments, update rehearsal](tools/eyelinux/README.md) |
| M5 Max comparison | [AC reference](benchmarks/results/macos-2026-12-12-match/README.md), [90 minutes on battery](benchmarks/results/macos-2026-12-13-battery/README.md) and [short Linux comparisons](benchmarks/match/battery/README.md) |
| Applications | [App importer](tools/eyelinux-import/README.md) and [game frame and energy comparisons](benchmarks/eyelinux/games/README.md) |
| References | [Hardware-matched sources and study limits](research/eyelinux-evidence/README.md) and [project plan](research/eyelinux-plan.md) |

## Results and limits

[Measured on macOS with AC power](benchmarks/results/macos-2026-12-11-eyelinux/qwen4/README.md).
The 8-bit decoder reached 70.66 output tokens/s for one request and 174.36
combined across four. The separate Desk runtime reached 69.96 for one.
The short suite scored 16/20. Changing the prompt split or runtime can change
generated tokens. The prototype uses at most 2,048 positions, including replies.
Full native Linux measurements are pending.

[Four questions about one document](benchmarks/results/macos-2026-12-12-eyelinux/README.md)
took 6.28 s with independent prefill and 1.92 s with explicit reuse on the Mac.
The [video analysis](research/eyelinux-evidence/qwen4-dec12.md) explains the workload.
The [Vulkan experiment](benchmarks/eyelinux/vulkan/README.md) checks eight real experts
against an FP64 reference. [GPU memory planning](tools/eyelinux-hardware/README.md)
uses limits observed on v10. Both need native performance measurements.

The [Seymour worker](seymour/docs/qwen4-desk.md) reduced the longest event-loop gap
during a long lookup from 1,918 to 11 ms. Its first text arrived 142 ms later.
Instruction reuse is opt-in. The Linux batch now produces a
[same-machine comparison](benchmarks/eyelinux/README.md#same-machine-report)
using the checked-in numbers. For local investigation, the owner can also
transfer selected Mac inputs and tools in a [private encrypted archive](native/boot/research-lab.md).
See [the Linux session brief](native/boot/session-brief.md) for the order of work.

The ARM guest exercised all seven Plymouth films, package builds, mapped model reads,
software Vulkan and a Wayland window with Chromium and two test clients. Real
desktop accounts and hardware rendering still need verification. Team is opt-in.
Keep the working system intact during evaluation. No installer runs from this README.

## Check the build

```sh
tools/check.sh
```

The offline host checks use Bash, Python 3.11+ with development headers and a C
compiler. Set `PYTHON` to select an interpreter. The checks exercise synthetic data
and compare recorded trials. Optional vocabulary tests need a verified checkpoint.
On the original lab Mac, [tools/vm-check.sh](tools/vm-check.sh) uses the existing
sibling iLinux lock and prepared ARM VM to run [job 115](virtualization/jobs/115-eyelinux/run.sh).
The VM assets and live machine configuration are private.

## Repositories and licensing

The [MIT license](LICENSE) covers the Eyelinux sources. Shared benchmark sources
came from [iLinux at the v10 inventory](https://github.com/nickyrice04/ilinux/tree/c664834ee277ef168571816c7345fa4c05547711).
The subsequent Eyelinux changes were replayed here with the hardware history
kept in iLinux. The Seymour submodule retains its own AGPL-3.0-or-later license.
Checkpoints, third-party applications, private calibration and Apple binaries
are excluded. The project is independent of Apple, Asahi Linux and Omarchy.
