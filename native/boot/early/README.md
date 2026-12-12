# Before Plymouth

**Confirmed from the two builds.** The Aurora A can span two distinct
draws. The enrolled b19 [Stage 1](https://github.com/aurora-silicon/aura/blob/b226aae125ac8ada2a227a786d1c57aeb9ac99f4/src/main.c#L466-L490)
draws its built-in logo before looking for a one-time trial. The trial
cannot reach back and remove that first draw. Replacing Stage 1 would
require a separate Recovery enrollment and a boot policy change. Leave it
alone for this test.

The quiet v10 [Stage 2](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/main.c#L463-L477)
draws again. Its quiet flag controls console text. The
[payload reader](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/payload.c#L466-L484)
accepts a custom picture as the very first record after the loader.
The [framebuffer](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/fb.c#L550-L569)
selects a centered 256 or 128 pixel square and replaces the same area
Stage 1 used at that density. The [scanner](https://github.com/aurora-silicon/aura/blob/faaeed17ca249a81b1a377b64afef770c19c7b6b/src/payload.c#L407-L410)
skips exactly 327,696 bytes including the 16-byte header and then reads
the boot lines. The pinned executable, footprint and entry point stay intact.

**Offline verification.** Both project builds contain the same stock
48, 128 and 256 pixel Aurora pictures. The decompressed buffers matched
the source images byte for byte. The quiet b20 load header gives a
3,899,392-byte footprint. With this record the boot lines begin at byte
4,227,088, within Stage 1's 256 MiB file limit. Tests check the opaque
pixels, header and next record offset. They run with the host suite
from the Eyelinux root using `python3 -I -B -m unittest discover -s native/boot`.

**Design.** Use opaque black, matching frame zero of [Focus](../../../tools/eyelinux-visuals/focus.c).
In the approved 960 by 540 render the first white stroke of frame 8
starts 224 pixels left of center. Even the larger square reaches only
128 pixels left. A partial stroke here would be cropped or move abruptly
when Plymouth took over. The static image adds no timer or animation loop.

**Native check pending.** On a successful trial, look for an initial A,
then black and the first moving white pixel. Note how long each lasts
and whether the A returns. A camera recording can distinguish those events
from the later display handoff. An ARM guest starts after both loader stages.
It cannot validate the physical panel.
