# SPDX-License-Identifier: MIT
"""Offline tests for the user-session handoff. No compositor or account needed."""
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import ready


def display(width=1728, cover=None):
    base = {"namespace": "omarchy-background", "w": width, "h": 1117, "alpha": 1}
    bar = {"namespace": "omarchy-bar", "w": width, "h": 26}
    levels = {"0": [base], "1": [dict(base, namespace="eyelinux-handoff")],
              "2": [bar], "3": [dict(base, namespace="omarchy-notifications")]}
    if cover:
        levels[cover].append(dict(base))
    return {"left": {"levels": levels}}


class Readiness(unittest.TestCase):
    def test_resume_rejects_ambiguous_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            theme = Path(tmp)
            files = [theme / f"frame-{i}.png" for i in range(201)]
            for file in files:
                file.touch()
                os.utime(file, (1, 1))
            self.assertEqual(ready.resume_pose(theme), 0)
            for n, file in enumerate(files):
                os.utime(file, (2, 1))
                if n in (9, 65, 80, 117, 165, 195, 196, 200):
                    self.assertEqual(ready.resume_pose(theme), n if n <= 195 else 0)
            for file in files[196:] + [files[64]]:
                os.utime(file, (1, 1))
            self.assertEqual(ready.resume_pose(theme), 0)
            files[0].unlink()
            self.assertEqual(ready.resume_pose(theme), 0)

    def test_intro_covers_share_wallpaper_namespace(self):
        self.assertTrue(ready.visible(display(), "left"))
        for level in ("1", "3"):
            layers = display(cover=level)
            self.assertFalse(ready.visible(layers, "left"))
            layers["left"]["levels"]["0"] = []
            self.assertFalse(ready.visible(layers, "left"))
            layers["right"] = display()["left"]
            self.assertTrue(ready.visible(layers, "right"))

    def test_partial_states(self):
        for w in (0, False, "0", -1, None, float("nan"), float("inf")):
            self.assertFalse(ready.visible(display(w), "left"))
        for level in ("0", "2"):
            panel = display()
            panel["left"]["levels"][level][0]["alpha"] = 0
            self.assertFalse(ready.visible(panel, "left"))
            panel = display()
            panel["left"]["levels"][level] *= 2
            self.assertFalse(ready.visible(panel, "left"))
        for value in ({"left": {}}, None, {"left": {"levels": {"0": [None]}}}):
            self.assertFalse(ready.visible(value, "left"))

    def simulate(self, sequence, notify=None):
        seconds = 0
        attempts = 0

        def sleep(delta):
            nonlocal seconds
            seconds += delta

        def run(argv, *, timeout, **kwargs):
            nonlocal attempts
            self.assertEqual(argv, ["hyprctl", "-j", "layers"])
            self.assertGreater(timeout, 0)
            self.assertLessEqual(timeout, .3)
            item = sequence[min(attempts, len(sequence) - 1)]
            attempts += 1
            if isinstance(item, Exception):
                raise item
            data = item if isinstance(item, bytes) else json.dumps(item).encode()
            return subprocess.CompletedProcess(argv, 0, stdout=data)

        with patch.object(ready.time, "monotonic", lambda: seconds), \
                patch.object(ready.time, "sleep", sleep), patch.object(ready.subprocess, "run", run):
            result = ready.wait("left", notify)
        return result, attempts, seconds

    def test_cover_bar_once_and_yield_to_existing_prompt(self):
        calls = []
        result, attempts, _ = self.simulate([display(cover="3"), display(), display()],
                                            lambda: calls.append("bar"))
        self.assertEqual((result, attempts, calls), (0, 3, ["bar"]))
        for level, name in (("3", "omarchy-polkit"), ("2", "other"), ("3", "omarchy-lock-preview")):
            data = display()
            data["left"]["levels"][level].append({"namespace": name})
            self.assertEqual(self.simulate([data], lambda: self.fail("unsafe promotion")), (2, 1, 0))
            self.assertEqual(self.simulate([display(), data])[:2], (2, 2))

    def test_remap_and_transient_failure_restart_confirmation(self):
        for gap in (display(3456), display(cover="3"), b"invalid",
                    subprocess.TimeoutExpired("hyprctl", .3)):
            result, calls, _ = self.simulate([display(), gap, display(), display()])
            self.assertEqual((result, calls), (0, 4))

    def test_slow_ready_missing_cli_and_deadline(self):
        result, calls, seconds = self.simulate([display(cover="1")] * 40 + [display()])
        self.assertEqual((result, calls), (0, 42))
        self.assertGreater(seconds, 4.9)
        self.assertEqual(self.simulate([FileNotFoundError()]), (1, 1, 0))
        result, _, seconds = self.simulate([display(cover="3")])
        self.assertEqual(result, 1)
        self.assertAlmostEqual(seconds, 5)


