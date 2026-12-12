# Display-free checks for all seven boot films

This is a guest-only check for [the Eyelinux Plymouth theme](../../../../tools/eyelinux-visuals/README.md).
The check runs from the repository root inside the guest after job 115 stages the selected film.

```sh
bash /mnt/job/plymouth/check.sh "$work/theme" "$work"
```

The job's two arguments are the freshly staged package tree and the temporary job workspace.
It checks the descriptor, frame count and the exact contents of the selected hold file.
It rewrites the paths in a scratch copy of the descriptor, compiles the display harness
and runs it as an unprivileged user with a 30 s time limit per full playback. Six more
unprivileged builds in scratch cover the remaining films. Only the first theme is packaged.
There is no Plymouth daemon, display server, package operation, console, bootloader or physical
display involved.

## What runs

* The installed Plymouth Script plugin is loaded via its plugin entry point. It parses and
  executes the original theme script in boot-up mode, using Plymouth's event loop, decoder,
  image and sprite functions.
* A test implementation of the public pixel-display callbacks redirects drawing into a
  RAM buffer at 1920 × 1200 for Focus, Iris, First Light and Nocturne, 1920 × 1080 for Stargazer,
  1600 × 900 for Parallax and 1536 × 864 for One Small Step. These sizes
  exercise different centering offsets at the same scale. The display functions are local
  to this test process.
  There is no live renderer. Pause and resume are no-ops because nothing is scanned out.
* The first run detaches the display through the plugin interface after at least ten poses
  of the selected film. The checker observes another 200 ms of callbacks and fails on a new draw.
  A fresh process then plays the whole film.
* A 64-bit fingerprint of the central 960 × 540 RGB area is compared with each source PNG in
  order. The initial black canvas counts as black. Consecutive duplicates collapse into a
  single pose, and partial redraws are allowed. A repeated pose after a different one still
  has to appear again. The test checks that the last pose persists, then requests a password
  and a question using synthetic strings, checking that each paints and clears below the mark.
  It handles no user input and stores no image data.

## Focus session frames

Plymouth holds the completed title at pose 195. Focus and Iris each stage a single
set of 41 zoom frames in `/usr/share/eyelinux/iris/`, separate from the boot theme.
The [lab package](../../../../tools/eyelinux/PKGBUILD) installs the selected sequence
for the user session. Earlier films omit this directory.

The full trial decodes each session PNG with the guest's image loader and
requires 960 × 540, eight-bit RGBA. Zoom frame 0 must match the RGB fingerprint
of the last Plymouth pose. The checker verifies that every pixel of all 41
Focus frames is opaque and that every pixel of frame 40 is black.

The Focus trial also sends repeated 98% estimates at the title. The checker
examines the whole artwork through two successive intervals. Each of the three
glints has to brighten and dim during both. Pixels outside these regions must
stay identical to the approved hold. Synthetic prompts hide all glints.

## Iris session frames

Iris holds at pose 175. Its zoom starts with the same opaque image as the hold
and ends on a fully transparent frame 40. Neither check starts Quickshell,
probes a desktop or times the zoom.

## Outline progress

For Focus the trace first reports 8.1%. It retreats to 1% near pose 13 and
then jumps to 98%. The eye has to keep moving during the low estimate and
show every pose in order through the complete outline and first violet fill.

For Iris and First Light the trace varies only the estimate, keeping the reported
boot age constant. A previous combined run could skip the first fill pose in Iris
when a late callback triggered elapsed-time recovery. The trace now isolates
progress handling. The cadence test below exercises recovery for the selected
film. The trace compares the visible frame with the numbered PNGs. At 8.1% the outline must reach pose 13. A retreat
to 1% must leave it there for 320 ms. At 20.1% the trace must advance to pose 32,
then resume on its own after about one second of repeated estimates. A sudden rise to
95% followed by a drop to 1% must still pass through pose 65, the complete outline,
before the first frame of fill. The separate full run supplies no progress estimates
and requires all 196 distinct poses for Focus and First Light and 176 for Iris in order.
All three films have six identical frames at the end.

## Cadence check

Two more runs of the selected film deliberately stall the process event loop for 320 ms
twice. Both start from the same staged files. The control plays with refresh alone.
The second run sends elapsed seconds via the plugin's boot progress interface at a
requested 40 ms interval. Focus jumps to 98% at 1.5 s and stays there. The
speed may adjust but both trials have to paint every pose in order.
Iris and First Light use a linear estimate reaching
40% at 2.60 s and 100% at 6.50 s. The first hold is due at 7.80 s for Focus and
First Light and 7.00 s for Iris. Stalls start at 1.20 s during tracing and 4.00 s during the finale.
The other films receive a constant 51% estimate, with stalls at 1.20 s
and 2.80 s. Only the second run of earlier films can skip expired poses and the outline always has to
play in order. The timer starts just before showing the splash and stops on
the first matching draw of the final image.
The [timing note](../../../../tools/eyelinux-visuals/CADENCE.md) covers the measurements,
the fallback and the distinction between a held image and the movie's nominal duration.

## Provenance and limits

The harness is original code using the interfaces in the distribution's
`ply-boot-splash-plugin.h`, `ply-pixel-display.h`, `ply-pixel-buffer.h`, `ply-image.h` and
`ply-event-loop.h`. These ship with [Plymouth](https://gitlab.freedesktop.org/plymouth/plymouth).
Job 115's package metadata lists the ARM package `plymouth 26.134.222-3`. The job prints the
actual guest version before each test. No third-party headers, renderer or assets are copied
into this repository.

This test can catch a parser failure, incompatible callback, wrong filename, position or
frame sequence, a missing hold and hidden synthetic prompts. It does not test real prompt
input, password masking fidelity, a cold cache, native refresh cadence, live mode changes,
in-process reattachment, the startup image, the display-manager transition or the
Quickshell desktop handoff. Keep native one-time trials separate.
