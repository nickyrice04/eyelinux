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
[desktop guide](https://github.com/nickyrice04/local-llm-harness/blob/95bdb8fdf9db1a2d5a98b5a0d0457fa648ef225d/omarchy/README.md)
before enabling any services. To see the boot film with Python 3 and a C compiler,
run the following from the root on macOS or Linux. Use a fresh output path.

```sh
python3 -I -B tools/eyelinux-visuals/build.py build/parallax
```

Open `build/parallax/preview.html` locally to play or scrub the 126 frames.
The preview leaves boot settings untouched. Select `--film waddle` with a
different directory for **One Small Step**.

## What lives here

| Area | Source and evidence |
| --- | --- |
| Visuals | [Parallax, Observatory and the Plymouth handoff](tools/eyelinux-visuals/README.md) and [timing under stalls](tools/eyelinux-visuals/CADENCE.md) |
| Local AI | [Qwen4 35B decoder](benchmarks/eyelinux/qwen4/README.md), [SSD-backed n-gram reads](benchmarks/eyelinux/qwen4/gather/README.md), [quality checks](benchmarks/eyelinux/quality/README.md) and [Vulkan tests](benchmarks/eyelinux/README.md) |
| Desktop | [Seymour source](seymour), [Linux window host](https://github.com/nickyrice04/local-llm-harness/tree/95bdb8fdf9db1a2d5a98b5a0d0457fa648ef225d/omarchy/host) and [Team tools for Claude Desktop and Codex](https://github.com/nickyrice04/local-llm-harness/blob/95bdb8fdf9db1a2d5a98b5a0d0457fa648ef225d/docs/team.md) |
| Power and packages | [Idle survey, light sensor and video experiments, update rehearsal](tools/eyelinux/README.md) |
| Applications | [App importer](tools/eyelinux-import/README.md) and [game frame and energy comparisons](benchmarks/eyelinux/games/README.md) |
| References | [Hardware-matched sources and study limits](research/eyelinux-evidence/README.md) and [project plan](research/eyelinux-plan.md) |

## Results and limits

[Measured on macOS with AC power](benchmarks/results/macos-2026-12-11-eyelinux/qwen4/README.md).
The 8-bit decoder reached 70.66 output tokens/s for one request and 174.36
combined across four. The separate Desk runtime reached 69.96 for one.
The short suite scored 16/20. Changing the prompt split or runtime can change
generated tokens. The prototype uses at most 2,048 positions, including replies.
Full native Linux measurements are pending.

The ARM guest exercised both Plymouth films, package builds, mapped model reads,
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
