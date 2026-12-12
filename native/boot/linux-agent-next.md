# Next task for the Linux agent

## 2026-12-12-eyelinux-v10 · Focus and first native measurements

**Batch on hold until the owner chooses a Linux session.** Use the v10 session
already running, either the [one-start Focus trial](README.md) or normal v10.
Collect the hardware baseline, n-gram checks and desktop prerequisites during
that one visit. Never request a separate start for a missed film or Desk.

The older Touch ID task is on hold. Leave it, the Secure Enclave, speakers, boot, lid,
sleep, power controls, device firmware and package configuration untouched. No app or
model installation, updates, channel changes, external inference, game launches or restarts.

The owner moves between systems. When asked to check your next task, show and ask before
each command as in [the agent guide](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/native/boot/26b131-linux-agent.md). Use the separate Eyelinux checkout identified by the
[iLinux handoff](https://github.com/nickyrice04/ilinux/blob/main/native/boot/linux-agent-next.md).
Keep the session in the original agent and run the commands below from the Eyelinux root.
Skip any step the owner declines. The measurement suite needs no submodule or account.

```bash
cd ~/eyelinux && git rev-parse --short HEAD
test -r /usr/include/vulkan/vulkan.h && echo "SDK present" || echo "Check for headers"
```

**Startup observation.** Ask what was visible before login and when the desktop
appeared. Note the first pose, orange dot, any cuts or flashes, whether the
zoom ended on black and whether the first input worked. Keep login private.
Only check the flag and session result. Do not print the full command line,
touch the boot volume, replay the service or promote the trial.

```bash
if grep -Eq '(^| )eyelinux\.focus=1( |$)' /proc/cmdline; then
  echo "Focus trial"
  test -r /run/eyelinux/ready && echo "Assets ready" || echo "Assets missing"
  systemctl --user show eyelinux-focus.service -p LoadState -p Result -p ExecMainStatus -p ConditionResult
else
  echo "Normal v10"
fi
```

The marker and service result alone cannot prove presentation. A healthy
normal boot is fine for this batch. Stop for display or login faults.

**Only if the headers are missing**, offer the owner the following optional download before
the idle period. [Khronos Vulkan-Headers](https://github.com/KhronosGroup/Vulkan-Headers/tree/vulkan-sdk-1.4.363.0)
is a 3,416,321-byte source archive. This is the same tag and SHA-256 as the
[project VM build](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/virtualization/qemu/build-qemu-virgl.sh). The
[extractor](../../benchmarks/eyelinux/headers.py) verifies the pin before reading any
member and writes only C headers under the new results directory. No installation. If the
archive already exists, leave it in place. If declined, omit this step. The runner can still
measure power, CPU, memory and OpenGL without Vulkan development files.

```bash
cd ~/eyelinux && mkdir -p build/eyelinux && (
  set -eC
  f=build/eyelinux/vulkan-headers.tar.gz
  curl -q --proto '=https' -fsS --max-filesize 3416321 --max-time 60 \
    https://codeload.github.com/KhronosGroup/Vulkan-Headers/tar.gz/refs/tags/vulkan-sdk-1.4.363.0 > "$f"
  echo "4a078be12bef21cfebc09d878b77a63cff9d68f899254a0b00d0e37ef73e7f7e  $f" | sha256sum -c -
)
```

**Prepare.** Let startup activity finish. Stay on AC with the battery charged and the
internal screen only. Record brightness, refresh mode, charge state, energy settings and
whether any other applications are busy. No need to change settings to make numbers match.
If conditions differ, mark the results exploratory. Ask the owner to let the desktop sit for
two minutes, including the first 90 seconds of the run. The machine must stay awake.

**Run once, as the regular desktop user.** No sudo. The runner writes only a new subdirectory
inside build. It reads selected system state and measures power before waking the GPU.
A second [20-second sample](../../tools/eyelinux-hardware/README.md) in `idle.jsonl` records
interrupts, memory pressure, GPU counters and the limits the running driver actually advertises.
The runner then checks the kit’s two CPU and RAM binaries by hash, runs short tests and compiles the
GL test and, when the headers and tools are available, the Vulkan tests.
The [expert replay](../../benchmarks/eyelinux/vulkan/README.md) uses generated weights.
It compares separate, grouped and fused dispatches. Subgroup reductions and GPU timestamps
depend on driver support. The complete suite needs about
1 GiB free if llama-bench is present. Leave MLX_PYTHON unset for the first pass.

```bash
env -u MLX_PYTHON bash benchmarks/eyelinux/native.sh
```

If a check fails, a required dependency is missing or there is a GPU reset, display fault or thermal
warning, stop the tests. Never bypass a check or install a package to continue. Record the
last passing step, error category and measurements already obtained. A missing command or
unsupported extension is a finding. The runner checks the thermal service and controls
between phases. An absent optional CLI is a reported skip. A Vulkan query error or a
software renderer is a stop. It never requests a frequency change. A screen that sleeps or changes
brightness invalidates a comparison. Do not run the older automatic CPU ceiling sweep.

**Read the comparison before proposing changes.** The private run directory
contains [mac-comparison.json](../../benchmarks/eyelinux/README.md#same-machine-report).
Use its slowest relative metric to choose a follow-up, then check whether the
gap is relevant to real work. Inspect `expert-comparison.json` when available.
Compare recorded against separate submissions, then the two fusion steps.
These are live user-space alternatives. They require no system changes.
Check median, p95 and GPU time separately. Report a regression even when the
median improves. Do not infer full-model speed from a single projection.
Use the [Mac controls](../../benchmarks/results/macos-2026-12-11-eyelinux/README.md)
and [Mac observations](../../research/eyelinux-build.md#how-this-mac-apportions-work).
For an unresolved discrepancy, return a specific question with the workload and
measurements. Keep Apple binaries, private traces and decompiler output on macOS.

**After a successful run and cooldown**, optionally check how much monitoring
disturbs an otherwise stationary desktop. Keep AC, brightness and refresh fixed.
Allow a full minute untouched. Skip if the PSTR sensor is missing.

```bash
python3 -I -B tools/eyelinux-hardware/probe.py --seconds 20 --compare-idle
```

Check the [three windows](../../tools/eyelinux-hardware/README.md#how-much-does-polling-disturb-idle)
for interrupts and context switches per second. Only the outer windows sample
watts. No power ratio against macOS until the displays are matched.

**Desktop inventory.** Record whether the following optional desktop
components exist. Report names and presence only. Do not launch apps, access accounts,
edit settings or install missing parts. If a trusted copy of Seymour is already present,
its `python3 -I -B omarchy/host/start.py` preflight without `--open` also checks permissions.

```bash
for item in /usr/lib/qt6/bin/qml /usr/lib/qt6/qml/QtWayland/Compositor/qmldir \
            /usr/bin/chromium /usr/bin/claude-desktop /usr/bin/chatgpt; do
  if test -r "$item"; then echo "${item##*/} present"; else echo "${item##*/} absent"; fi
done
```

If a C compiler and Python development headers are available, build the optional
[n-gram reader](../../benchmarks/eyelinux/qwen4/gather/README.md) in a fresh private
directory. The generated test needs no model. Return the Python and native medians,
byte count and match verdict. A mismatch stops the trial.

```bash
q=benchmarks/eyelinux/qwen4
g=$(mktemp -d build/eyelinux-gather.XXXXXXXX) &&
  python3 -I -B "$q/gather/build.py" "$g" &&
  python3 -I -B "$q/gather/bench.py" "$g" --reps 5
```

**Real data, if available.** Check only whether the exact verified oQ8e dataset already
exists at the Linux path below. The Mac copy stays on macOS. Do not mount another volume,
transfer or download weights for this task. If absent, record the native SSD trial as skipped.
If already verified and present, offer this optional read-only comparison after cooldown.
All three readers must agree on output hashes and index hashes
and match the [Mac run](../../benchmarks/results/macos-2026-12-11-eyelinux/qwen4/README.md).
Return the first gather, repeat median, fault counts and a match verdict. Record whether the
table was already cached if known. Do not clear any system cache.

```bash
m=build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp
if test -f "$m/model.safetensors.index.json"; then
  python3 -I -B benchmarks/eyelinux/qwen4/residency.py "$m" &&
  python3 -I -B benchmarks/eyelinux/qwen4/lexbench.py "$m" --mode mmap &&
  python3 -I -B benchmarks/eyelinux/qwen4/lexbench.py "$m" --mode pread
else
  echo "No verified local dataset. Skip the native SSD trial."
fi
```

Only after all three readers and the generated test passed, with the verified data present,
compare the packed reader on the same input. It should return the same bytes.

```bash
python3 -I -B "$q/gather/bench.py" "$g" --model "$m" --reps 5
```

**Return compact notes** with the task ID, checkout revision, start and end UTC times, and

- normal v10 or Focus, observed startup sequence and handoff result if applicable
- largest relevant Mac comparison gap, optional idle experiment and one follow-up question
- kernel, graphics versions, power and panel conditions, changed fields and the two module checks
- PSTR mean, median, low, high and sample count, PDBR, PHPC and largest other rails, idle driver
  and mean cores per idle state. Never add overlapping rail values
- AVD binding, ALS input, sleep modes, matrix extension and feature, available tools
- CPU FMA rates at 1, 6, 12 and 18 threads, 18-thread STREAM triad, hotspot and cap range
- `idle.jsonl` GPU admission limits, refusals, interrupts, major faults and stall time if available
- `experts.jsonl` storage range and heap budget, then host and GPU medians per schedule,
  both host p95s per pair, relative error and any unavailable features. This is one routed block, measured in microseconds
- correctness and median times for 4/8 bits at 1/32 lanes, Vulkan FMA and submit time,
  GL renderer, draws, uploads, fill and readback
- llama.cpp build and backend, prompt 512 and 2048, generation 128 if available. Give a reason for
  each skipped test. An unmatched engine build stays exploratory
- Qt Wayland and app availability, n-gram checks, first and repeated access times if available

Use section 5 of [the guide](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/native/boot/26b131-linux-agent.md#5-notes-and-logs-for-the-macos-agent) for the owner's
approved notes transfer only. Do not copy raw logs into notes, include personal paths, devices,
IDs, weights, calibration, credentials or model outputs, or change any other EFI content.
The owner returns to macOS and uses the existing logs collector. No other task carries over.
