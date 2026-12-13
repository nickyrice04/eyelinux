# Comparing battery use on the same M5 Max

[December 13 measurements](../../results/macos-2026-12-13-battery/README.md) ·
[AC tests and short desktop crossover](../README.md) ·
[Linux session checklist](../../../native/boot/linux-agent-next.md)

The 90-minute reference includes the open desktop, a local article, silent
video, short builds, local inference, a CPU/GPU service test and recovery.
On the Linux desktop a previous visit found a 90-second dimmer and five-minute
lock. Use the separate one-minute observations below. Preserve those policies.
No new installation, model transfer, startup changes or second Linux boot
are needed. A minute of work can expose a performance gap. It cannot establish
battery life or thermal equilibrium.

## Linux visit

1. Start on AC after the normal health checks, offline tests and the relevant
   [matched pilot](../README.md). Ask the owner before each group. Use the
   same internal display, input devices, Ethernet and desktop. Note the panel
   mode, brightness, ambient light, open windows and power policy. The same
   brightness percentage can produce different luminance. Record any difference.
   Avoid unrelated work. Never change the desktop, idle timer or thermal service.
2. For the mixed period, first verify the full Vulkan build, checksums and the
   same one-worker, four-chain condition on AC. If unavailable, skip this period.
   A CPU-only fallback cannot reproduce the work. The build period requires the
   ordinary system compiler and the existing matched scratch directory.
