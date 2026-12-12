# Eyelinux on v10

**Built, uninstalled.** These tools never mount EFI, deploy firmware, change boot policy,
load a driver, suspend the machine or change a package repository. The package puts the
guard in a **non-active** example directory. Its installation by itself would not protect
an update.

## First observations

[The Linux agent task](../../native/boot/linux-agent-next.md) runs the survey before GPU work.
A standalone run uses `python3 -I -B tools/eyelinux/survey.py`. It reads the configured sleep and
lid policy through systemd-analyze, checks that both module trees and the cleanup mask remain,
compares power and panel settings at each end, samples SMC rails once per second for 65 seconds
and computes how many cores were in each reported idle state on average. Drivers may omit
counters. No reported idle state does not prove spinning. Activity outside the measurement
window, display settings, charging and background work matter. Vulkan discovery runs **after**
the interval. Seeing a cooperative matrix extension alone is insufficient evidence that the
feature is enabled. The VM listed it with the feature false.

**Observed in the private v10 log**, boot of December 11 at 17:27 UTC, kernel 7.3.0-1-58-ARCH.
The decoder probe returned ENOENT, the sensor requested calibration and a power controller
reported a pending sync for AVD. Several unrelated controllers also had pending syncs.
**Hypothesis.** The missing decoder firmware may keep a power domain awake. Test AVD alone
with matching idle and playback windows before changing the ALS input. First check whether
the pending sync persists past boot. Do not remove idle=nop on the strength of the command
line. Earlier [kernel notes](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/native/boot/26b131-usb1-omarchy-kit-v8.md) describe an
override after probe. Follow the existing [suspend plan](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/native/power/j716c-suspend-plan.md)
only under a separately approved, attended trial. Keep the lid policy disabled.

## Private firmware inputs

- The [Aurora v10 release](https://github.com/aurora-silicon/alarm-aurora/releases/tag/testing-20261210.1)
  lists avd-fw-0.1.aurora4-2-aarch64.pkg.tar.xz. We verified the 23,400-byte package against
  the release manifest already held with v10. [Aurora avd-fw](https://github.com/aurora-silicon/avd-fw)
  is MIT. Only the regular 73,728-byte v5-t2 member matching both pins is accepted.
- [Aurora's collector](https://github.com/aurora-silicon/aurora-installer/blob/00b0966fe42b47c57d8d08574d29ef8019a8c57f/macOS/Sources/AuroraAppleInstaller/NativeAmbientLightInputs.swift)
  identifies the calibration under the als service. We observed one 193-byte record on this Mac.
  Size and uniqueness check transport only. Never commit this per-machine file or its digest.
  [The driver notes](https://github.com/aurora-silicon/linux/blob/a6ea652fb1709ad2bb7b9cebeea10ff5bb19a9b0/Documentation/iio/apple-aop-als.rst)
  distinguish the processed IIO reading from an actual report count.

On the original Mac, to check both existing inputs from the repository root

```bash
python3 -I -B tools/eyelinux/peripherals.py --sensor --archive build/eyelinux/avd/avd-fw-0.1.aurora4-2-aarch64.pkg.tar.xz
```

Adding `--stage` creates a new private subdirectory under ignored build/eyelinux. It does
not deploy the files. A later approved trial must preserve the current driver and root
fallback, allow the owner to reverse each input independently and verify the kernel request
path. Test a known local silent video, frame counts, decoded output and VA-API use before
claiming hardware decode. A loaded module is insufficient.

After calibration is independently verified, `python3 -I -B tools/eyelinux/backlight.py` prints
readings and suggestions only. Check response in dim and bright rooms without covering the
sensor for extended periods. The explicit `--apply` option is for a separate attended test,
up to 300 seconds. It requires existing permission on apple-panel-bl. It smooths the target,
allows faster brightening than dimming, and yields to a manual change for five minutes.
It restores the initial value on normal exit without override. It cannot ensure restoration
after a forced kill. The initial curve is a hypothesis, not measured comfort or battery life.

## Build and verification

The [VM wrapper](../vm-check.sh) needs two sibling directories on the Mac.
`ilinux-publish` supplies the shared VM lock and `apple-silicon-linux-research`
supplies the existing disposable ARM guest. Run from the Eyelinux checkout root.

```bash
tools/vm-check.sh
```

The wrapper prints a fresh directory under `build/` for each run. It checks both
the completion marker and the final `exit=0` in `job/out/run.log` inside that directory.
[Job 115](../../virtualization/jobs/115-eyelinux/run.sh) runs tests, verifies the same GGUF checksum as macOS, runs the
routed shader against software Vulkan in correctness-only mode, builds three packages with
makepkg, and tests the example [ALPM hook](00-eyelinux-guard.hook) in a disposable scratch
root. [ALPM hook syntax](https://man.archlinux.org/man/alpm-hooks.5.en) supports both package
and path triggers. A harmless control package must install and both conflicts must fail before
writing files. It never uses the live package database for these transactions.

The guard is a partial veto. It cannot cover arbitrary maintainer scripts, Omarchy migrations,
channel changes or direct writes, and has no rollback service. **Keep updates disabled.**
Before any real update, rehearse the actual dependency set on a throwaway copy, verify the
audio profile, speaker guard, modules, overlays, settings and snapshots, and qualify a
separate one-time boot candidate. No hook here authorizes an update.
