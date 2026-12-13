#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Silent H.264 controls. Verify the same bitstream in software and on Apple hardware."""
import argparse
from contextlib import contextmanager
import ctypes as c
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import struct
import sys
from threading import Thread


def sibling(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


av = sibling("avcontrol")
video = sibling("video")
V, P, I, S, Z = av.V, av.P, av.I, av.S, c.c_size_t
bind, ref = av.bind, c.byref
WIDTH, HEIGHT, RAW = 1920, 1080, 1920 * 1080 * 3 // 2
EOF = -541478725
AGAIN = {-11, -35}


def check(status, name):
    if status < 0:
        raise ValueError(f"{name} failed ({status})")


def must(ptr, name):
    if not ptr:
        raise ValueError(f"{name} unavailable")
    return ptr


def units(packet):
    # The input is produced in this process. Neither decoder accepts user media.
    parts = re.split(rb"\x00\x00(?:\x00)?\x01", packet)
    if parts[0] or len(parts) < 2 or any(not u for u in parts[1:]):
        raise ValueError("expected an Annex B access unit")
    return [(u[0] & 31, u) for u in parts[1:]]


def avcc(nals):
    data = b"".join(struct.pack(">I", len(u)) + u for kind, u in nals if kind not in (7, 8))
    if not data:
        raise ValueError("empty AVCC access unit")
    return data


def inspect(packets):
    config = {}
    keyframes = []
    for i, packet in enumerate(packets):
        nals = units(packet)
        kinds = [k for k, u in nals]
        if 5 in kinds:
            keyframes.append(i)
        if 5 not in kinds and 1 not in kinds:
            raise ValueError("access unit missing slice data")
        for kind, data in nals:
            if kind in (7, 8) and config.setdefault(kind, data) != data:
                raise ValueError("parameter sets changed mid-stream")
        if config.keys() != {7, 8}:
            raise ValueError("missing SPS/PPS on first access unit")
    if not keyframes or keyframes[0] != 0:
        raise ValueError("first frame is not an IDR")
    gaps = [b - a for a, b in zip(keyframes, keyframes[1:] + [len(packets)])]
    if max(gaps) > 30:
        raise ValueError("stream exceeded GOP limit")
    return config, dict(idr_frames=len(keyframes), max_gop=max(gaps))


@contextmanager
def capture_stats():
    # libavfilter's SSIM filter supports stdout. Drain it while scoring to avoid
    # writing a video, a log or frame fingerprints to disk. Use in a dedicated CLI.
    cflush = bind(c.CDLL(None), "fflush", I, V)
    sys.stdout.flush()
    cflush(None)
    old = os.dup(1)
    read, write = os.pipe()
    out = bytearray()

    def consume():
        with os.fdopen(read, "rb") as stream:
            out.extend(stream.read())

    thread = Thread(target=consume)
    thread.start()
    try:
        os.dup2(write, 1)
        os.close(write)
        yield out
    finally:
        cflush(None)
        os.dup2(old, 1)
        os.close(old)
        thread.join()


class Library:
    def __init__(self, root):
        self.u, self.ac, self.af = (av.load(root, name) for name in ("avutil", "avcodec", "avfilter"))
        majors = tuple(bind(lib, n + "_version", c.c_uint)() >> 16 for lib, n in (
            (self.u, "avutil"), (self.ac, "avcodec"), (self.af, "avfilter")))
        if majors not in ((59, 61, 10), (60, 62, 11), (61, 63, 12)):
            raise ValueError("unsupported FFmpeg ABI")
        self.version = bind(self.u, "av_version_info", S)().decode()
        bind(self.u, "av_log_set_level", None, I)(16)
        self.copy = bind(self.u, "av_image_copy_to_buffer", I, V, I, P, c.POINTER(I), I, I, I, I)
        self.pixels = c.create_string_buffer(RAW)
        self.get = bind(self.af, "av_buffersink_get_frame", I, V, V)
        self.unref = bind(self.u, "av_frame_unref", None, V)
        self.frame = bind(self.u, "av_frame_alloc", V)
        self.free = bind(self.u, "av_frame_free", None, P)
        self.add = bind(self.af, "av_buffersrc_add_frame_flags", I, V, V, I)

    def planar(self, frame):
        p = c.cast(frame, c.POINTER(av.Image)).contents
        if (p.width, p.height, p.format) != (WIDTH, HEIGHT, 0):
            raise ValueError("expected 1920x1080 yuv420p")
        if any(not p.data[j] or p.stride[j] < (WIDTH if j == 0 else WIDTH // 2)
               for j in range(3)):
            raise ValueError("unexpected plane layout")
        copied = self.copy(self.pixels, RAW, p.data, p.stride, p.format, WIDTH, HEIGHT, 1)
        if copied != RAW:
            raise ValueError("unexpected image size")
        return self.pixels

    @contextmanager
    def graph(self, score):
        graph = V(must(bind(self.af, "avfilter_graph_alloc", V)(), "filter graph"))
        create = bind(self.af, "avfilter_graph_create_filter", I, P, V, S, S, V, V)
        get_filter = bind(self.af, "avfilter_get_by_name", V, S)
        link = bind(self.af, "avfilter_link", I, V, I, V, I)

        def node(name, options=None):
            ptr = V()
            impl = must(get_filter(name), name.decode())
            check(create(ref(ptr), impl, name, options, None, graph), name.decode())
            return ptr

        frame = V()
        try:
            frame.value = must(self.frame(), "AVFrame")
            refsrc = node(b"testsrc2", b"size=1920x1080:rate=30")
            sink = node(b"buffersink")
            if score:
                src = node(b"buffer", b"video_size=1920x1080:pix_fmt=yuv420p:time_base=1/30:"
                           b"pixel_aspect=1/1")
                by_index = node(b"setpts", b"N")
                metric = node(b"ssim", b"stats_file=-:shortest=1:repeatlast=0")
                check(link(src, 0, by_index, 0), "timestamp input")
                check(link(by_index, 0, metric, 0), "metric input")
                check(link(refsrc, 0, metric, 1), "metric reference")
                check(link(metric, 0, sink, 0), "metric output")
            else:
                src = None
                check(link(refsrc, 0, sink, 0), "source")
            check(bind(self.af, "avfilter_graph_config", I, V, V)(graph, None), "graph config")
            yield src, sink, frame
        finally:
            self.free(ref(frame))
            bind(self.af, "avfilter_graph_free", None, P)(ref(graph))

    def software(self, packets):
        hashes = []
        with capture_stats() as stats, self.graph(True) as (src, sink, scored):
            sent = 0

            def reference(frame):
                nonlocal sent
                check(self.add(src, frame, 8 if frame else 0), "send to SSIM")
                while True:
                    rc = self.get(sink, scored)
                    if (frame and rc in AGAIN) or (not frame and rc == EOF):
                        return
                    check(rc, "SSIM output")
                    sent += 1
                    if sent > len(packets):
                        raise ValueError("extra SSIM frames")
                    self.unref(scored)

            for frame in self.decode(packets):
                hashes.append(hashlib.sha256(self.planar(frame)).digest())
                reference(frame)
            reference(None)
            if len(hashes) != len(packets) or sent != len(packets):
                raise ValueError("incomplete software decode")
        return hashes, video.ssim(bytes(stats), len(packets))

    def decode(self, packets):
        codec = must(bind(self.ac, "avcodec_find_decoder_by_name", V, S)(b"h264"), "software H.264")
        ctx = V(must(bind(self.ac, "avcodec_alloc_context3", V, V)(codec), "decode context"))
        frame, packet = V(), V()
        try:
            check(bind(self.u, "av_opt_set", I, V, S, S, I)(ctx, b"threads", b"1", 0), "decode threads")
            check(bind(self.ac, "avcodec_open2", I, V, V, V)(ctx, codec, None), "open software decoder")
            frame.value = must(self.frame(), "AVFrame")
            packet.value = must(bind(self.ac, "av_packet_alloc", V)(), "AVPacket")
            pkt = c.cast(packet, c.POINTER(av.Packet))
            alloc = bind(self.ac, "av_new_packet", I, V, I)
            release = bind(self.ac, "av_packet_unref", None, V)
            submit = bind(self.ac, "avcodec_send_packet", I, V, V)
            receive = bind(self.ac, "avcodec_receive_frame", I, V, V)
            for index in range(len(packets) + 1):
                draining = index == len(packets)
                if not draining:
                    data = packets[index]
                    check(alloc(packet, len(data)), "packet buffer")
                    c.memmove(pkt.contents.data, data, len(data))
                    pkt.contents.pts = pkt.contents.dts = index
                    check(submit(ctx, packet), "send packet")
                    release(packet)
                else:
                    check(submit(ctx, None), "drain decoder")
                while True:
                    status = receive(ctx, frame)
                    if (draining and status == EOF) or (not draining and status in AGAIN):
                        break
                    check(status, "decoded frame")
                    yield frame
                    self.unref(frame)
        finally:
            self.free(ref(frame))
            bind(self.ac, "av_packet_free", None, P)(ref(packet))
            bind(self.ac, "avcodec_free_context", None, P)(ref(ctx))


class Hardware:
    """Wrap only the project-built, hardware-required VideoToolbox bridge."""
    def __init__(self, path):
        api = c.CDLL(str(path.resolve()))
        self.new = bind(api, "ey_create", V, I)
        self.free = bind(api, "ey_destroy", None, V)
        self.encoder = bind(api, "ey_open_encoder", I, V)
        self.decoder = bind(api, "ey_open_decoder", I, V, S, Z, S, Z)
        self.submit_image = bind(api, "ey_encode", I, V, V, Z)
        self.submit_packet = bind(api, "ey_decode", I, V, S, Z)
        self.finish = bind(api, "ey_finish", I, V)
        self.result = bind(api, "ey_result", V, V, I, c.POINTER(Z))

    def output(self, ctx, frames, decode):
        check(self.finish(ctx), "hardware completion or hardware verification")
        result = []
        for i in range(frames):
            length = Z()
            ptr = must(self.result(ctx, i, ref(length)), "hardware output")
            if not 0 < length.value < 17 * 1024**2 or (decode and length.value != 32):
                raise ValueError("bad hardware result size")
            result.append(c.string_at(ptr, length.value))
        return result

    def encode(self, lib, frames):
        ctx = must(self.new(frames), "hardware encoder context")
        try:
            check(self.encoder(ctx), "hardware encoder session")
            with lib.graph(False) as (_, sink, frame):
                for _ in range(frames):
                    check(lib.get(sink, frame), "generate source")
                    check(self.submit_image(ctx, lib.planar(frame), RAW), "submit image")
                    lib.unref(frame)
            return self.output(ctx, frames, False)
        finally:
            self.free(ctx)

    def decode(self, packets, config):
        ctx = must(self.new(len(packets)), "hardware decoder context")
        sps, pps = config[7], config[8]
        try:
            check(self.decoder(ctx, sps, len(sps), pps, len(pps)), "hardware decoder session")
            for data in packets:
                payload = avcc(units(data))
                check(self.submit_packet(ctx, payload, len(payload)), "submit access unit")
            return self.output(ctx, len(packets), True)
        finally:
            self.free(ctx)


def frame_result(cpu, hardware):
    if hardware is None:
        return dict(hardware_decoder=False, matched=None, ok=None)
    if len(cpu) != len(hardware):
        raise ValueError("missing decoded frames")
    mismatch = [i for i, (a, b) in enumerate(zip(cpu, hardware)) if a != b]
    return dict(hardware_decoder=True, matched=len(cpu) - len(mismatch), ok=not mismatch,
                first_mismatch=mismatch[0] if mismatch else None,
                hardware_frames_sha256=hashlib.sha256(b"".join(hardware)).hexdigest())


def run(args):
    lib = Library(args.libdir)
    hw = None if args.software_only or (args.encode_only and args.encoder == "cpu") else Hardware(args.bridge)
    info = dict(job="h264_memory", frames=args.frames, ffmpeg=lib.version, encoder=args.encoder,
                hardware_encoder=args.encoder == "videotoolbox", mode="encode" if args.encode_only else "verify")
    if args.encoder == "cpu":
        packets = []

        def capture(pts, data):
            if pts != len(packets):
                raise ValueError("unexpected reorder in no-B-frame encoder")
            packets.append(data)

        meta = av.encode(args.libdir, args.frames, collect=capture, bitrate=True)
        info.update(x264=meta["x264"])
    else:
        packets = hw.encode(lib, args.frames)
    total = sum(map(len, packets))
    digest = hashlib.sha256()
    for data in packets:
        digest.update(data)
    info.update(bytes=total, sha256=digest.hexdigest(), mbps=total * 8 * 30 / len(packets) / 1e6)
    if args.encode_only:
        return info
    config, summary = inspect(packets)
    cpu, scores = lib.software(packets)
    info.update(cpu_frames_sha256=hashlib.sha256(b"".join(cpu)).hexdigest(), **summary, **scores)
    hardware = hw.decode(packets, config) if hw else None
    return dict(**info, **frame_result(cpu, hardware))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("encoder", choices=("cpu", "videotoolbox"))
    parser.add_argument("--libdir", type=Path, help="trusted installed FFmpeg library directory")
    parser.add_argument("--bridge", type=Path, default=Path("build/match/video/bin/libvtbridge.dylib"))
    parser.add_argument("--frames", type=int, choices=(8, 90, 360, 1440), default=90)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--software-only", action="store_true", help="skip Apple decode on Linux")
    modes.add_argument("--encode-only", action="store_true", help="exclude correctness and SSIM work")
    opts = parser.parse_args()
    if opts.software_only and opts.encoder != "cpu":
        parser.error("--software-only requires the cpu encoder")
    try:
        result = run(opts)
    except (AttributeError, OSError, ValueError) as error:
        sys.exit(str(error))
    print(json.dumps(result, allow_nan=False, sort_keys=True))
    if result.get("ok") is False:
        sys.exit(1)
