#!/bin/bash
# SPDX-License-Identifier: MIT
# Offline test guest only. No hardware display or account.
set -euo pipefail
cd /run/eyelinux
q=/usr/lib/qt6/bin/qml
if [[ ! -x "$q" ]]; then echo "Guest lacks QML player"; exit 0; fi
# Substitute a plain Qt Quick window only for shell and compositor interfaces.
python3 -I -B - <<'PY'
from pathlib import Path
body=Path("Handoff.qml").read_text()
head=body[body.index("    property string probedOutput"):body.index("    onAppOpenChanged")]
motion=body[body.index("    function available"):body.index("    PanelWindow {")]
panel=body[body.index("        FrameAnimation {"):body.index("    Process {")].rstrip()[:-1]
tail=body[body.index("    Timer {"):].replace("Qt.quit()", "Qt.exit(root.pose === 195 && root.shown === 40 && root.finalFrames >= 2 ? 0 : 3)")
Path("offscreen.qml").write_text("""import QtQuick
Window {
    id: root
    width: 960
    height: 540
    visible: true
    readonly property bool focusFilm: true
    Timer {
        interval: 100
        running: true
        onTriggered: { root.pose = 80; root.desktopReady = true }
    }
""" + head + motion + panel +tail)
PY
timeout 24 env QT_LOGGING_TO_CONSOLE=1 QT_FORCE_STDERR_LOGGING=1 QT_QPA_PLATFORM=offscreen QT_QUICK_BACKEND=software "$q" offscreen.qml 2>&1 |tee /run/eye-qml.log
if grep -qE 'Error|Cannot|Binding loop|failed' /run/eye-qml.log; then exit 1; fi
echo 'Focus standalone Qt renderer passed'
