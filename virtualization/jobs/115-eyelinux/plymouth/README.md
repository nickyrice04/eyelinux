# Display-free checks for all four boot films

This is a guest-only check for [the Eyelinux Plymouth theme](../../../../tools/eyelinux-visuals/README.md).
The check runs from the repository root inside the guest after job 115 stages the selected film.

```sh
bash /mnt/job/plymouth/check.sh "$work/theme" "$work"
```

The job's two arguments are the freshly staged package tree and the temporary job workspace.
It checks the descriptor, frame count and the exact contents of the selected hold file.
It rewrites the paths in a scratch copy of the descriptor, compiles the display harness
and runs it as an unprivileged user with a 30 s time limit per full playback. Three more
unprivileged builds in scratch cover the remaining films. Only the first theme is packaged.
There is no Plymouth daemon, display server, package operation, console, bootloader or physical
display involved.

## What runs

* The installed Plymouth Script plugin is loaded via its plugin entry point. It parses and
  executes the original theme script in boot-up mode, using Plymouth's event loop, decoder,
  image and sprite functions.
* A test implementation of the public pixel-display callbacks redirects drawing into a
  RAM buffer at 1920 × 1200 for Nocturne, 1920 × 1080 for Stargazer, 1600 × 900
  for Parallax and 1536 × 864 for One Small Step. These sizes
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

## Cadence check

Two more runs of the selected film deliberately stall the process event loop for 320 ms
twice. Both start from the same staged files. The control plays with refresh alone.
The second run sends elapsed seconds via the plugin's boot progress interface at a
requested 40 ms interval. Only that run can skip expired poses. The timer starts just
before showing the splash and stops on the first matching draw of the final image.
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
in-process reattachment, the
startup image, the display-manager transition or the Quickshell desktop handoff. Keep native
one-time trials separate.
