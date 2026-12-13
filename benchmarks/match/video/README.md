# Video matching on the same laptop

Use generated, silent media and an already trusted local runtime. The tools make no driver,
firmware, boot, power-mode, player configuration or package changes. Use the repository root
and keep every result under ignored `build/`. Do not use personal videos.

```sh
umask 077
mkdir -p build/match/video
v=benchmarks/match/video
out=build/match/video
ff=ffmpeg                    # or build/match/video/bin/ffmpeg on macOS
python3 -I -B "$v/test_video.py"
python3 -I -B "$v/test_roundtrip.py"
python3 -I -B "$v/video.py" --ffmpeg "$ff" probe
```

The probe reads x264's user-data SEI from a single synthetic frame. The direct comparison
targets FFmpeg 9.0.2 and x264 r3222 b35605a. Keep any different version, thread count, preset,
frame count, digest or power mode in a separate results group.

## Reference CPU test

Print the command for the meter, then run the **FFmpeg command itself** four times. Do not time a
shell formatter, Python launcher, digest verification or fixture preparation.

```sh
python3 -I -B "$v/video.py" --ffmpeg "$ff" --show x264
"$ff" -nostdin -v error -f lavfi -i testsrc2=size=1920x1080:rate=30 -frames:v 2400 -c:v libx264 -threads 16 -preset medium -crf 20 -f hash -hash sha256 -
```

Record the local SHA-256 of compressed packets and compare it to the private Linux handoff.
`video.py x264 --expected HEX` is a separate check that runs the full job again and fails on
mismatch. Keep the exact command for timed runs. Avoid an extra run if the meter already saved stdout.

- Log AC or battery, charging, display mode and luminance, power mode, ambient conditions,
  peripherals, build, encoder revision and busy applications. Allow two quiet idle minutes.
- On macOS use `caffeinate -i` around the existing measurement supervisor. On both systems
  capture wall time from process launch to exit, throughput as 2,400 divided by wall seconds,
  temperatures, fan speeds and total-system PSTR joules through **seven more seconds**.
  Keep the tail out of throughput. Reject failed jobs and interrupted, stale or missing samples.
  Preserve a time-only result if total system power is unavailable.
- With a single fixed policy, report four individual repeats. With a previously authorized
  policy comparison use A/B/B/A with repeatable cool-downs. For a second block reverse the
  order. Hold every other setting constant. Distinguish run-to-run scatter from a policy effect.
  No boost is activated by these scripts.
- The optional 4,800-frame job has its own four-second energy tail. Keep it separate.

## In-memory API control when the CLI is absent

