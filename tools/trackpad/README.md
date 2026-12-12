# M5 Max trackpad comparison

The first native comparison is a **temporary Hyprland trial**. It keeps the
installed MTP transport, Apple firmware, haptics driver and libinput. There is
no replacement kernel module, login change, installation or persistent edit.
The trial uses the normal account. Never run any of these commands as root.

## Before leaving macOS

In a private owner Terminal, from the Eyelinux repository, read the short
tuning code. Keep it off chat and Git. No copy of a Mac driver is needed on
Linux. The code encodes five rounded response parameters and a typo check.
It contains no secret or hardware identifier.

```sh
python3 -I -B tools/trackpad/mac.py
```

Optionally measure your own pointer travel. Use the built-in panel alone,
a ruler alongside the pad and the same browser or Terminal setup on both
systems. The meter takes two cursor positions per deliberate 20 mm stroke,
in response to Return. It keeps no coordinates or files. Write down the
median and range for the three slow and three quick strokes, as percentages
of the screen width. Timing is approximate. Repeat with equal care on Linux.

```sh
python3 -I -B tools/trackpad/meter.py
```

## One native Linux session

1. Use the internal display alone. Disconnect external pointers. Leave the
   keyboard, display mode and any settings alone during the comparison. Run
   the read-only check from `~/eyelinux` and compare the existing values with
   the last sitting. Check physical click, focus on click, typing suppression,
   scroll factor 0.26 and sensitivity −0.25. A device-specific override can
   mask a global value. Stop if the check reports a mismatch or the device
   has a custom profile. The check also reads selected public haptic controls
   if available. Record whether the host press mode is enabled. Linux pressure
   thresholds and Mac preference indices have different units. Never write
   those values into the other system.

   ```sh
   python3 -I -B tools/trackpad/trial.py check
   ```

2. Try the current Linux setup before changing anything. Repeat the optional
   meter. Use the same document at the same zoom for a short vertical scroll,
   a horizontal scroll and a flick followed by a reversal. Check a held click
   drag, resting a palm during typing and two-finger secondary click anywhere.
3. In a separate **owner Terminal**, try the click settings. A two-finger
   press should open a context menu. One finger in a corner should still
   left click. A tap should do nothing. Verify two-finger scrolling with
   natural scrolling off. The trial disables tap drag, drag lock and
   three-finger dragging. Existing workspace bindings remain in place.
   Three-finger physical click can still mean middle-click under libinput.

   ```sh
   python3 -I -B tools/trackpad/trial.py clicks
   ```

4. After restoration, try the independent pointer curve. Enter the local code
   only at its hidden prompt. The script queries only the named MTP touchpad's
   horizontal axis metadata with a read-only ioctl. It reads no event stream.
   On permission denial, use the prompted 20 mm ruler strokes at two temporary
   constant gains. Move at the same speed and keep clear of screen edges.
   If the scales differ by more than 8%, stop. Do not change permissions.
   The ruler estimate may be less precise than the kernel's scale.

   ```sh
   python3 -I -B tools/trackpad/trial.py curve
   ```

   Compare small targets, long crossings and direction changes. Run the meter
   in another Terminal during the trial if helpful. Test scrolling again.
   A custom profile changes libinput's scroll path, so the trial supplies
   explicit scroll points to approximate its normal two-finger filter while
   leaving the owner's scroll factor alone.

5. Return ends a trial early. Normal timeout is 75 seconds. Hyprland also
   registers a one-shot 100-second undo timer **before** applying a change.
   Only changed fields are restored, and only while they still have the
   trial value. After each step wait for the previous values to be verified.
   If restoration is uncertain, wait for the timer, rerun `check` and compare
   the original values. Do not repeat the trial or reset other settings.

**Scope.** Hyprland 0.57 exposes global input settings for readback. Its
device list does not report every per-device override. To permit exact
value restoration the trial changes only the listed runtime inputs with
the MTP pad as the sole pointer. The code never edits `input.lua`, reloads
the configuration or changes sensitivity, scroll factor, focus, typing
suppression, bindings, desktop acceleration outside the trial, or firmware.
A newly attached pointer could inherit the temporary profile. Keep extra
devices disconnected. Readback confirms compositor settings. Test travel
to determine whether the underlying driver accepted the new curve.

**Report.** Compare baseline, trial and restored behavior. Record only the
aggregate stroke ranges, whether drift or overshoot improved, a scroll
direction and momentum verdict, any accidental click, gesture mismatch or
haptic difference and the rollback verdict. If repeats vary as much as the
proposed gain, report inconclusive. Do not keep a trial just because the
model looks close. Ask the owner before any persistent change.

## Evidence and limits

- **Observed, macOS 26.6.2.** On the internal 1728-point-wide desktop the
  multitouch service advertises 120 reports/s and 400 counts/inch for
  pointing and scrolling. Its live pointer index selects a parametric row
  directly. The scroll index is different. The owner uses physical click,
  two-finger secondary click, momentum and hand resting with natural scrolling
  and three-finger drag off. The filter is distinct from the MTP transport.
- **Observed, local static analysis.** An offline ARM guest resolved the
  device pointer dispatch and the system scrolling, pointer and parametric
  response functions in AppleMultitouchDriver and IOHIDPointerScrollFilter.
  The latter three, at image offsets `0xb88`, `0xf84` and `0x1ea0`, were
  cross-checked against native instructions and Apple's published
  [pointer processing](https://github.com/apple-oss-distributions/IOHIDFamily/blob/main/IOHIDEventSystemPlugIns/IOHIDAcceleration.cpp)
  and [curve descriptions](https://github.com/apple-oss-distributions/IOHIDFamily/blob/main/IOHIDEventSystemPlugIns/IOHIDAccelerationAlgorithm.cpp).
  All private analysis stays outside Git. The driver has separate timing and
  scroll paths. A single sensitivity adjustment cannot reproduce those paths.
- **Observed, Linux.** v10 reports a separate Force Click node and initialized
  MTP haptics. Those observations do not verify thresholds or physical feel.
  The earlier Linux session adjusted focus, tapping, scroll factor and pointer
  sensitivity. The trial leaves the latter two settings unchanged. Custom
  acceleration temporarily determines motion independently of sensitivity.
- **Model.** The macOS curve uses a polynomial at low speed, a tangent
  through the middle and a square-root tail. For steady input at 120 Hz
  the physical X scale cancels when input is expressed in mm/s. The
  approximation smooths sample rounding and omits irregular-report timing.
  It samples 64 output speeds, scaled by logical panel width. Most samples
  cover the precision region. The last segment continues the tangent for
  fast travel. The tool rejects a table that misses the model by 5% or more
  at any integer speed from 8 to 1008 mm/s. The estimate diverges for very
  fast flicks past the upper tangent. [libinput](https://wayland.freedesktop.org/libinput/doc/latest/pointer-acceleration.html#the-custom-acceleration-profile)
  accepts uniformly spaced points in device units per millisecond. Compare
  [the touchpad filter](https://gitlab.freedesktop.org/libinput/libinput/-/blob/main/src/filter-touchpad.c)
  and [Hyprland's device application path](https://github.com/hyprwm/Hyprland/blob/v0.57.2/src/managers/input/InputManager.cpp).
  Output travel, gesture recognition, force stages, palm rejection, inertia
  and application-specific scrolling still require native testing.
- **Verification.** Run the synthetic checks with
  `python3 -I -B -m unittest discover -s tools/trackpad`. They never access the
  trackpad, run a live compositor command or require a Mac response code.
