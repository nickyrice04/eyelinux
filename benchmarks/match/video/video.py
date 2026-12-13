#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Synthetic, silent FFmpeg jobs for an existing local FFmpeg. Never changes drivers."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys

SD = "1920x1080"
UHD = "3840x2160"
FPS = 30
SAMPLES = 360
QUALITY = 1440
SOFTWARE = ["-c:v", "libx264", "-threads", "16", "-preset", "medium"]
ERRORS = ["-nostdin", "-v", "error"]
CHECKED = ERRORS + ["-xerror", "-n"]


def source(size, frames):
    return ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate={FPS}",
            "-frames:v", str(frames)]


def x264_args(frames=2400):
    # Keep the reference argument order exactly. The optional longer trial uses
    # a different post-job tail and must never be pooled with the short jobs.
    return (ERRORS + source(SD, frames) + SOFTWARE
            + ["-crf", "20", "-f", "hash", "-hash", "sha256", "-"])


def encoded_hash(data):
    match = re.fullmatch(rb"SHA256=([0-9a-fA-F]{64})", data.strip())
    if not match:
        raise ValueError("expected one encoded SHA256 digest")
    return match[1].decode().lower()


def execute(ffmpeg, args):
    # Leave diagnostics on stderr. Do not include paths, environment, or library
    # configuration strings in the aggregate record.
    return subprocess.run([ffmpeg] + args, stdin=subprocess.DEVNULL, check=True,
                          timeout=240, stdout=subprocess.PIPE).stdout


def probe(ffmpeg):
    version = execute(ffmpeg, ["-version"]).splitlines()[0]
    ff = re.search(rb"^ffmpeg version ([^ ]+)", version)
    tiny = execute(ffmpeg, ERRORS + source("128x128", 1) + SOFTWARE
                   + ["-crf", "20", "-f", "h264", "-"])
    # Extract the library revision actually linked at runtime from the H.264
    # user-data SEI. The FFmpeg version banner alone cannot identify x264.
    revision = re.search(rb"x264 - core (\d+)(?: r(\d+)(?:[+M0-9]*) ([0-9a-f]+))?", tiny)
    if not ff or not revision:
        raise ValueError("cannot identify FFmpeg and libx264")
    core, rev, commit = (v.decode() if v else None for v in revision.groups())
    return dict(ffmpeg=ff[1].decode(), x264_core=core, x264_revision=rev, x264_commit=commit)


def fixture_args(output, size):
    return (CHECKED + source(size, SAMPLES) + SOFTWARE
            + ["-crf", "20", "-g", "60", "-pix_fmt", "yuv420p",
               "-fflags", "+bitexact", "-f", "mp4", str(output)])


def encode_args(encoder, output):
    codecs = {
        "cpu": SOFTWARE,
        "videotoolbox": ["-c:v", "h264_videotoolbox", "-allow_sw", "0"],
        "v4l2m2m": ["-c:v", "h264_v4l2m2m"],
    }
    return (CHECKED + source(SD, QUALITY) + codecs[encoder]
            + ["-g", "30", "-bf", "0", "-b:v", "10M", "-f", "h264", str(output)])


def score_args(path):
    # Raw H.264 lacks reliable timestamps. Give both decoded frames and the
    # source exactly the same integer PTS using their presentation indices.
    align = f"settb=expr=1/{FPS},setpts=N,format=yuv420p"
    # Also set the discarded output's timebase. Raw H.264 guessed rates can
    # otherwise quantize two consecutive frame indices to the same null-mux DTS.
    graph = (f"[0:v]{align}[a];[1:v]{align}[b];"
             f"[a][b]ssim=shortest=1:repeatlast=0:stats_file=-,settb=expr=1/{FPS},setpts=N")
    return (CHECKED + ["-protocol_whitelist", "file", "-f", "h264", "-i", str(path),
                       "-f", "lavfi", "-i", f"testsrc2=size={SD}:rate={FPS}",
                       "-filter_complex", graph, "-fps_mode", "passthrough",
                       "-enc_time_base", f"1/{FPS}", "-f", "null", "-"])


def ssim(data, frames=QUALITY):
    rows = data.splitlines()
    if len(rows) != frames:
        raise ValueError(f"expected {frames} scored frames, got {len(rows)}")
    values = []
    for index, row in enumerate(rows, 1):
        match = re.fullmatch(rb"n:\s*(\d+)\s+.*\bAll:([+-]?[.0-9]+)(?:\s+.*)?", row.strip())
        if not match or int(match[1]) != index or not -1 <= float(match[2]) <= 1:
            raise ValueError("invalid or unaligned SSIM results")
        values.append(float(match[2]))
    return dict(ssim=math.fsum(values) / frames, worst_frame_ssim=min(values), frames=frames)


def decoder_args(decoder, path, validate, frames=SAMPLES):
    # Require hardware surfaces so a silent software fallback cannot pass
    # the hwdownload correctness gate.
    hw = {"videotoolbox": "videotoolbox_vld", "vaapi": "vaapi"}
    args = CHECKED + ["-protocol_whitelist", "file"]
    if decoder == "cpu":
        args += ["-hwaccel", "none"]
    else:
        args += ["-hwaccel", decoder, "-hwaccel_output_format", hw[decoder]]
    if not validate:
        args += ["-readrate", "1"]
    args += ["-f", "mov", "-i", str(path), "-map", "0:v:0", "-frames:v", str(frames),
             "-fps_mode", "passthrough"]
    if not validate:
        # Keep frames on their native device for no-render energy testing.
        return args + ["-progress", "pipe:1", "-nostats", "-c:v", "wrapped_avframe",
                       "-f", "null", "-"]
    if decoder != "cpu":
        args += ["-vf", "hwdownload,format=nv12,format=yuv420p"]
    return args + ["-c:v", "rawvideo", "-pix_fmt", "yuv420p",
                   "-f", "framehash", "-hash", "sha256", "-"]


