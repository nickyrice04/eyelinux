# Idle buzz comparison

**Observed on Linux v10.** A faint sound near the keyboard was present when
speaker playback was closed, the protection lease had been released for more
than 24 minutes and both fans read zero. The processed microphone showed a
repeatable AC association around 5.86 kHz across AC, battery and AC. The shared
enable line was still asserted. A speaker wake-up cannot explain all those
observations. Neither the location of the sound nor a link between the measured
tone and the perceived one has been established. The microphone circuit can
also pick up interference.

Leave speaker protection and tuning alone. These checks never play sound,
route a stream to the speakers or change system settings. Stop for a new
rattle, pop or fault. Keep any troubleshooting of playback separate.

## Compare on macOS

Keep the first comparison close to the Linux setup. Use the same charger,
cable and port. Keep the Mac and adapter in the same positions, with the
same brightness, displays and peripheral connections. Close media apps and
let the machine cool and settle. Avoid switching loads or touching the case
while listening. Use a quiet room without conversation.

From the project root run the following in your own Terminal.

```sh
bash tools/audio/Compare.command --guided
```

For each step press Return when the indicated power source is connected.
Listen quietly while the computer settles and the microphone measures for
ten seconds. Rate the sound by ear after the microphone stops. There is
no test tone. This runs AC, battery, then the original charger. For a
listening-only or alternative adapter comparison, use the manual menu.

```sh
bash tools/audio/Compare.command
```

1. Choose **1** for the usual AC supply, battery, then the original supply.
   Choose **l** to listen only or **m** for the optional microphone comparison.
2. Wait at least 15 seconds after each power change. Listen near the keyboard
   with the microphone off before each step. Rate the buzz 0–3 from the same
   position. If background noise intrudes or the setup changes, quit with
   **q** at a prompt or **Ctrl-C** during the measurement.
3. In microphone mode, **y** authorizes that step. macOS may ask for
   microphone permission. Each step uses the built-in microphone for about
   ten seconds. Do not grant access if you prefer listening only.

The program checks the reported supply before and after each measured
interval and polls it during capture. It cannot identify which AC adapter
you used. Each run builds locally in a fresh, ignored `build/audio.*`
directory. Only ratings and, if requested, frequency summaries go to
`result.json`. The launcher writes a small status file. No audio files,
device identifiers, or application lists are saved.

## What to change if AC is louder

Try **2** for a second comparison with AC throughout. Vary one factor
in the middle step. First try moving the adapter away from the desk surface
while leaving the computer and cables in place as far as practical. For
another test, substitute a known compatible adapter while keeping the same
cable and port. Apple's [power adapter guide](https://support.apple.com/en-us/109509)
lists the 140 W USB-C adapter and USB-C to MagSafe 3 cable for this Mac family.
Restore the original setup for the last step.

If the alternate setup sounds quieter than **both** controls, repeat on
Linux. If reproducible, keep the quieter arrangement. If only the meter
changes, the audible benefit remains unknown. Battery operation during
quiet work is a temporary option if listening confirms an improvement.
Avoid EQ, a notch filter, a continuous silent stream or a change to amplifier
timings for this idle symptom.

## Linux follow-up

Use the same sequence and listening position. Before a listening interval,
let the power source settle for at least 15 seconds. As the normal user
from the Eyelinux checkout, run once per interval using the matching supply.

```sh
python3 -I -B tools/audio/linux_idle.py ac
```

Use `battery` for a battery interval. For an alternate adapter trial use
`ac` in all three steps. Keep the microphone off. Listen while it runs and
record only a 0–3 score and whether the interval passed. The probe checks
power once per second, the existing supervisor and user helper, and whether
the helper's most recent logged state stayed idle for 15 seconds. It uses
the [current user unit invocation](https://www.freedesktop.org/software/systemd/man/latest/journalctl.html)
and [speakerguardd session reports](https://github.com/aurora-silicon/speakerguardd/blob/5144ca722ba007bace65991f79718b6e03bae859/packaging/session/speakerguardd-session).
A missing report, unsupported journal query, playback or power change
invalidates the sample. Skip it. Do not elevate privileges. An unchanged log
cannot rule out an analog source or prove the state of individual circuits.

## Interpretation and tests

The Mac meter uses [AVFoundation audio buffers](https://developer.apple.com/documentation/avfoundation/avcaptureaudiodataoutput)
and selects one built-in input after [explicit authorization](https://developer.apple.com/documentation/avfoundation/requesting-authorization-to-capture-and-save-media).
It rejects missing or ambiguous inputs, unsupported formats, discontinuities
larger than three samples, clipping and digital silence. It processes 48 kHz
mono float samples in four 2.5-second blocks. Each drops the first 0.5 seconds.
Eight non-overlapping 12,000-sample symmetric Hann windows remain. The
Goertzel recurrence evaluates only the 60, 5856, 5860 and 5864 Hz DFT bins.
Power is twice the squared bin magnitude divided by the squared window sum.
For each block take median power per bin, sum the middle band's three powers
before conversion to dB, then take the median of four block dB values per
metric. The instrument displays each interval and the mean of the two control
levels in dB minus the middle level.

Check whether **both** controls agree with the direction of the change. The
60 Hz bin is a separate reference. Compare changes within each operating
system. Different microphone processing and gain prevent absolute acoustic
comparisons. Digital dBFS values alone cannot establish perceived loudness.

Offline checks from the checkout root use synthetic data only.

```sh
python3 -I -B -m unittest discover -s tools/audio
bash tools/audio/Compare.command --self-test
```

For an extra native callback check on macOS, use the following.

```sh
umask 077
work=$(mktemp -d "$PWD/build/audio-test.XXXXXXXX")
export TMPDIR="$work" CLANG_MODULE_CACHE_PATH="$work/clang"
clang -O2 -Wall -Werror -fobjc-arc -framework AVFoundation -framework Foundation \
  -framework CoreMedia -framework IOKit -framework CoreAudio \
  tools/audio/test_buffers.m -o "$work/fixtures"
"$work/fixtures"
```