class Camera(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "optional JavaScript clock simulation needs Node")
    def test_render_clock(self):
        # Run the QML functions themselves with only the texture status mocked.
        qml = (HERE / "Handoff.qml").read_text()
        functions = "\n".join(re.findall(r"^    function (?:available|advance|opening)\(.*?^    }",
                                         qml, re.MULTILINE | re.DOTALL))
        opening_formula, formula = re.findall(r"readonly property int frame: (.+)", qml)
        simulation = """
const assert = require("node:assert/strict")
const Image = { Ready: 1 }
let delayed = new Set()
let finished, zooming, desktopReady, leadIn, sparkleTime, shown, clock, finalFrames, finalTime
const last = 40
let pose, elapsedPose
const root = { get shown() { return shown }, get pose() { return pose } }
const strip = { itemAt(index) {
    const frame = OPENING_NUMBER
    return {frame, status: delayed.has(frame) ? 0 : 1}
} }
const pool = { itemAt(index) {
    const frame = FRAME_NUMBER
    return {frame, status: delayed.has(frame) ? 0 : 1}
} }
function reset() {
    finished = zooming = desktopReady = false
    leadIn = sparkleTime = shown = clock = finalFrames = finalTime = 0
    delayed.clear()
}
for (const hz of [30, 60, 120]) {
    for (const cut of [0, 9, 65, 90, 105, 114, 150, 171, 177, 194, 195]) {
        reset()
        pose = cut
        elapsedPose = 0
        for (let i = 0; i < hz * 2; i++) opening(1/hz)
        assert(pose === cut)
        desktopReady = true
        delayed.add(cut + 1)
        opening(.4)
        assert(pose === cut)
        delayed.clear()
        let seconds = 0
        const sequence = [pose]
        while (seconds < 9 && opening(1/hz)) {
            if (pose !== sequence.at(-1)) sequence.push(pose)
            seconds += 1/hz
        }
        assert.deepEqual(sequence, Array.from({length: 196 - cut}, (_, i) => cut+i))
        assert(seconds < 8 && !zooming)
    }
    reset()
    for (let i = 0; i < hz * 4; i++) advance(1/hz)
    assert(sparkleTime > 3.99 && shown === 0 && !zooming)
    desktopReady = true
    delayed.add(3)
    for (let i = 0; i < hz; i++) advance(1/hz)
    assert(!zooming && shown === 0)
    delayed.clear()
    let startup = 0
    while (!zooming && startup < .4) { advance(1/hz); startup += 1/hz }
    assert(zooming && startup >= .2)
    let elapsed = 0
    while (shown < last && elapsed < 2) {
        const previous = shown
        advance(1/hz)
        assert(shown >= previous && shown <= previous + 1)
        assert(!finished)
        elapsed += 1/hz
    }
    assert(shown === 40 && Math.abs(elapsed - 1.6) < .04)
    advance(1/hz)
    assert(!finished)
    for (let i = 0; i < hz; i++) advance(1/hz)
    assert(finished && finalTime >= .04 && finalFrames >= 2)
}
reset()
desktopReady = true
for (let i = 0; i < 20; i++) advance(.016)
const previous = shown
advance(.5)
assert(shown <= previous + 2)
delayed.add(40)
for (let i = 0; i < 160; i++) advance(.016)
assert(shown === 39 && !finished)
delayed.clear()
advance(.016)
assert(shown === last && !finished)
finished = true
advance(.5)
assert(finalFrames === 0)
""".replace("FRAME_NUMBER", formula).replace("OPENING_NUMBER", opening_formula)
        subprocess.run(["node", "-"], input=functions + simulation, text=True, check=True, timeout=5)


if __name__ == "__main__":
    unittest.main()
