# Eyelinux · The Late Dot

An original 4.56 second silent film. The firmware supplies its own logo. This theme begins on
black, uses no system fonts for the mark and includes no Apple assets or copied character art.
The three eyes, copper horns, tuft and warm grin take their cues from the owner's Seymour.
All the shapes, lettering, easing, collisions and glances are drawn in [eyes.c](eyes.c).

## See it without changing the system

From the repository root on macOS or Linux, with Python 3 and a C99 compiler already available:

```sh
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/first-look
python3 -I -B tools/eyelinux-visuals/test_visuals.py
```

Open `preview.html` in the output folder. Play, pause and scrub with the slider or arrow keys.
Reduced motion starts at the hold. The preview reads the same 114 PNGs as Plymouth. An animated
PNG, numbered contact sheets and a digest list accompany it. Use a fresh output folder per run.
The compiler runs only at build time. `--scale 1`, `2` or `3` selects a width of 480, 960 or 1440.
`--package-only` stages just the files under `usr/share/plymouth/themes/eyelinux/`.

## Timing and frame review

| Frames at nominal 25 fps | What to look for |
|---|---|
| 0–15 | On black, two eyes spin in from the edges. The pupils rotate with the distance travelled. |
| 16–28 | The pair bump, blink, spring apart and glance up at the same empty space. |
| 29–44 | A third eye drops into the gap. The side eyes hop and the new one bounces twice. |
| 45–62 | A blue face rises behind them. The horns overshoot, Seymour grins and his middle eye blinks. |
| 63–86 | He crouches and springs left. The three eyes settle over E, y and e. The letters rise in sequence. |
| 87–104 | The last eye throws a gold glint onto the i. It overshoots once. Everyone watches it land. |
| 105–113 | A single wink. The final pose holds for the display manager without a timer or restart. |

**Measured on macOS.** The default build produced 105 distinct frames in 114, including a
deliberately black first frame and an identical final pair. The builder checks every edge on
every frame. Review caught a clipped crest at frame 74. Reducing the jump by eight design units
cleared it. The two contact sheets cover the complete film in reading order. The test decodes the
frame payloads and compares them against the animation and digest list.

## The future v10 trial

**Confirmed in source.** [apply-v10](../usb1-omarchy/ssd/update-v10/apply-v10) copies the v9 kernel
arguments verbatim in `stage2_for`. Its quiet variant only suppresses Aura output. The
[initramfs](../usb1-omarchy/ssd/ilinux-ssd-install) has a console failure path. Preserve it.
Nothing here runs a boot updater, changes the theme selection, writes EFI files or replaces
Omarchy's defaults.

1. In the VM, test the staged theme with Plymouth's script plugin, including a question and a
   password, an interrupted start and a change of display size. Verify the font in the image.
   Playback advances every second refresh callback. The [Plymouth script API](https://wiki.freedesktop.org/Software/Plymouth/Scripts/)
   documents up to 50 callbacks per second. Wall time can vary.
2. For a separately approved trial, prepare an isolated candidate in the existing v10 **one-time**
   flow with its own boot arguments and startup image. Include the script plugin, transitions,
   theme and prompt dependencies. Keep the old image, module tree and normal Stage 2 intact.
   Drop verbose early console options only on the candidate, use quiet/splash and suppress
   routine systemd status. Preserve diagnostics and the existing apple-drm guard for SDDM.
3. Keep the splash until the display manager takes ownership. A completion percentage or kernel
   driver attachment alone cannot confirm desktop readiness. Verify the last Plymouth frame,
   the display manager transition and the first usable shell frame on film before accepting.
   Check for flashes, missed prompts, blocked input, boot delays and logs on the display.
   A failed trial stays unpromoted. Confirm automatic fallback with the owner.

**Unknown.** This is rendered and staged offline. Plymouth execution, actual refresh rate,
early boot silence and a seamless handoff through SDDM into Hyprland need native evidence.