`avcontrol.py` uses the installed [FFmpeg libraries](https://ffmpeg.org/documentation.html)
through their public C API. It requests testsrc2, 1080p30, x264 medium, CRF 20, 16 threads,
verifies unique packet timestamps, drains the encoder and hashes each compressed packet in output
order. The invocation includes Python startup and library loading. Treat this as a distinct
workload even when the settings and packet hashes match. On macOS append
`--libdir /path/to/existing/trusted/dylibs` to each Python command in this section.

```sh
python3 -I -B "$v/avcontrol.py" --smoke
python3 -I -B "$v/avcontrol.py"
python3 -I -B "$v/roundtrip.py" cpu --software-only --frames 90
```

The API helper checks the libavutil, libavcodec and libavfilter major versions. It checks
the source geometry, pixel format and frame index, then clears testsrc2's intra-picture
request so x264 can choose its own frame types. An all-intra stream would distort both
throughput and bitrate. The only structure fields accessed through ctypes are leading public fields of
[AVPacket](https://ffmpeg.org/doxygen/7.1/structAVPacket.html) and
[AVFrame](https://ffmpeg.org/doxygen/7.1/structAVFrame.html). Library storage is allocated
and freed by FFmpeg. The frame prefix accounts for the legacy key-frame field in libavutil
59. Smoke-test each new library combination before recording numbers. In the separate
90-frame, GOP-30 control, inspect the actual IDR count and maximum GOP. Reject an unexpected
all-intra result. A single IDR is expected for the eight-frame smoke.

### macOS hardware correctness

Build the original [VideoToolbox](https://developer.apple.com/documentation/videotoolbox)
bridge with installed Command Line Tools. For each codec, first try eight frames, then 90 and
finally 360 if available. Pass the same trusted library directory each time.

```sh
bash "$v/build-vt.sh"
caffeinate -i python3 -I -B "$v/roundtrip.py" cpu --libdir "$libdir" --frames 8
caffeinate -i python3 -I -B "$v/roundtrip.py" videotoolbox --libdir "$libdir" --frames 8
```

Both cases encode 1080p30 testsrc2 at a requested 10 Mb/s, maximum GOP 30, with no B-frames.
Each access unit is kept in RAM and fed to the software decoder and the hardware-required
Apple decoder. Independently check each encoder's output. Compare the two decoders **on the
same packets** frame by frame after removing stride padding and unpacking NV12 to planar
YUV420. Different lossy encoders need separate quality scores. A reference generated in memory
feeds FFmpeg SSIM with the decoded presentation frame index. Record actual Mb/s, SSIM, lowest
frame SSIM, compressed digest, frame counts, matched hashes and first mismatching index.

The bridge requires hardware acceleration and verifies the actual session properties at
completion. A failed session, format mismatch or dropped frame invalidates that path.
An isolated runner can block Apple media services. Record the execution context and use only
an approved normal user session for hardware checks. No administrator privileges are needed.
`--software-only` on the CPU path allows a separate software measurement without Apple APIs.
`--encode-only --frames 1440` excludes decoding and scoring. It still includes Python and
per-frame packing on the hardware path. Do not pool those timings with the FFmpeg CLI.
The validation pass itself includes CPU readbacks, frame hashes and SSIM. Keep it outside
the energy window.

## Separate 10 Mb/s CLI encode-quality control

Use new filenames for every repeat. The following creates roughly 60 MB per stream. Score
after metering, using the exact output of each timed run. Use `--show` before `encode` to
print the direct FFmpeg command. Replace `v4l2m2m` with `videotoolbox` on an approved Mac.

```sh
python3 -I -B "$v/video.py" --ffmpeg "$ff" encode cpu "$out/cpu-1.h264"
python3 -I -B "$v/video.py" --ffmpeg "$ff" encode v4l2m2m "$out/hw-1.h264"
python3 -I -B "$v/video.py" --ffmpeg "$ff" score "$out/cpu-1.h264"
python3 -I -B "$v/video.py" --ffmpeg "$ff" score "$out/hw-1.h264"
```

Use CPU/hardware/hardware/CPU, 1,440 frames, 1080p30, GOP 30, no B-frames, four seconds
of post-job energy. Confirm the driver accepted the requested GOP and B-frame settings
with an existing `ffprobe` if available. Save requested and measured bitrates and
frame-index SSIM. Raw H.264 timestamps can be misleading. The scorer resets both timelines,
requires exactly 1,440 frames and rejects malformed rows. Quality, size and latency all matter.

## Paced decode and real presentation on Linux

Start with read-only discovery. Check `ffmpeg -hwaccels`, `mpv --hwdec=help` and an existing
`vainfo` if available. A compiled backend alone proves no hardware availability. If the
approved AVD / VA-API path is absent, collect the CPU baseline and mark hardware unavailable.
Do not rebind devices, install drivers, change firmware or alter a global player configuration.

```sh
python3 -I -B "$v/video.py" --ffmpeg "$ff" fixture "$out/fhd.mp4"
python3 -I -B "$v/video.py" --ffmpeg "$ff" verify cpu "$out/fhd.mp4"
python3 -I -B "$v/video.py" --ffmpeg "$ff" verify vaapi "$out/fhd.mp4"
python3 -I -B "$v/video.py" --ffmpeg "$ff" --show decode cpu "$out/fhd.mp4"
python3 -I -B "$v/video.py" --ffmpeg "$ff" --show decode vaapi "$out/fhd.mp4"
```

Use `videotoolbox` for the macOS hardware path. Generate the same deterministic 360-frame
MP4 separately on each OS and check both container and software-decoded frame-list hashes.
A mismatch prevents claiming an identical fixture. The verification requires hardware
surfaces and downloads them to compare planar 8-bit hashes. Require every frame to match.
The actual paced test consumes native frames at 30 fps without rendering. Measure the direct
commands in CPU/hardware/hardware/CPU order, include three seconds after process exit in
system energy and require the final progress report to show 360 frames and `progress=end`.
Record wall time and flag early exits, decode speed below real time or unusually short runs.

For presentation, only run in an attended Linux Wayland session. Expect a 12-second
fullscreen window. Escape aborts. Use the same fixed display mode, window geometry and
compositor settings. Keep the software decoder and copy-back case separate.

```sh
bash "$v/present.sh" no "$out/fhd.mp4"
bash "$v/present.sh" vaapi "$out/fhd.mp4"
bash "$v/present.sh" vaapi-copy "$out/fhd.mp4"
```

Use [mpv's actual decoder and frame counters](https://mpv.io/manual/stable/#properties).
Reject a changed backend, early exit, missing JSON, `complete=false`, and any hardware
fallback. Record drops, mistimed frames, estimated delayed frames, display sync, system
joules and playback time. Missing counters are unknown. Compare direct and copy-back
paths to isolate transfer overhead. Repeat with a separately named `fixture --size 3840x2160`
if both paths passed at 1080p. Keep presentation, no-render decode, and validation distinct.
These are new controls unless the older Linux artifact hashes and protocols match.

## Optional offline build

`build.sh` is a narrowly configured, network-disabled FFmpeg build for Apple silicon on macOS 26.
It needs two separately approved, verified inputs in `build/match/video/`. It does no fetching
and uses no package manager. The pins are the [FFmpeg release](https://ffmpeg.org/download.html)
`ffmpeg-9.0.2.tar.xz` ([independent SHA-256](https://fossies.org/linux/misc/legacy/ffmpeg-9.0.2.tar.xz/))
and the [Homebrew x264 bottle](https://formulae.brew.sh/formula/x264)
`x264-r3222.arm64_tahoe.bottle.tar.gz` ([formula and checksum](https://raw.githubusercontent.com/Homebrew/homebrew-core/HEAD/Formula/x/x264.rb)).
Verify the FFmpeg detached signature against the published key before building. The
release key fingerprint is `FCF986EA15E6E293A5644F10B4322F04D67658D8`.
For example, with an existing trusted GnuPG installation and the public key and signature
already present in the ignored build directory, use an isolated temporary keyring.

```sh
(
    set -eu
    cd build/match/video
    mkdir -p tmp
    GNUPGHOME=$(mktemp -d "$PWD/tmp/verify.XXXXXXXX")
    export GNUPGHOME
    gpg --batch --import ffmpeg-devel.asc
    gpg --batch --status-fd 1 --verify ffmpeg-9.0.2.tar.xz.asc ffmpeg-9.0.2.tar.xz > "$GNUPGHOME/status"
    grep -F '[GNUPG:] VALIDSIG FCF986EA15E6E293A5644F10B4322F04D67658D8 ' "$GNUPGHOME/status"
)
```

Continue only if both commands succeed and the fingerprint matches. The build script
checks pinned SHA-256 digests and extracts only the x264 static library and headers from
the bottle. With authorization run `bash benchmarks/match/video/build.sh`, then repeat
the probe and compare against the private Linux digest. A version match by itself is insufficient.
The binary links GPL-enabled [x264](https://www.videolan.org/developers/x264.html).
Keep binaries and upstream sources in the ignored build directory.
