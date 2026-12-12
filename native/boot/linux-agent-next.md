# Next task for the Linux agent

## 2026-12-11-eyelinux-v10 · first native measurements

The older Touch ID task is on hold. Leave it, the Secure Enclave, speakers, boot, lid,
sleep, power controls, device firmware and package configuration untouched. No app or
model installation, updates, channel changes, external services, game launches or restarts.

The owner moves between systems. When asked to check your next task, show and ask before
each command as in [the agent guide](26b131-linux-agent.md). Start with the existing checkout.

```bash
git -C ~/ilinux pull --ff-only
cd ~/ilinux
```

**Prepare.** Use the existing default v10 start. Stay on AC with the battery charged and the
internal screen only. Record brightness, refresh mode, charge state, energy settings and
whether any other applications are busy. No need to change settings to make numbers match.
If conditions differ, mark the results exploratory. Ask the owner to let the desktop sit for
two minutes, including the first 65 seconds of the run. The machine must stay awake.

**Run once, as the regular desktop user.** No sudo. The runner writes only a new subdirectory
inside build. It reads selected system state and measures power before waking the GPU. It
then compiles the two Vulkan tests and the GL test with existing tools. It needs about
1 GiB free if llama-bench is present. Leave MLX_PYTHON unset for the first pass.

```bash
env -u MLX_PYTHON bash benchmarks/eyelinux/native.sh
```

If a check fails, a dependency is missing or there is a GPU reset, display fault or thermal
warning, stop the tests. Never bypass a check or install a package to continue. Record the
last passing step, error category and measurements already obtained. A missing command or
unsupported extension is a finding. The runner checks the thermal service and controls
between phases. It never requests a frequency change. A screen that sleeps or changes
brightness invalidates a comparison. Do not run the older automatic CPU ceiling sweep.

**Return compact notes** with the task ID, checkout revision, start and end UTC times, and

- kernel, graphics versions, power and panel conditions, changed fields and the two module checks
- PSTR mean, median, low, high and sample count, PDBR, PHPC and largest other rails, idle driver
  and mean cores per idle state. Never add overlapping rail values
- AVD binding, ALS input, sleep modes, matrix extension and feature, available tools
- correctness and median times for 4/8 bits at 1/32 lanes, Vulkan FMA and submit time,
  GL renderer, draws, uploads, fill and readback
- llama.cpp build and backend, prompt 512 and 2048, generation 128 if available. Give a reason for
  each skipped test. An unmatched engine build stays exploratory

Use section 5 of [the guide](26b131-linux-agent.md#5-notes-and-logs-for-the-macos-agent) for the owner's
approved notes transfer only. Do not copy raw logs into notes, include personal paths, devices,
IDs, weights, calibration, credentials or model outputs, or change any other EFI content.
The owner returns to macOS and uses the existing logs collector. No other task carries over.
