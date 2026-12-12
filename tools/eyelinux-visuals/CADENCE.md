# Timing the Eyelinux films

**Goal.** Keep the film on its timeline after a long callback. When an image is already
onscreen, avoid asking the splash plugin to decode identical copies of it.

## Focus · waiting for the desktop

**Current trial.** The [theme](eyelinux.script) maps a rising estimate onto
the outline from 0 to 40%, then the galaxy, title and jump from 40 to 98%.
An estimate selects a target, never a frame to jump to. The 201 original
boot frames and 41 zoom images are unchanged. At the nominal 50 Hz refresh
each update takes one eighth of the remaining difference to the requested
rate, bounded between 20 and 34 poses per second. Only one new pose can
appear per refresh. If the estimate stops advancing behind the artwork for
half a second, playback returns toward 25 poses per second. Late starts and
backward estimates do not rewind or skip Seymour's jump.

At pose 195 the title stays put. Three stars in the iris take turns brightening
and fading over a 2.4 s cycle. They share one small translucent sprite. At
960 × 540 the sprite is 32 × 32. A prompt hides all glints. Neither a long wait
at 98% nor a reported 100% starts the zoom. Only the graphical session can
decide when the desktop is ready. See the [one-start trial](../../native/boot/README.md).
On a fast boot the second trial reads the last contiguous image consumed by
Plymouth. A small glint moves near the tip of the outline until the desktop
is unobstructed. Playback resumes at that image, eases from 34 to 25 poses
per second during the iris fill and retains 25 throughout the jumps. Actual
timing depends on refresh and decoding. Applications and prompts take priority.

Use **Pause before zoom** in the Focus browser rehearsal to simulate a long
98% wait. **Zoom in** simulates the desktop signal. The final 100% reading
lands on the black frame. The rehearsal does not query the running system.
The earlier measurements below describe the previous scheduling policy.

## The Mac observation

**Confirmed in the local image.** The existing REA installation identified QuartzCore
1195.17 from framework metadata. The shared-cache function table from `dyld_info` and
an independent Apple LLVM 21.0.0 inspection of the relevant ARM64 instructions placed
`CADisplayLink.timestamp` at image offset `0x64090` and `targetTimestamp` at `0x6409c`.
They expose separate stored times. The `duration` method at `0xe9278` has a separate
conversion path. These observations describe this build. They do not establish the
scheduler's wakeup policy. The code and disassembly remain private.

