# A display-free check of One Small Step

This is a guest-only check for [the Eyelinux Plymouth theme](../../../../tools/eyelinux-visuals/README.md).
After the build step in job 115 the invocation is

```sh
bash /mnt/job/plymouth/check.sh "$work/theme" "$work"
```

The job's two arguments are the freshly staged package tree and the temporary job workspace.
The check edits only a scratch copy of the descriptor so its two paths refer to the staged
theme. It compiles in the guest and runs as an unprivileged user with a 30 s time limit.
There is no Plymouth daemon, display server, package operation, console, bootloader or physical
display involved.

## What runs

* The installed Plymouth Script plugin is loaded via its plugin entry point. It parses and
  executes the original theme script in boot-up mode, using Plymouth's event loop, decoder,
  image and sprite functions.
* A test implementation of the public pixel-display callbacks redirects drawing into a
  1600 × 900 RAM buffer. The executable exports these display functions only for this process.
  There is no live renderer. Pause and resume are no-ops because nothing is scanned out.
* A 64-bit fingerprint of the central 960 × 540 RGB area is compared with each source PNG in
  order. The initial black canvas counts as black. Consecutive duplicates collapse into a
  single pose, and partial redraws are allowed. A repeated pose after a different one still
  has to appear again. The test checks that the last pose persists, then requests a password
  and a question using synthetic strings, checking that each paints and clears below the mark.
  It handles no user input and stores no image data.

## Provenance and limits

The harness is original code using the interfaces in the distribution's
`ply-boot-splash-plugin.h`, `ply-pixel-display.h`, `ply-pixel-buffer.h`, `ply-image.h` and
`ply-event-loop.h`. These ship with [Plymouth](https://gitlab.freedesktop.org/plymouth/plymouth).
Job 115's package metadata lists the ARM package `plymouth 26.134.222-3`. The job prints the
actual guest version before each test. No third-party headers, renderer or assets are copied
into this repository.

This test can catch a parser failure, incompatible callback, wrong filename, position or
frame sequence, a missing hold and hidden synthetic prompts. It does not test real prompt
input, password masking fidelity, a cold cache, refresh cadence, changes in resolution, the
startup image, the display-manager transition or the Quickshell desktop handoff. Keep native
one-time trials separate.
