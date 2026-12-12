# Focus · one Linux start

**Design complete, December 12, 2026.** The approved [orange film](../../tools/eyelinux-visuals/README.md)
uses the tiny orange Seymour and orange dot. The preview MP4 is for review.
Plymouth plays the rendered PNGs. Quickshell handles the final zoom in the
Omarchy session. Native timing remains open.

**Second trial.** The first Linux visit imported the [encrypted research kit](research-lab.md).
Leave that copy in place. For a separately approved follow-up use **Arm Focus Once.command**.
Hand off the [session brief](session-brief.md) and [checklist](linux-agent-next.md)
to the same Linux agent. Normal v10 also supports the input and sound checks.

## Scope

This installer is specific to the project Mac's v10 installation and its
existing [one-time Aura mechanism](https://github.com/nickyrice04/ilinux/blob/main/tools/usb1-omarchy/ssd/update-v10/apply-v10).
It does not choose a startup disk, restart, update Linux or promote the trial.
Leave the Mac running until the owner chooses the [combined session](linux-agent-next.md).

| On the internal EFI volume | Purpose |
|---|---|
| `aurora/focus2.cpio.gz` | Separate v10 startup image with the approved film and one extra entry point |
| `aurora/stage2-focus2.bin` | Quiet Stage 2 with a black logo record, existing kernel, tree, root and trial image |
| `focus1-spent` | Preserved exact spent marker from the previous film, if present |
| `eyelinux-lab-v1.pack` | Optional encrypted research data, stored separately from the film and EFI logs |
| `aura-try` | Armed last, after readback. Stage 1 spends it before loading the trial |

The original default Stage 2, v10 files, first Focus files and v9 rescue copy stay intact.
A subsequent Linux selection uses normal v10. If this trial stalls, the owner
can power down and select the normal entry on the following start. A spent
marker for this second film stays spent. Do not promote, rearm, use the older v9 fallback command
or clear another trial's marker.

## Owner controls on macOS

Use the reviewed checkout and regular account in Terminal with Python 3.12+
and an existing private `build` directory. The approved 960 × 540 assets already
exist on the project Mac. To reproduce the inputs in a **fresh** directory
on the same build host, run the following from the repository root.

```sh
python3 -I -B tools/eyelinux-visuals/build.py --package-only --film focus --scale 2 build/focus-motion/theme
```

The manifest covers 246 names and their digests. The installer rejects
a different render. Do not edit the pins to make a check pass.

| Action | Command from the Eyelinux root |
|---|---|
| Read the marker only | `python3 -I -B native/boot/stage.py status` |
| Read-only check of the candidate against the installed v10 | `python3 -I -B native/boot/stage.py check` |
| Arm with encrypted lab | `python3 -I -B native/boot/stage.py arm --lab` |
| Arm one approved film-only trial | `bash native/boot/arm.command` |
| Cancel before starting Linux | `python3 -I -B native/boot/stage.py cancel` |

Use a separate transfer passphrase when including the lab. Authenticate locally at the macOS sudo prompt. Each operation requires
an unmounted, unique 2 GiB internal EFI volume. The installer verifies the
mounted volume, Stage 2 images, boot lines, uncompressed kernel and archive,
device tree and free space on a read-only mount. Arming repeats these checks
on a writable mount, with 128 MiB reserved and exclusive creation of new files.
It accepts identical existing candidates. Only after reading back the new files,
the installer can archive the exact spent marker of the first Focus film
with a no-clobber rename. A new marker is published last. The final read-only
mount verifies the backup if made, the installed v10 inputs and every new byte.
Unexpected files, occupied temporary
names, other trials and changed checksums stop it. Keep any interrupted trial
on hold until status and contents are understood. Cancellation removes only
the exact armed Focus marker. The separate files remain available for inspection.
Never send the boot files or the raw kernel command line to GitHub or chat.

## What runs

The trial uses the [Stage 2 custom picture](early/README.md) to clear the A,
requests the [early SimpleDRM display](https://wiki.archlinux.org/title/Plymouth)
and disables the separate [Linux framebuffer logo](https://www.kernel.org/doc/html/v6.18/admin-guide/kernel-parameters.html).
The first Stage 1 A can still appear before the trial starts. The real console
remains available for errors. [focus.py](focus.py) preserves the original init and adds
`/focus-init`. After the stock init mounts Linux, [the hook](focus-init.sh)
copies the assets and temporary systemd configuration into the existing
`/run` tmpfs. A failed hook continues to the original switch to Linux.
The system unit gets its own read-only Plymouth theme and configuration
bindings. The user unit runs only in the designated graphical session
with the trial flag and ready marker. Neither changes the on-disk theme.
The [progress controller](../../tools/eyelinux-visuals/CADENCE.md#focus--waiting-for-the-desktop)
paces the film to the estimate and keeps three iris stars moving at 98%.
Before the splash, a service hook sets access times on the 201 temporary PNGs
to one second after the epoch. Each decoded image is read from tmpfs. At login
the probe checks for a contiguous prefix followed by five or more untouched
files. The camera opens no numbered image before that check. Missing or
ambiguous evidence (including [noatime](https://man7.org/linux/man-pages/man8/mount.8.html))
starts at frame zero. The last read is a progress estimate, not proof of display.

After sign-in, a glint moves on the stroke while the layer waits for stable
bar and wallpaper geometry and for Omarchy's startup cover to clear. It then
continues the unfinished frames, retaining 25 fps for Seymour's jumps.
An unfinished film can extend the visible reveal after login. The title,
1.6-second camera and fade follow. Applications and prompts interrupt this
layer. The animation has a 14.75-second deadline and a 16-second service
limit. It never takes input or holds up login.

## Verification

- `python3 -I -B -m unittest discover -s native/boot` uses a temporary directory
  with synthetic boot images. It never invokes disk utilities.
- A private reconstruction of the pinned v10 archive and a fixture with
  invented volume identifiers passed assembly, arm, readback, cancellation
  and marker handling with the original startup files unchanged.
- `bash native/boot/vm-check.sh PATH_TO_PINNED_INITRAMFS.cpio.gz PATH_TO_THEME_STAGE`
  uses the sibling project's offline ARM guest. Supply the original archive
  and the directory containing `usr/`. The guest uses a VirtIO root and
  placeholder mount targets. It exercises the hook, real switch_root,
  service discovery, read-only binding and Plymouth's script plugin on a
  memory display. After a forced early cut at ten images the probe found
  frame 9 (zero-based). After a complete run it found 195. It verified
  196 poses, prompts, two cycles of moving stars at 98%, 41 opaque zoom
  frames and the black exit. The real display manager and user session do
  not run in this test.

**Unknown on hardware.** Firmware output, first visible frame, panel scaling,
graphics readiness, a fast SDDM cutover and the transition across login.
The native trial may show only part of the film. Preserve the login path
even if the animation is cut short. Capture observations in the single session.