Apple describes [the target timestamp](https://developer.apple.com/documentation/quartzcore/cadisplaylink/targettimestamp)
as the time of the next presentation. To see what happens across a missed callback,
[cadence.m](cadence.m) registers a display link on the main screen, sleeps once for
150 ms in its own callback and then invalidates the link. It creates no windows or
drawables. The output contains only timing summaries. The run ends after 180 callbacks
or 2.5 seconds and needs a logged-in Mac with a screen available.

```sh
out=build/eyelinux-visuals/clock
mkdir -p "$out"
TMPDIR="$PWD/$out" clang -fobjc-arc -O2 -Wall -Wextra -Werror \
    -framework AppKit -framework QuartzCore tools/eyelinux-visuals/cadence.m -o "$out/clock"
caffeinate -i "$out/clock"
```

**Measured on macOS 26.6.2, build 25G83.** AC power, `pmset` lowpowermode 2, Apple clang
21.0.0. All 180 target intervals were positive. The median target interval and the median
step between presentation timestamps were each 8.333 ms. The largest timestamp step was
158.516 ms. The callback after the injected wait arrived 158.497 ms after the previous
one. A callback count advanced one step while nearly nineteen nominal periods elapsed.
This is a timing observation on the Mac. No wattage or visual smoothness was measured.

## First Light · progress and time

The [Plymouth callback](https://wiki.freedesktop.org/Software/Plymouth/Scripts/)
provides both boot age in seconds and a fraction between zero and one. For Iris
and First Light, the [theme](eyelinux.script) maps the first **40%** to the 65 steps of the
outline. It uses the integer part of `65 × min(1, fraction / 0.40)`. Each refresh
advances by at most one step toward the latest target. Startup estimates can
jump forward, stall or retreat. The contour never goes backwards. It must reach
the complete outline before the first purple frame.

The 40% threshold is a design choice to leave time for the eyes and title while
startup continues. A full lap does **not** signal desktop readiness. Once frame
65 has been shown, the script anchors the remaining transitions to a new clock
origin. A linear 6.50-second progress estimate gives the preview's 2.60-second
lap. At 25 fps Iris needs 110 more steps to reach the title hold at 7.00 s.
Focus and First Light need 130 more steps to reach their hold at 7.80 s. A different
estimate gives a different lap time.

With no reports, refresh alone plays the nominal timeline. If the target stays
unchanged for one second the outline continues from there at 25 fps. Progress
behind the displayed pose cannot rewind it or repeatedly reset that timeout.
The display manager can still take over at any point. The film never blocks
startup. The [guest test](../../virtualization/jobs/115-eyelinux/plymouth/README.md#outline-progress)
uses synthetic fractions to exercise these paths without changing a boot setting.

## Time-only films

The [Plymouth script API](https://wiki.freedesktop.org/Software/Plymouth/Scripts/)
provides refresh notifications and a separate boot progress callback whose first argument
is elapsed boot time. The [theme](eyelinux.script) anchors the first time sample to the
current film position. A late update advances straight to the due pose. Repeated or older
samples cannot rewind the film. For One Small Step, Parallax, Stargazer and Nocturne
the percentage does not control animation or handoff.
This keeps a late splash start from jumping immediately to the end of the film.

The existing two-refresh fallback handles absent progress samples. A long gap **before**
the first sample or after the last one can still stretch playback. A pause in boot progress
does not freeze a running film. Refresh still handles display changes and synthetic prompts.
The builder compares the final PNG hashes to locate the first copy of the held image.
The script stops requesting new images there. The numbered files remain intact for review
and the desktop handoff still gets the exact final PNG.

## ARM Linux VM result

**Measured in job 115 on December 11.** The [display harness](../../virtualization/jobs/115-eyelinux/plymouth/)
ran the installed Plymouth 26.134.222-3 Script plugin. Parallax first shows the held
image at frame 120, or 4.800 s on the 25 fps timeline. The six identical samples from
120 to 125 bring the nominal film duration to 5.040 s.

Both runs paused the local event loop for 320 ms twice. The second provided synthetic
duration updates every 40 ms when runnable, beginning at a simulated boot age of 71 s.
The supplied percentage stayed at 51%. The timer used CLOCK_MONOTONIC from the request
to show the splash until the first full match against the held image.

| Timing input | Time to held image | Delay from target | Expired poses skipped | Draw calls |
|---|---:|---:|---:|---:|
| Refresh alone | 6,191.727 ms | 1,391.727 ms | 0 | 121 |
| Refresh and elapsed time | 4,826.649 ms | 26.649 ms | 15 | 106 |

This single comparison saved 1,365.078 ms on the animation timeline at the cost of
15 missed poses. It provides no measurement of time to a usable desktop. The VM had
no physical display. Native boot progress cadence and power effects remain unknown.

**Separate full-playback checks.** Both films retained their complete pose sequences.
With duplicate final draws removed, including the prompt checks Parallax went from
130 to 125 draws and One Small Step from 220 to 217. All 342 numbered PNGs rebuilt
byte for byte against the previous Mac renders.

## Stargazer · December 12

Job 115 ran the new default through Plymouth 26.134.222-3 in an offline ARM64
Linux VM at 1920 × 1080. The script read 156 numbered PNGs at 960 × 540.
The uninterrupted pass verified all 151 distinct poses in order, the final
hold, password and question prompts and clearing. A separate interruption
at pose 13 detached the output and produced no further draws.

| Schedule | Injected stalls | Final pose target | Reached | Skipped poses |
| --- | ---: | ---: | ---: | ---: |
| Refresh count | 640 ms | 6.000 s | 7.634 s | 0 |
| Elapsed time | 640 ms | 6.000 s | 6.026 s | 17 |

A second run reached the final pose at 7.582 s and 6.022 s respectively.
Elapsed timing skipped 19 poses on that pass. The last six frames show the same pose.
The screening MP4 adds a further second so the wordmark is easier to inspect.
Plymouth can hold the frame or exit when the system asks. There is no six-second
startup delay requirement.

## Nocturne · December 12

Job 115 ran Plymouth 26.134.222-3 in the offline ARM64 guest with a
1920 × 1200 memory display. The 960 × 540 theme contained 126 PNGs
and occupied 11,743,369 bytes. The first visible closing pose was number
120, at 4.800 s. The uninterrupted pass verified all 121 distinct poses,
the hold, password entry, question and clear. When the display detached
at pose 13 the plugin made no further draws.

| Schedule | Injected stalls | Reached the closing pose | Skipped poses |
| --- | ---: | ---: | ---: |
| Refresh count | 640 ms | 6.166 s | 0 |
| Elapsed time | 640 ms | 4.813 s | 15 |

These are two simulated playback trials. Startup time on the laptop
and the transition to a usable desktop still need a native run.

## First Light · December 12

Two runs of [job 115](../../virtualization/jobs/115-eyelinux/plymouth/README.md)
used Plymouth 26.134.222-3 on an ARM64 guest with a 1920 × 1200 memory
display. The 960 × 540 theme occupied 14,256,179 bytes. With no progress
reports, the script showed all 196 distinct poses in order, held the last
one and handled synthetic password, question and clear events. A separate
interruption test detached the display during the outline. Drawing stopped.

The progress trial compared the displayed pixels to the source frames.
An estimate of 8.1% drew pose 13. A retreat to 1% left it there. At 20.1%
the contour reached pose 32, then advanced after one second without a new
target. A jump to 95% still showed pose 65 before any violet fill.

| Schedule | Injected stalls per run | First hold, run 1 | First hold, run 2 | Skipped poses per run |
| --- | ---: | ---: | ---: | ---: |
| Refresh count | 640 ms | 9.096 s | 9.098 s | 0 |
| Boot estimate and elapsed time | 640 ms | 7.835 s | 7.827 s | 8 |

Both timed trials stalled the event loop for 320 ms during the outline and
320 ms during the reveal. All 65 outline steps remained visible. The eight
skipped poses occurred after closure. These timings measure guest playback
with a synthetic startup estimate. Native startup and display handoff are
still unmeasured.

## Iris · December 12

Job 115 exercised Plymouth 26.134.222-3 in the ARM64 guest on a 1920 × 1200
memory display. The 960 × 540 boot theme occupied 13,634,236 bytes. The full
pass matched all 176 poses in order, held the title and displayed and cleared
both synthetic prompts. The interruption test detached the display at pose 10
and observed no further draws. A separate progress trial verified that the
line could recover from repeated estimates and stayed closed before any fill.

| Schedule | Injected stalls | First title hold | Skipped poses |
| --- | ---: | ---: | ---: |
| Refresh count | 640 ms | 8.175 s | 0 |
| Boot estimate and elapsed time | 640 ms | 7.052 s | 8 |

The [guest checker](../../virtualization/jobs/115-eyelinux/plymouth/README.md#iris-session-frames)
decoded all 41 user-session images. The first was opaque and matched the last boot
pose. The last was entirely transparent. The separate 1.60 s zoom starts after
the desktop probe succeeds in the user session. The table measures only Plymouth.
There is no native measurement of the login gap or desktop readiness yet.

## Focus · December 12

Job 115 used Plymouth 26.134.222-3 in the ARM64 guest with a 1920 × 1200
memory display. The 960 × 540 Focus boot theme with a 14-pixel orange Seymour occupied 8,314,903 bytes.
The full run matched all 196 distinct poses from 201 files and verified
the title hold and synthetic prompts. Removing the display at pose 14
stopped drawing. A backward progress report did not undo the outline,
and a jump to 95% still showed the complete eye before the first violet fill.

| Schedule | Injected stalls | First title hold | Skipped poses |
| --- | ---: | ---: | ---: |
| Refresh count | 640 ms | 8.958 s | 0 |
| Boot estimate and elapsed time | 640 ms | 7.825 s | 10 |

The [session check](../../virtualization/jobs/115-eyelinux/plymouth/README.md#focus-session-frames)
verified the color and opacity of the first and last zoom frames and the
opacity of every intervening pixel. All 41 images are opaque. Frame 0
matches the dotted title. Frame 40 is entirely black. The film ends there.
The optional user-session layer then fades away over 260 ms. This table
ends at the Plymouth title hold and excludes login and the 1.60 s zoom.
Live playback across login remains unmeasured.