3. The two visual periods are optional. They use a separate
   [WebKitGTK window](webkit_linux.py) with an
   [ephemeral session](https://api.pygobject.gnome.org/WebKit-6.0/class-NetworkSession.html)
   and a [message handler](https://api.pygobject.gnome.org/WebKit-6.0/class-UserContentManager.html)
   for the fixture's numeric frame counts. Require an existing trusted Wayland
   session, GTK 4, WebKit 6 and Python GI. Skip missing dependencies. For
   video only, while on AC, use the exact approved FFmpeg 9.0.2 and x264
   b35605a build. Generate the silent source in the project. A digest mismatch
   blocks the video comparison. Leave the file and the drivers alone.

```bash
cd ~/eyelinux
python3 -I -B benchmarks/match/test_battery.py
```

Optional dependency check for the visual periods, followed by optional video preparation on AC.

```bash
python3 -I -B -c 'import gi; gi.require_version("Gtk", "4.0"); gi.require_version("WebKit", "6.0"); from gi.repository import Gtk, WebKit'
python3 -I -B benchmarks/match/battery/prepare.py
```

4. Ask the owner to unplug only the charger. Confirm battery operation,
   charge of at least 50%, the thermal daemon, an awake panel and a cool
   machine. Each command starts **one** new period with eight seconds to settle,
   60 measured seconds and a two-second tail. Use an ordinary user. The owner
   starts each from a freshly active desktop. Run commands separately and wait
   for cooldown. Avoid parallel tests, input simulation or sleep inhibition.
   Stop on a source change, dimming, lock, display or thermal issue. If
   anything interrupts a period, treat it as invalid even if the utility exits
   successfully. Preserve the raw folder and use a new label to repeat.

```bash
cd ~/eyelinux
python3 -I -B benchmarks/match/battery/short.py quiet quiet-b1
```

For a first comparison, try quiet, build, build, quiet in that order. Give
the second build and quiet observations distinct labels. Use a second
counterbalanced block before attributing a change to an optimization.

```bash
python3 -I -B benchmarks/match/battery/short.py build build-b1
```

Only if their AC checks succeeded, try the relevant periods separately.
Repeat each in reverse order with fresh labels. The article and video need a
visible 1440 × 810 CSS viewport at 2× scale. If the compositor or browser
cannot provide that geometry, document the mismatch and skip the visual pair.
Each short window includes 55 seconds of the fixture, allowing time to open and
close it. A frame callback records a browser event. Use separate presentation
feedback for the physical panel. No video decoder backend is assumed.

```bash
python3 -I -B benchmarks/match/battery/short.py mixed mixed-b1
python3 -I -B benchmarks/match/battery/short.py web web-b1
python3 -I -B benchmarks/match/battery/short.py video video-b1
```

5. Ask the owner to restore the original power source after the visit or
   a stop. Confirm AC before resuming any AC work. Let charging and temperature
   settle. Keep the files in ignored `build/match/raw`. To recompute one
   observation and to compare two or more distinct repetitions of one condition
   from the same Linux session, use these commands with the actual labels.

```bash
python3 -I -B benchmarks/match/battery/short.py report build/match/raw/quiet-b1
python3 -I -B benchmarks/match/battery/compare.py build/match/raw/quiet-b1 build/match/raw/quiet-b2
```

The comparison prints Linux minus macOS in each measure's own units. Check
the Linux range against the [reference intervals](../../results/macos-2026-12-13-battery/summary.json).
Quiet, reading and playback have a second measure for seconds 8–48 of each
minute to reduce launch effects. The 60-second energy includes launch, work
and rest. Each build minute has two four-program builds and two checked STREAM
runs. Mixed minutes have 45 seconds of verified work, with the remainder for
launch, cleanup and rest. Compare the p99 in microseconds, late or skipped
fraction, serviced work and CPU blocks per second together. Confirm that
a lower-power candidate delivers comparable work and correct output. Repeat
in both orders and keep adverse outcomes. Consecutive Mac periods share the
same boot and workload history. A short Linux period can start colder.

The MLX text path has no validated Linux equivalent here. Keep it separate
until an approved Linux backend uses the same weights, token IDs, split and
generation protocol. Do the existing synthetic expert, queue and prefix
experiments on AC. Do not substitute different weights or claim inference
parity from an operator microbenchmark.

## Reproducing the 90-minute Mac observation

Use the earlier [Mac preparation](../MAC.md) and [offline model checks](../../eyelinux/qwen4/README.md).
This requires the previously verified local checkpoint and Python environment.
No script downloads a model. Use a quiet measurement window, no other
benchmarks and only the owner's permission for the display and physical charger.
Set `MLX_PYTHON` and `QWEN4_MODEL` to the already verified local paths. From
the project root on AC, build the existing matched programs and stage the
two test windows' inputs.

```bash
umask 077
b=benchmarks/match
z="$PWD/build/match/battery90"
export TMPDIR="$PWD/build/match/tmp" CLANG_MODULE_CACHE_PATH="$PWD/build/match/clang-cache"
mkdir -p "$z" "$TMPDIR"
bash "$b/build.sh"
cp "$PWD/build/match/bin/meter" "$z/meter"
clang -fobjc-arc -Wall -O2 "$b/battery/browser.m" -framework Cocoa -framework WebKit -o "$z/browser"
caffeinate -i python3 -I -B "$b/battery/prepare.py"
```

Leave Ethernet connected and start with at least 80% after verifying
the charger is disconnected. Keep the lid open. The process-scoped display
and idle assertions end when the command exits. Use a fresh simple label.
The existing team quiet lock also applies. Reconnect after completion or a
stop. Recompute the aggregate report locally.

```bash
caffeinate -di python3 -I -B "$b/battery/journey.py" run1 --python "$MLX_PYTHON" --model "$QWEN4_MODEL"
python3 -I -B "$b/battery/study.py" "$z/run1" --minutes
```

The live guard checks power supply, charge, panel, thermal state, sample
freshness and system power every second. It stops at 85 °C on TCMb, serious
thermal state, charge under 40%, unknown readings or a changed power source.
Sampling cannot prevent an overshoot between readings. A failed or skipped
worker invalidates the complete comparison. The controller preserves subsequent
time slots when a worker fails and the live guards remain healthy.

The study integrates the instantaneous system-power channel (PSTR) by
linear interpolation at the exact phase boundaries. CPU, GPU, DRAM and
display signals can overlap. Never add these counters to system power.
The pack estimate uses the product of voltage and discharge current. The
gauge can hold the same value for many seconds. The report suppresses this
cross-check when current is missing, changes fewer than three times or
reverses. Treat the changes in reported charge as coarse observations.
Only publish reviewed aggregates. The traces, program output, local times,
binaries, temporary movies and models stay private.
