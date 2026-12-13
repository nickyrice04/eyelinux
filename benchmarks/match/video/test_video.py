# SPDX-License-Identifier: MIT
"""Parser and command invariants. These tests never launch FFmpeg or touch a device."""
import argparse
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("match_video", Path(__file__).with_name("video.py"))
video = importlib.util.module_from_spec(spec)
spec.loader.exec_module(video)


class VideoTest(unittest.TestCase):
    def test_reference_argv(self):
        self.assertEqual(video.x264_args(), (
            "-nostdin -v error -f lavfi -i testsrc2=size=1920x1080:rate=30 "
            "-frames:v 2400 -c:v libx264 -threads 16 -preset medium -crf 20 "
            "-f hash -hash sha256 -").split())

    def test_runtime_revision(self):
        with patch.object(video, "execute", side_effect=[
                b"ffmpeg version n9.0.2 Copyright\n",
                b"\0\x06x264 - core 164 r3222 b35605a - H.264/MPEG-4 AVC codec\0"]):
            self.assertEqual(video.probe("ffmpeg"), {
                "ffmpeg": "n9.0.2", "x264_core": "164",
                "x264_revision": "3222", "x264_commit": "b35605a"})

    def test_hash_format_and_reference(self):
        digest = b"SHA256=" + b"a" * 64
        self.assertEqual(video.encoded_hash(digest + b"\n"), "a" * 64)
        for bad in (digest + b"\n" + digest, b"a" * 64, digest[:-1], b"SHA256=" + b"x" * 64):
            with self.assertRaises(ValueError):
                video.encoded_hash(bad)
        options = argparse.Namespace(job="x264", ffmpeg="ffmpeg", frames=2400, show=False,
                                     expected="b" * 64)
        with patch.object(video, "execute", return_value=digest):
            self.assertFalse(video.run(options)["ok"])

    def test_ssim(self):
        sample = b"n:1 Y:0.98 U:0.98 V:0.98 All:0.98 (16.99)\nn:2 Y:1 U:1 V:1 All:1 (inf)\n"
        self.assertEqual(video.ssim(sample, 2),
                         dict(frames=2, ssim=.99, worst_frame_ssim=.98))
        for bad in (sample.replace(b"n:2", b"n:3"), sample.replace(b"0.98", b"1.98"),
                    sample.replace(b"0.98", b"nan"), sample.splitlines()[0]):
            with self.assertRaises(ValueError):
                video.ssim(bad, 2)
        graph = video.score_args("clip.h264")
        self.assertEqual(graph[graph.index("-filter_complex") + 1].count("setpts=N"), 3)
        self.assertEqual(graph[graph.index("-enc_time_base") + 1], "1/30")

    def test_decode_correctness(self):
        first = b"#hash: SHA256\n0, 0, 0, 1, 3110400, " + b"a" * 64 + b"\n"
        second = b"0, 1, 1, 1, 3110400, " + b"b" * 64 + b"\n"
        with patch.object(video, "execute", side_effect=[first + second, first + second]):
            self.assertTrue(video.validate("ffmpeg", "vaapi", "clip.mp4", 2)["ok"])
        with patch.object(video, "execute", side_effect=[
                first + second, first + second.replace(b"b", b"c")]):
            self.assertFalse(video.validate("ffmpeg", "videotoolbox", "clip.mp4", 2)["ok"])
        for bad in (first, second, first + first, first + second + second):
            with self.assertRaises(ValueError):
                video.frame_hashes(bad, 2)

    def test_separate_validation_and_metering(self):
        verify = video.decoder_args("videotoolbox", "clip.mp4", True)
        self.assertIn("hwdownload,format=nv12,format=yuv420p", verify)
        self.assertNotIn("-readrate", verify)
        self.assertIn("videotoolbox_vld", verify)
        for backend in ("cpu", "vaapi", "videotoolbox"):
            job = video.decoder_args(backend, "clip.mp4", False)
            self.assertNotIn("hwdownload", " ".join(job))
            self.assertIn("wrapped_avframe", job)
            self.assertIn("-readrate", job)
            self.assertEqual(job[job.index("-hwaccel") + 1], "none" if backend == "cpu" else backend)
        self.assertTrue(video.verify_progress(b"frame=1\nframe=360\nprogress=end\n")["paced"])
        for bad in (b"frame=359\nprogress=end\n", b"frame=360\nprogress=continue\n", b""):
            with self.assertRaises(ValueError):
                video.verify_progress(bad)

    def test_comparable_encoding(self):
        for codec in ("cpu", "v4l2m2m", "videotoolbox"):
            opts = video.encode_args(codec, "out.h264")
            for flag, value in (("-g", "30"), ("-bf", "0"), ("-b:v", "10M"),
                                ("-frames:v", "1440")):
                self.assertEqual(opts[opts.index(flag) + 1], value)
            self.assertIn("-n", opts)
        opts = video.encode_args("videotoolbox", "out.h264")
        self.assertEqual(opts[opts.index("-allow_sw") + 1], "0")


if __name__ == "__main__":
    unittest.main()
