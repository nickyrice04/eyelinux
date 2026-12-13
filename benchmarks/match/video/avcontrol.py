#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""In-memory FFmpeg API control. Requires preinstalled trusted libav shared libraries."""
import argparse
import ctypes as c
import ctypes.util
import hashlib
import json
from pathlib import Path
import re
import sys

V = c.c_void_p
I = c.c_int
S = c.c_char_p
P = c.POINTER(V)


class Image(c.Structure):
    _fields_ = [("data", V * 8), ("stride", I * 8), ("extended_data", P),
                ("width", I), ("height", I), ("nb_samples", I), ("format", I)]


class Frame59(Image):
    _fields_ = [("key_frame", I), ("pict_type", I), ("sar", I * 2), ("pts", c.c_int64)]


class Frame60(Image):
    _fields_ = [("pict_type", I), ("sar", I * 2), ("pts", c.c_int64)]


class Packet(c.Structure):
    # Read-only public AVPacket prefix from libavcodec/packet.h. FFmpeg owns
    # allocation, reference counting and release of each complete packet.
    _fields_ = [("buf", V), ("pts", c.c_int64), ("dts", c.c_int64),
                ("data", V), ("size", I)]


def load(root, stem):
    if root is None:
        name = ctypes.util.find_library(stem)
        if not name:
            raise ValueError(f"missing installed {stem}")
    else:
        names = list(root.glob(f"lib{stem}.*.dylib"))
        if len(names) != 1:
            raise ValueError(f"expected one {stem} dylib")
        name = str(names[0].resolve())
    return c.CDLL(name)


def bind(lib, method, result, *params):
    f = getattr(lib, method)
    f.restype = result
    f.argtypes = list(params)
    return f


def encode(root, frames, codec="libx264", *, collect=None, bitrate=False):
    u, ac, af = [load(root, n) for n in ("avutil", "avcodec", "avfilter")]
    versions = [bind(lib, name + "_version", c.c_uint)() >> 16
                for lib, name in ((u, "avutil"), (ac, "avcodec"), (af, "avfilter"))]
    if versions not in ([59, 61, 10], [60, 62, 11], [61, 63, 12]):
        raise ValueError("unsupported FFmpeg ABI")
    ffversion = bind(u, "av_version_info", S)().decode()
    bind(u, "av_log_set_level", None, I)(16)
    error = bind(u, "av_strerror", I, I, S, c.c_size_t)
    option = bind(u, "av_opt_set", I, V, S, S, I)
    create = bind(af, "avfilter_graph_create_filter", I, P, V, S, S, V, V)
    lookup = bind(af, "avfilter_get_by_name", V, S)
    receive = bind(ac, "avcodec_receive_packet", I, V, V)
    release = bind(ac, "av_packet_unref", None, V)
    send = bind(ac, "avcodec_send_frame", I, V, V)
    get = bind(af, "av_buffersink_get_frame", I, V, V)
    unref = bind(u, "av_frame_unref", None, V)

    def check(status, action):
        if status < 0:
            text = c.create_string_buffer(128)
            error(status, text, len(text))
            raise ValueError(f"{action}: {text.value.decode()}")

    def required(ptr):
        if not ptr:
            raise ValueError("missing filter, encoder or buffer")
        return ptr

    graph = V(required(bind(af, "avfilter_graph_alloc", V)()))
    ctx, packet, frame, src, sink = V(), V(), V(), V(), V()
    digest = hashlib.sha256()
    count = total = 0
    sei = None
    pts = set()
    try:
        check(create(c.byref(src), required(lookup(b"testsrc2")), b"input",
                     b"size=1920x1080:rate=30", None, graph), "testsrc2")
        check(create(c.byref(sink), required(lookup(b"buffersink")), b"output",
                     None, None, graph), "buffersink")
        check(bind(af, "avfilter_link", I, V, I, V, I)(src, 0, sink, 0), "link")
        check(bind(af, "avfilter_graph_config", I, V, V)(graph, None), "configure")
        encoder = required(bind(ac, "avcodec_find_encoder_by_name", V, S)(codec.encode()))
        ctx.value = required(bind(ac, "avcodec_alloc_context3", V, V)(encoder))
        options = dict(video_size="1920x1080", pixel_format="yuv420p", time_base="1/30")
        if codec == "libx264":
            options.update(threads="16", preset="medium")
            if bitrate:
                options.update(b="10000000", bf="0", g="30")
            else:
                options.update(crf="20")
        else:
            options.update(b="10000000", bf="0", g="30", allow_sw="0")
        for key, value in options.items():
            check(option(ctx, key.encode(), value.encode(), 1), key)
        check(bind(ac, "avcodec_open2", I, V, V, V)(ctx, encoder, None), codec)
        frame.value = required(bind(u, "av_frame_alloc", V)())
        source = c.cast(frame, c.POINTER(Frame59 if versions[0] == 59 else Frame60))
        packet.value = required(bind(ac, "av_packet_alloc", V)())
        pkt = c.cast(packet, c.POINTER(Packet))
        for index in range(frames + 1):
            if index < frames:
                check(get(sink, frame), "generate frame")
                image = source.contents
                if (image.width, image.height, image.format, image.pts) != (1920, 1080, 0, index):
                    raise ValueError("unexpected source frame layout")
                # testsrc2 marks every raw picture intra. Let x264 select types,
                # as the CLI does, instead of accidentally encoding all IDRs.
                image.pict_type = 0
                check(send(ctx, frame), "send frame")
                unref(frame)
            else:
                check(send(ctx, None), "start drain")
            while True:
                status = receive(ctx, packet)
                if index < frames and status in (-11, -35):  # EAGAIN on Linux and Darwin
                    break
                if index == frames and status == -541478725:  # AVERROR_EOF
                    break
                check(status, "receive packet")
                p = pkt.contents
                if not p.data or not 0 < p.size <= 16 * 1024 * 1024 or not 0 <= p.pts < frames:
                    raise ValueError("invalid packet")
                data = c.string_at(p.data, p.size)
                if count == 0:
                    revision = re.search(rb"x264 - core \d+(?: r\d+[+M0-9]* [0-9a-f]+)?", data)
                    sei = revision[0].decode() if revision else None
                digest.update(data)
                if collect is not None:
                    collect(p.pts, data)
                pts.add(p.pts)
                total += p.size
                count += 1
                release(packet)
        if count != frames or len(pts) != frames:
            raise ValueError("incomplete output timeline")
        return dict(job="libav_api", ffmpeg=ffversion, encoder=codec, x264=sei,
                    frames=count, bytes=total, sha256=digest.hexdigest(),
                    mbps=8 * total * 30 / count / 1e6)
    finally:
        bind(ac, "av_packet_free", None, P)(c.byref(packet))
        bind(u, "av_frame_free", None, P)(c.byref(frame))
        bind(ac, "avcodec_free_context", None, P)(c.byref(ctx))
        bind(af, "avfilter_graph_free", None, P)(c.byref(graph))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--libdir", type=Path, help="preinstalled macOS dylib directory")
    parser.add_argument("--smoke", action="store_true", help="eight frames only")
    parser.add_argument("--vt", action="store_true", help="separate VideoToolbox 10 Mb/s control")
    args = parser.parse_args()
    try:
        print(json.dumps(encode(args.libdir, 8 if args.smoke else (1440 if args.vt else 2400),
                                "h264_videotoolbox" if args.vt else "libx264"), sort_keys=True))
    except (ValueError, OSError, AttributeError) as exc:
        sys.exit(str(exc))
