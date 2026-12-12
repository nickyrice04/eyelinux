# Eyelinux · Focus

A white outline traces a pixel eye on black. A violet galaxy fills the iris.
Grains of light spill down to form the lowercase title. A tiny orange figure flips
over the y, vaults off the second e and leaps from the l to dot the i.
The camera moves straight into the pupil until the screen is black.

**Focus** is the default in the offline builder. Existing Desk scenes,
menu icons and the installed boot theme remain untouched. **Iris** keeps the
galaxy inside Seymour and the desktop reveal through the second e. **First Light**
keeps the three eyes made of stardust on Seymour's face. **Nocturne** follows a
reflection on a glass visor. **Stargazer** keeps the full figure and star toss.
**Parallax** keeps the silver ribbon and three glass lenses. **One Small Step**
keeps the walk, tumble and wave.
Each theme stages just one film and its matching hold. The firmware supplies its own
logo. Plymouth needs no movie decoder, fonts for the wordmark or character assets.

## See the films without changing the system

Run from the repository root on macOS or Linux with Python 3 and a C99 compiler. Choose a
fresh destination for each build.

```sh
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/first-look
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/iris --film iris
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/dust --film firstlight
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/glass --film nocturne
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/stars --film stargazer
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/silver --film parallax
python3 -I -B tools/eyelinux-visuals/build.py build/eyelinux-visuals/alternate --film waddle
python3 -I -B tools/eyelinux-visuals/test_visuals.py
```

Open `rehearse.html` in a Focus, Iris or First Light build to simulate startup. Set progress
to 20% for half a lap or 40% to trigger the full reveal. Dragging back below
40% lets you try it again. The live theme ignores backward estimates.
In Focus and Iris, **Pause before zoom** holds the title. **Zoom in** continues
to the final frame. Check the box again at the end to replay just the zoom.

Open `preview.html` in any output directory. Play, pause and scrub with the slider or
arrow keys. Reduced motion shows the title in Focus and the last pose in the
other films. The player reads the same boot PNGs as
Plymouth. A looping animated PNG, numbered contact sheets and a digest list accompany it.

| Selection | Theme | Plymouth at 25 fps | Ordered poses | 960 × 540 theme on macOS |
|---|---|---|---|---|
| `--film focus` | Focus | 201 frames · 8.04 s | 196 | 8,314,945 bytes |
| `--film iris` | Iris | 181 frames · 7.24 s | 176 | 13,634,205 bytes |
| `--film firstlight` | First Light | 201 frames · 8.04 s | 196 | 14,256,116 bytes |
| `--film nocturne` | Nocturne | 126 frames · 5.04 s | 121 | 11,745,156 bytes |
| `--film stargazer` | Stargazer | 156 frames · 6.24 s | 151 | 27,557,621 bytes |
| `--film parallax` | Parallax | 126 frames · 5.04 s | 121 | 5,495,836 bytes |
| `--film waddle` | One Small Step | 216 frames · 8.64 s | 213 | 29,881,825 bytes |

Scale factors 1 to 4 give widths of 480, 960, 1440 and 1920 pixels. Use the default scale 2
for boot. `--package-only` stages the theme under `usr/share/plymouth/themes/eyelinux/`.
Focus and Iris also stage 41 user-session sprites under `usr/share/eyelinux/iris/`.
At scale 2 these occupy 10,745,177 bytes for Focus and 2,887,440 bytes for Iris.
Only the selected film goes into the package. The sprites stay outside the boot theme.
The files in this source directory are templates. The builder fills in the film title,
frame count and preview description and supplies `hold.png` for the user session.

### Optional 1080p screening copy

On a Mac with Swift and access to the built-in H.264 encoder, render from the original
geometry at 1920 × 1080. [film.swift](film.swift) reads the directory of PNGs and checks
the resolution, timestamps and absence of audio on playback. It samples brightness
on an eight-pixel grid to check the black opening and compare a reference pose to
the source. For Focus it checks the dotted title and all eleven black frames
at the end, including ten extra frames. It holds the last pose for 20 extra frames in Nocturne and Parallax
or 25 extra frames in Iris, First Light, Stargazer and One Small Step. The movies stay outside the boot package.

```sh
base=build/eyelinux-visuals
python3 -I -B tools/eyelinux-visuals/build.py --film focus --scale 4 "$base/master"
swift tools/eyelinux-visuals/film.swift "$base/master" "$base/Focus.mp4"
```

## Focus · timing and frame review

