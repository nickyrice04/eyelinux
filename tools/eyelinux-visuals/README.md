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

**Measured in the ARM Linux VM, December 11.** [Job 115's display test](../../virtualization/jobs/115-eyelinux/plymouth/)
ran the staged script with the installed Plymouth 26.134.222-3 Script plugin on a 1600 × 900 RAM
display. It matched all 108 ordered poses across 114 PNGs in 118 draw calls, held the final pose,
drew synthetic password and question prompts, and cleared each. Consecutive identical pictures
count as one pose. A pose that returns after a wink counts again, explaining the difference from
105 unique pictures. All 114 PNGs in the guest-built package matched the Mac PNGs byte for byte.

## After the display manager

Plymouth has to release the display before Hyprland can draw. Waiting in Plymouth for a running
desktop could deadlock boot. [Handoff.qml](Handoff.qml) is an opt-in Quickshell continuation
for the **user session**. It paints the same hold behind application windows, without taking
focus, pointer events or screen space. It then fades for 260 ms. The read-only
[probe](ready.py) requires two consecutive samples of both
[the Omarchy bar](https://github.com/omacom/omarchy/blob/quattro/shell/plugins/bar/Bar.qml)
and [its wallpaper layer](https://github.com/omacom/omarchy/blob/quattro/shell/plugins/background/Background.qml)
with positive geometry on that output. It discards the JSON. A missing shell or hung probe
cannot leave the cover up beyond the six-second timeout and fade.

With the two packages staged and reviewed on Linux, try a single preview from Hyprland
with `quickshell --path /usr/lib/eyelinux-visuals/Handoff.qml`. The intended integration
is an early user autostart entry only after testing. There is no automatic activation.
A mapped layer is a readiness signal. Verify presentation and the gap across SDDM on camera.
No part of this helper controls a login prompt.

## The future v10 trial

**Confirmed in source.** [apply-v10](../usb1-omarchy/ssd/update-v10/apply-v10) copies the v9 kernel
arguments verbatim in `stage2_for`. Its quiet variant only suppresses Aura output. The
[initramfs](../usb1-omarchy/ssd/ilinux-ssd-install) has a console failure path. Preserve it.
Nothing here runs a boot updater, changes the theme selection, writes EFI files or replaces
Omarchy's defaults.

1. Before a hardware trial, test an interrupted start and a change of display size in the VM.
   Verify prompt fonts and keyboard input with the actual startup image.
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

**Unknown on v10.** Actual refresh rate, early boot silence and a seamless handoff through
SDDM into Hyprland still need native evidence. The VM never took over a real display.

## Living themes

The goal is to describe a scene, render it once locally and leave the desktop to play a silent
clip. The first decoded frame is also the still, the picker preview and the source for terminal
colours. No model runs in the background.

Start without weights or a media encoder on either OS:

```sh
python3 -I -B tools/eyelinux-visuals/living.py build/eyelinux-visuals/lake-preview --preview-only observatory
```

Open `motion.png` in a browser. This hand-drawn calibration scene, **Observatory**, has one slowly
pulsing beacon, shimmering reflections and stars out of phase. The mountains, moon and treeline
remain fixed. A full cycle has 73 frames at 12 fps. The first and last RGB images match exactly.

On Linux with FFmpeg and libx264, make the playable Omarchy theme from the same scene, a short
trusted local clip or local Wan 2.1 text-to-video weights. These are independent examples:

```sh
python3 -I -B tools/eyelinux-visuals/living.py build/eyelinux-visuals/moonrise observatory
python3 -I -B tools/eyelinux-visuals/living.py build/eyelinux-visuals/ripples video "$LOCAL_CLIP"
python3 -I -B tools/eyelinux-visuals/living.py build/eyelinux-visuals/pines wan \
  "An indigo lake at dawn, only the tips of the pines swaying in a soft breeze" \
  --diffusion "$WAN_T2V" --t5 "$UMT5" --vae "$WAN_VAE"
```

Supply local files and an installed [stable-diffusion.cpp](https://github.com/leejet/stable-diffusion.cpp/blob/master/docs/models/wan.md)
`sd-cli` with `vid_gen` for the prompt route. No downloader, model, prompt log, audio track or API key
is included. Use a non-sensitive prompt since local CLI arguments can be visible to other processes.
The runner requests 49 frames at 832 × 480, then fits up to 49 frames to the 960 × 600 movie.
Playback retraces the clip once to return to the exact first pose. Choose oscillating subjects
such as leaves. One-way movement like a train or falling snow would visibly reverse.

The encoder uses Rec. 709, H.264 and no B frames. The target is one keyframe in the body. The closing sample
copies the opening keyframe. This deliberate extra sync sample avoids a colour difference between
two lossy encodes. The tool decodes the finished MP4, checks the frame count and requires
byte-identical endpoints. Errors leave no partially published theme. The Mac sample can also use
the supplied Swift AVFoundation adapter if the host encoder is accessible.

### Why no extra player

**Confirmed upstream.** [Omarchy's own theme specification](https://github.com/omacom/omarchy/blob/quattro/docs/theming.md)
and [theme staging code](https://github.com/omacom/omarchy/blob/quattro/bin/omarchy-theme-set)
pair `backgrounds/0-eyelinux.png` with `backgrounds/loops/0-eyelinux.mp4`. Current OWE handles
the transition, uses the still on battery and when animations are disabled, and resumes on AC.
[mpvpaper](https://github.com/GhostNaN/mpvpaper) supports standalone Wayland playback but would add
a second owner of the wallpaper here. The output follows OWE's native layout.

**Linux preview after owner review.** To make a new user theme, run the generator with a fresh path
like `"$HOME/.config/omarchy/themes/eyelinux-moonrise"` instead of the build output path. Select
it through Omarchy's theme picker. Disable animations for the still or use a preview-only theme,
which has just the first frame in `backgrounds/`. Select the former theme to roll back. The
generator never selects a theme or overwrites an existing directory.

**Measured on macOS.** The supplied Swift encoder produced a 458,048-byte MP4 at 960 × 600
and 12 fps. The verifier decoded 73 samples, checked that motion was present and matched the
first and last RGB buffers byte for byte. The clip lasts 6.083 s. These results use the
procedural sample.

**Measured in the ARM Linux VM, December 11.** Job 115 extracted the built `eyelinux-scene`
package to a temporary directory and ran its Python entry point as an unprivileged user.
With FFmpeg 9.0.2 and libx264, Observatory produced a 231,748-byte MP4 with 73 frames. Passing
that movie back through the local video adapter produced a 264,357-byte MP4 with 97 frames.
Both runs used 960 × 600 at 12 fps. The decoder verified movement, frame count and byte-identical
first and last RGB frames in each clip. These sizes depend on the encoder. Neither run exercised
Wan model inference or measured the native decoder's power draw.

**Unknown on v10.** The older installed Omarchy development build may show only the PNG. No update
is needed for the static fallback. Verify unplug, animation toggle, lock and power use under that
build before treating motion as suitable for daily use. Compare three matched 60 s AC intervals
with motion off, on and off at fixed brightness. Record the actual decoder, CPU, watts and dropped
frames. If the renderer stays busy on battery, keep the still.

## Arch package staging

[Job 115](../../virtualization/jobs/115-eyelinux/run.sh) stages the Plymouth theme in
`eyelinux-lab`. The offline `PKGBUILD` here packages the separate `eyelinux-scene` command.
They own disjoint files. Neither selects a Plymouth theme. Copy these sources inside the VM,
then, from the repository root:

```sh
mkdir -p build/eyelinux-visuals/package
cp tools/eyelinux-visuals/* LICENSE build/eyelinux-visuals/package/
cd build/eyelinux-visuals/package
makepkg --cleanbuild
```

Use a fresh build folder. Review the resulting file list and check the package in a disposable
root. Keep the trial gate above. An update surviving on disk does not guarantee that the selected
Plymouth configuration survives an Omarchy settings refresh. Verify the active theme and startup
image after every approved upgrade.