def frame_hashes(data, frames):
    digests = []
    for line in data.splitlines():
        if line.startswith(b"#"):
            continue
        fields = [item.strip() for item in line.split(b",")]
        if (len(fields) != 6 or fields[0] != b"0" or int(fields[2]) != len(digests)
                or int(fields[3]) != 1 or not re.fullmatch(rb"[0-9a-f]{64}", fields[5])):
            raise ValueError("unexpected frame hash or PTS sequence")
        digests.append(fields[5])
    if len(digests) != frames:
        raise ValueError(f"expected {frames} decoded frames, got {len(digests)}")
    return digests


def validate(ffmpeg, decoder, path, frames):
    def hashes(kind):
        return frame_hashes(execute(ffmpeg, decoder_args(kind, path, True, frames)), frames)
    reference = hashes("cpu")
    observed = reference if decoder == "cpu" else hashes(decoder)
    matches = sum(x == y for x, y in zip(reference, observed))
    return dict(frames=frames, matched=matches, ok=matches == frames,
                cpu_frame_list_sha256=hashlib.sha256(b"".join(reference)).hexdigest(),
                frame_list_sha256=hashlib.sha256(b"".join(observed)).hexdigest())


def verify_progress(data, frames=SAMPLES):
    counts = re.findall(rb"^frame=\s*(\d+)$", data, re.M)
    if (not data.rstrip().endswith(b"progress=end") or not counts
            or int(counts[-1]) != frames):
        raise ValueError("incomplete decode")
    return dict(frames=frames, presentation=False, paced=True)


def file_hash(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ffmpeg", default="ffmpeg", help="existing FFmpeg executable")
    parser.add_argument("--show", action="store_true", help="print shell command for direct metering")
    sub = parser.add_subparsers(dest="job", required=True)
    sub.add_parser("probe", help="identify x264 via one tiny synthetic frame")
    cpu = sub.add_parser("x264", help="repeat the exact 1080p Linux CPU job")
    cpu.add_argument("--frames", type=int, choices=(2400, 4800), default=2400)
    cpu.add_argument("--expected", help="encoded SHA-256 from the matching Linux run")
    fixture = sub.add_parser("fixture", help="generate 12-second silent MP4 for decode tests")
    fixture.add_argument("output", type=Path)
    fixture.add_argument("--size", choices=(SD, UHD), default=SD)
    enc = sub.add_parser("encode", help="run the separate 10 Mb/s encode-quality control")
    enc.add_argument("encoder", choices=("cpu", "videotoolbox", "v4l2m2m"))
    enc.add_argument("output", type=Path)
    score = sub.add_parser("score", help="frame-index SSIM of a raw encode from this helper")
    score.add_argument("input", type=Path)
    for name in ("verify", "decode"):
        cmd = sub.add_parser(name, help="compare frame hashes" if name == "verify"
                             else "paced decode, no presentation")
        cmd.add_argument("decoder", choices=("cpu", "videotoolbox", "vaapi"))
        cmd.add_argument("input", type=Path)
        if name == "verify":
            cmd.add_argument("--frames", type=int, choices=(90, SAMPLES), default=SAMPLES)
    args = parser.parse_args()
    if args.show and args.job in ("probe", "verify"):
        parser.error("--show requires a single job")
    if getattr(args, "expected", None) is not None and not re.fullmatch("[0-9A-Fa-f]{64}", args.expected):
        parser.error("--expected must contain 64 hexadecimal characters")
    return args


def run(args):
    job = args.job
    if job == "probe":
        return probe(args.ffmpeg)
    if hasattr(args, "output"):
        path = args.output.absolute()
        if not args.show and (path.exists() or path.is_symlink()):
            raise FileExistsError("refusing to overwrite output")
    if hasattr(args, "input"):
        path = args.input.absolute()
        if not args.show and (not path.is_file() or path.is_symlink()):
            raise ValueError("expected a regular local synthetic file")
    if job == "verify":
        return dict(decoder=args.decoder, fixture_sha256=file_hash(path),
                    **validate(args.ffmpeg, args.decoder, path, args.frames))
    if job == "x264":
        argv = x264_args(args.frames)
    elif job == "fixture":
        argv = fixture_args(path, args.size)
    elif job == "encode":
        argv = encode_args(args.encoder, path)
    elif job == "score":
        argv = score_args(path)
    else:
        argv = decoder_args(args.decoder, path, False)
    if args.show:
        print(shlex.join([args.ffmpeg] + argv))
        return None
    data = execute(args.ffmpeg, argv)
    if job == "x264":
        digest = encoded_hash(data)
        return dict(frames=args.frames, sha256=digest,
                    ok=digest == args.expected.lower() if args.expected else None)
    if job == "score":
        return dict(**ssim(data), mbps=8 * path.stat().st_size * FPS / QUALITY / 1e6,
                    sha256=file_hash(path))
    if job == "decode":
        return dict(decoder=args.decoder, **verify_progress(data))
    return dict(bytes=path.stat().st_size, sha256=file_hash(path),
                frames=QUALITY if job == "encode" else SAMPLES,
                encoder=args.encoder if job == "encode" else "cpu",
                size=SD if job == "encode" else args.size)


if __name__ == "__main__":
    os.umask(0o077)
    options = parse_args()
    try:
        result = run(options)
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        sys.exit(str(error))
    if result is not None:
        print(json.dumps(dict(job=options.job, **result), sort_keys=True, allow_nan=False))
        if result.get("ok") is False:
            sys.exit(1)