The current Seymour [sidebar symbol](https://github.com/nickyrice04/local-llm-harness/blob/c4a9ec9af904c77ad7ac4f5b21b06b79d0cf12b9/frontend/src/symbol.ts)
uses a pointed lens. The [pixel icon](https://github.com/nickyrice04/local-llm-harness/blob/c4a9ec9af904c77ad7ac4f5b21b06b79d0cf12b9/frontend/src/icons.ts)
has a stepped eye, iris and pupil. [focus.c](focus.c) draws an original
69-column eye with a black center. The angular outline, moving star field
and [tiny articulated sprite](runner.h) are rendered at the requested size.
Both e’s stay plain. The orange rim on Seymour matches the dot of the i.
He stands just 14 pixels tall in the 960 × 540 theme. For a glimpse of
his three eyes, pause on the l at frame 156 (6.24 seconds).

| Preview frames | Motion |
| --- | --- |
| 0–65 | A bright point starts at the left corner. It follows the upper lid, turns and closes the lower lid. |
| 66–106 | A violet galaxy fills the iris. The eye rises and stardust collects in the letters below. |
| 107–141 | Seymour lands on the first e, flips to the right fork of the y and plants a hand on the second e. |
| 142–171 | He vaults onto the l, springs up and lands on the undotted i. |
| 172–200 | Seymour becomes the orange dot of the i. A small flare fades behind it. The title holds from frame 195. |
| 201–240 | The camera centers on the main pupil and accelerates until black reaches the corners. |

The preview uses the 201 boot frames and 40 further zoom frames. The first
session sprite matches the boot hold exactly and appears only once at the
join. The silent MP4 runs 10.04 s. Frame 240 is opaque black and matches
the opening pixel for pixel. See the [guest trial](CADENCE.md#focus--december-12).

## Iris · timing and frame review

[iris.c](iris.c) and First Light share [the outline and galaxy](outline.h).
In Iris, the arch and crossbar of each e frame a white semicircle. A single
round highlight follows the black pupil. The eye closes against the crossbar
while the letter stays fixed. The renderer draws the curves at each camera
distance so that the eye stays sharp through the zoom.

| Preview frames | Motion |
| --- | --- |
| 0–65 | One clockwise lap around Seymour, driven by the boot estimate. |
| 66–96 | Violet light fills the figure. The stars remain inside the outline. |
| 97–135 | Seymour moves up to make room for the lowercase wordmark. The pupils glance right. |
| 136–174 | Both eyes close at 139–140 and 157–158 and reopen after each blink. |
| 175–180 | The boot animation holds on the title. Its first held pose lands at 7.00 s in the preview. |
| 181–220 | A 1.60 s push into the second pupil reveals the sample desktop. |

The browser and animated PNG combine 181 boot frames with 40 additional
session frames. The H.264 screening has 246 silent frames and runs 9.84 s.
The browser uses the Observatory scene by default. To supply a sample desktop
for a preview, add `--desktop-rgb FILE` to the builder. The input must contain
packed RGB24 pixels at the chosen resolution in top-to-bottom order. Only the
preview files contain the sample. A package build rejects the option.

## First Light · timing and frame review

[firstlight.c](firstlight.c) uses one ordered pixel path for both the outline
and the edge of the galaxy. Each white pixel in the open eyes has a grain of
stardust that travels to its final position. The wordmark uses [letters.h](letters.h).

| Frames | Motion |
| --- | --- |
| 0–65 | The screen starts black. One clockwise lap traces both horns, hands and feet. Frame 65 shows the closed contour in white. |
| 66–95 | The galaxy fills the figure from the horns down. |
| 96–123 | Stardust gathers into the three eyes as the rest of the interior fades to black. |
| 124–151 | The monochrome face looks out. The eyes close at 131–132 and 146–147. |
| 152–194 | The camera pulls back and a band of stars expands behind the figure. The title rises into the space below his feet. |
| 195–200 | The first of six identical frames lands at 7.80 s in the preview. The silent 1080p screening copy runs for 9.04 s. |

The [Plymouth progress callback](CADENCE.md#first-light--progress-and-time)
uses the first 40% of the startup estimate to trace the contour. This leaves
room for the 5.20 s reveal. The display manager can take over at any time.
Missing estimates fall back to the preview clock. The theme never waits for
the animation to finish before releasing the screen.

## Nocturne · timing and frame review

[nocturne.c](nocturne.c) draws the brow, cheeks and tapered horns as one curved
surface. The renderer rotates a mesh in three dimensions, tests depth and
interpolates normals across each triangle. Reflections travel over a satin blue
shell and a recessed visor. The irises have different hues and share a gaze
direction. Each lid covers the curved iris as it closes. The quiet nod and blink
carry the expression. The star field has a fixed seed, with depth-dependent
motion as the camera pulls back. [letters.h](letters.h) draws the wordmark.

| Frames | Motion |
| --- | --- |
| 0–17 | Black gives way to a moving point of light and a narrow reflection at the left temple. |
| 18–40 | Three lids open two frames apart. The head begins to turn. |
| 41–66 | The gaze tracks the light across the far horn to the outer corner of the eye. |
| 67–75 | The three eyes close together at frame 70, then reopen toward the viewer. |
| 76–119 | The stars recede. The wordmark brightens and the dot over the i picks up a last reflection. |
| 120–125 | The six identical frames start at 4.80 s. Plymouth can hold the image or release the display at any point. |

The 1080p screening copy has 146 silent frames at 25 fps, including the extra
0.80 s hold. All 126 numbered frames passed the memory and undefined behavior
sanitizers at 480 × 270, along with nine selected frames at 1920 × 1080.
See [the Plymouth playback trial](CADENCE.md#nocturne--december-12).

## Stargazer · timing and frame review

[stargazer.c](stargazer.c) uses one flight path to aim three eyes, light the blue
skin and place the gold star. On the catch and throw, the star shares the wrist
motion. The eyes follow a fraction of a second later. A fixed seed keeps the
background stars in place as the camera pulls back. The two arcs and their soft
blue light fade to black inside the edges of the Plymouth frame.

[studio.h](studio.h) intersects camera rays with each part of the character and
transforms the normals for lighting. The eyes, soles, arms and horns have depth
and occlude one another. [letters.h](letters.h) supplies the same geometry as
Parallax. Here the renderer leaves out the ordinary dot.

| Frames | What to look for |
|---|---|
| 0–28 | A star rises out of black. Two curves open into an eye. Left, middle and right lids lift five frames apart. |
| 29–58 | Seymour watches the star turn back, brush his hair and make him blink. |
| 59–90 | He lifts his palm under the star and leans into the catch. Look for the reflection in all three pupils at frame 74. |
| 91–116 | A flick of the wrist sends the star on a high arc. His feet kick as the letters begin to appear. |
| 117–149 | The star sweeps across Eye, bounces over the i and settles. Seymour catches our gaze and winks with his middle eye. |
| 150–155 | The six closing frames are identical. Plymouth can hold the first of them without loading the others. |

The offline screening copy decoded with all 181 silent frames at 25 fps, including
the extra second at the end. Its 7.24 s duration places no minimum on boot time.
The first held pose is visible at 6.00 s on the nominal timeline. Plymouth can
release the display earlier.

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
An independent PNG filter decoder compares twelve Focus poses, ten from each
of Iris and First Light and six from each earlier film with their contact sheets.
The Focus checks verify the open space in both e’s, the size and landings of
the sprite, the orange dot above the white stem and the black pupil. A flood fill checks that the outline
closes before purple appears. Other checks cover both blinks, the monochrome face
in First Light, both pupils and their highlights in Iris, the alpha transition
and the gap between Stargazer's star and the stem of the i.
All seven 480 × 270 renders passed AddressSanitizer and
UndefinedBehaviorSanitizer. After extracting the shared studio and lettering, all 342
numbered PNGs from Parallax and One Small Step matched the earlier Mac renders byte for byte.

**Measured in the ARM Linux VM, December 12.** The [First Light trial](CADENCE.md#first-light--december-12)
checked the outline against a simulated boot estimate, slippage under stalls,
all 196 distinct poses in sequence, prompt handling and display removal.

**Measured in the ARM Linux VM, December 11.** [Job 115's display test](../../virtualization/jobs/115-eyelinux/plymouth/)
ran Parallax and One Small Step with Plymouth 26.134.222-3. In an interrupted start the test detached the
output at pose 12 and observed no further draws. The full Parallax run on a 1600 × 900 RAM
display matched all 121 poses in 125 draws. One Small Step matched all 213 poses in 217 draws
at 1536 × 864. Both held the last pose and showed and cleared synthetic password and question
prompts. The guest built a 5,494,730-byte Parallax theme and a 29,880,582-byte One Small Step theme.
The sizes differ slightly across platforms. Use the checksums for the corresponding build.

**Measured with delayed callbacks.** An [elapsed-time check](CADENCE.md) reduced the
time to the final visible pose from 6.192 s to 4.827 s in a separate Parallax trial
with two injected 320 ms stalls. It skipped 15 expired poses. The uninterrupted checks
above still require every pose in order. Native boot time remains unmeasured.

## After the display manager

Plymouth has to release the display before Hyprland can draw. Waiting in Plymouth for a running
desktop could deadlock boot. [Handoff.qml](Handoff.qml) is an opt-in Quickshell continuation
for the **user session**. It paints the same hold behind application windows, without taking
focus, pointer events or screen space. The read-only
[probe](ready.py) requires two consecutive samples of both
[the Omarchy bar](https://github.com/omacom/omarchy/blob/quattro/shell/plugins/bar/Bar.qml)
and [its wallpaper layer](https://github.com/omacom/omarchy/blob/quattro/shell/plugins/background/Background.qml)
with positive geometry on that output. It discards the JSON.

On success, Focus and Iris follow a 1.60 s clock with three asynchronous image
slots. Frame 0 matches the boot hold. The image grows to cover the output before
the black matte disappears at frame 26. In Focus all 41 images are opaque.
The last one fills the display with black before the panel fades away.
In Iris the pupil becomes transparent, showing the real wallpaper.
Missing sprites, an older film or a probe failure trigger a 260 ms fade.
An independent six-second timer starts that fade even if the probe hangs.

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
