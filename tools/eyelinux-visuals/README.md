# Eyelinux · Parallax

A narrow edge of silver appears on black. As the camera pulls back, a single polished
ribbon turns to reveal three openings. A blue glass lens comes into focus in each.
They glance to the right, turn toward us and settle as the light passes over the name.

**Parallax** is the default boot film. Its only reference to Seymour is the three eyes.
The earlier full-body short **One Small Step** remains available through the same builder.
Each theme contains one film and its matching hold. The firmware supplies its own logo.
Plymouth needs no movie decoder, fonts for the wordmark or character assets.

## See both films without changing the system

Run from the repository root on macOS or Linux with Python 3 and a C99 compiler. Choose a
fresh destination for each build.

```sh
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/first-look
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/alternate --film waddle
python3 -I -B tools/eyelinux-visuals/test_visuals.py
```

Open `preview.html` in either output directory. Play, pause and scrub with the slider or
arrow keys. Reduced motion starts on the final pose. The player reads the same PNGs as
Plymouth. A looping animated PNG, numbered contact sheets and a digest list accompany it.

| Selection | Theme | At 25 fps | Ordered poses | 960 × 540 theme on macOS |
|---|---|---|---|---|
| `--film parallax` | Parallax | 126 frames · 5.04 s | 121 | 5,494,621 bytes |
| `--film waddle` | One Small Step | 216 frames · 8.64 s | 213 | 29,880,610 bytes |

Scale factors 1 to 4 give widths of 480, 960, 1440 and 1920 pixels. Use the default scale 2
for boot. `--package-only` stages just the files under `usr/share/plymouth/themes/eyelinux/`.
The files in this source directory are templates. The builder fills in the film title,
frame count and preview description and supplies `hold.png` for the user session.

### Optional 1080p screening copy

On a Mac with Swift and access to the built-in H.264 encoder, render from the original
geometry at 1920 × 1080. [film.swift](film.swift) reads the directory of PNGs and checks
the movie for resolution, timestamps, opening black, a bright central pixel on the closing
pose and absence of audio. It keeps the final pose visible for 20 extra frames in Parallax
or 25 extra frames in One Small Step. The movies stay outside the boot package.

```sh
base=build/eyelinux-visuals
python3 -I -B tools/eyelinux-visuals/build.py --film parallax --scale 4 --package-only "$base/master"
swift tools/eyelinux-visuals/film.swift "$base/master/usr/share/plymouth/themes/eyelinux" \
    "$base/Parallax.mp4"
```

## Parallax · timing and frame review

[parallax.c](parallax.c) sweeps an elliptical cross section along one closed 3D curve.
The two crossings have different depths. A virtual camera arcs around the ribbon while
the shader models reflections of narrow studio lights and the pale caustic in each iris.
The lettering is drawn from geometric strokes and conics. The renderer takes nine samples
per pixel to resolve the thin silver lips and letter edges.

| Frames | What to look for |
|---|---|
| 0–15 | Begin on black. Light catches the near left edge of a tilted band. |
| 16–42 | The reflection travels across the first crossing. The camera pulls back and rotates toward the front face. |
| 43–66 | The three openings separate. The irises emerge from left to right, looking slightly up and right. |
| 67–89 | The irises contract together, shift their focus to the viewer and relax. The mark lifts as the word comes into view. |
| 90–119 | The last reflection passes over the center of the ribbon and fades on the left. |
| 120–125 | Six identical frames precede an indefinite hold for the display manager. |

The three sheets show every frame in reading order. Inspection of the 1080p render caught
a kink in the descender on the y. Its straight stroke now meets a tangent curve. The
screening copy decoded successfully with all 146 silent frames at 25 fps, lasting 5.84 s.

## One Small Step · timing and frame review

[eyes.c](eyes.c) builds Seymour from a moving 3D rig. It intersects camera rays with
ellipsoids, shades the skin, eyes and horns, and draws the rounded lettering stroke by
stroke. Each pixel has four samples. Rebuilding the alternate on the Mac reproduced all
216 PNGs of the original boot film byte for byte.

| Frames at nominal 25 fps | What to look for |
|---|---|
| 0–42 | The lights come up. One foot plants while the other swings through. His body rocks, his arms counterbalance and he blinks mid-stride. |
| 43–59 | A glimmer on the floor catches his eye. His smile disappears. His toe catches the light and both arms fly out. |
| 60–79 | He tips forward, lands belly first and squashes almost flat. Sparks scatter. His shoulders bounce once. |
| 80–105 | The camera comes closer. Left, middle, right, the eyes open. He raises a brow and looks straight into the lens. Hold the awkward beat. |
| 106–136 | A blink, a crouch and a spring into the air. The camera pulls back as three glints leap from his eyes, five frames apart. |
| 137–180 | Blue, mint and gold land on E, y and e. His gaze follows the lights as they skip across the remaining letters. |
| 181–204 | The gold spark doubles back, bounces and dots the i. He waves, nods and winks once. |
| 205–215 | His paw comes down. All three bright eyes face us again. The final four frames are identical. Plymouth holds until the display manager takes over. |

## Checks and limits

**Measured on macOS.** The build rejects edge clipping and blank frames after the opening.
The tests verify checksums, the animated PNG sequence, the themed script and the hold.
An independent PNG filter decoder compares six poses per film with their raw contact-sheet
samples. Both full 480 × 270 renders passed AddressSanitizer and UndefinedBehaviorSanitizer.

**Measured in the ARM Linux VM, December 11.** [Job 115's display test](../../virtualization/jobs/115-eyelinux/plymouth/)
ran both films with Plymouth 26.134.222-3. In an interrupted start the test detached the
output at pose 12 and observed no further draws. The full Parallax run on a 1600 × 900 RAM
display matched all 121 poses in 125 draws. One Small Step matched all 213 poses in 217 draws
at 1536 × 864. Both held the last pose and showed and cleared synthetic password and question
prompts. The guest built a 5,494,730-byte default theme and a 29,880,582-byte alternate.
The sizes differ slightly across platforms. Use the checksums for the corresponding build.

**Measured with delayed callbacks.** An [elapsed-time check](CADENCE.md) reduced the
time to the final visible pose from 6.192 s to 4.827 s in a separate Parallax trial
with two injected 320 ms stalls. It skipped 15 expired poses. The uninterrupted checks
above still require every pose in order. Native boot time remains unmeasured.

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

**Confirmed in source.** [apply-v10](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/tools/usb1-omarchy/ssd/update-v10/apply-v10) copies the v9 kernel
arguments verbatim in `stage2_for`. Its quiet variant only suppresses Aura output. The
[initramfs](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/tools/usb1-omarchy/ssd/ilinux-ssd-install) has a console failure path. Preserve it.
Nothing here runs a boot updater, changes the theme selection, writes EFI files or replaces
Omarchy's defaults.

1. Before a hardware trial, test a live mode change and a restart after display removal in the VM.
   Verify prompt fonts and keyboard input with the actual startup image. Check the image size
   and measure the cost of loading the theme.
   Playback uses the first boot duration sample as a reference. Without further samples
   it advances every second refresh callback. Wall time can vary.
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
