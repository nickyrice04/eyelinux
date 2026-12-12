// Optional user-session continuation. No exclusive area, keyboard or pointer
// capture. The display manager has already yielded to the user compositor.
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import Quickshell.Io

ShellRoot {
    id: root
    readonly property bool focusFilm: Quickshell.env("EYELINUX_FOCUS") === "1"
    readonly property string output: panel.screen ? panel.screen.name : ""
    readonly property bool appOpen: focusFilm && (ToplevelManager.toplevels.values.length > 0
                                                 || !!ToplevelManager.activeToplevel)
    property string probedOutput: ""
    property bool barMapped: false
    property bool interrupted: false
    property bool desktopReady: false
    property bool finished: false
    property bool zooming: false
    property real sparkleTime: 0
    property real leadIn: 0
    property real clock: 0
    property int pose: focusFilm ? -1 : 195
    property real elapsedPose: 0
    property int shown: 0
    property int finalFrames: 0
    property real finalTime: 0
    readonly property int last: 40

    // Fixed journal markers let the first native run measure login handoff.
    // No layers, active application titles or display names are recorded.
    readonly property real began: Date.now()
    function milestone(name) {
        if (focusFilm) console.log("EYELINUX_FOCUS " + name + " " + Math.round(Date.now() - began) + "ms")
    }
    Component.onCompleted: milestone("start")
    onDesktopReadyChanged: if (desktopReady) milestone("ready")
    onZoomingChanged: if (zooming) milestone("zoom")
    onShownChanged: if (shown === last) milestone("black")
    onPoseChanged: if (focusFilm && pose === 195) milestone("title")
    onFinishedChanged: if (finished) milestone(interrupted ? "interrupted" : shown === last ? "reveal" : "fallback")

    function interrupt() {
        interrupted = true
        finished = true
    }

    onAppOpenChanged: if (appOpen) interrupt()
    onOutputChanged: if (probedOutput && output !== probedOutput) interrupt()

    // Never hold a frame in front of an app or prompt. Session locks use
    // their own compositor plane. We never request permission above it.
    Connections {
        target: Hyprland
        function onRawEvent(event) {
            if (!root.focusFilm || !event) return
            if (event.name === "openwindow") root.interrupt()
            if (event.name !== "openlayer") return
            const name = event.data
            if (name !== "eyelinux-handoff" && name !== "omarchy-background"
                    && name !== "omarchy-bar" && name !== "omarchy-dock"
                    && name !== "omarchy-notifications") root.interrupt()
        }
    }

    function available(n) {
        const slot = pool.itemAt(n % 3)
        return slot && slot.frame === n && slot.status === Image.Ready
    }

    // Quickshell used to start at the dotted title even when login cut
    // Plymouth off mid-outline. Continue from the last decoded image.
    function opening(seconds) {
        if (pose === 195) return false
        if (!desktopReady || pose < 0) {
            // Keep the pen tip alive until the desktop cover has gone. Never
            // spend Seymour's jumps behind Omarchy's opaque startup layer.
            sparkleTime += Math.min(seconds, 0.08)
            return true
        }
        const current = strip.itemAt(pose % 4)
        const next = strip.itemAt((pose + 1) % 4)
        if (!current || current.status !== Image.Ready || current.frame !== pose) return true
        // Recover gently through the outline. Keep the original 25 fps
        // throughout Seymour's jumps. Do not skip a landing after a stall.
        const rate = 25 + 9 * Math.max(0, Math.min(1, (102 - pose) / 37))
        elapsedPose = Math.min(1.99, elapsedPose + Math.min(seconds, 0.05) * rate)
        if (elapsedPose >= 1 && next && next.frame === pose + 1 && next.status === Image.Ready) {
            elapsedPose -= 1
            pose++
        }
        return true
    }

    // Use render callbacks for the camera, with the original 25 poses/s.
    // A missed deadline may skip a pose. No callback can jump a whole scene.
    function advance(seconds) {
        if (finished) return
        const dt = Math.min(0.080, Math.max(0, seconds))
        if (!zooming) {
            sparkleTime += dt
            if (desktopReady && available(1) && available(2) && available(3)) {
                leadIn += dt
                if (leadIn >= 0.20) zooming = true
            }
            return
        }
        if (shown === last) {
            // Give the actual black image time to hit the display. Ending a
            // timer before that last PNG decodes can expose a violet frame.
            finalFrames++
            finalTime += dt
            if (finalFrames >= 2 && finalTime >= 0.040) finished = true
            return
        }
        const due = Math.min(last, clock + 25 * dt)
        for (let n = Math.floor(due); n > shown; --n) {
            if (available(n)) {
                shown = n
                break
            }
        }
        // Hold a decoded pose if the next PNG is late, discarding the debt.
        clock = Math.min(due, shown + 0.999)
    }

    PanelWindow {
        id: panel
        color: "transparent"
        visible: !root.interrupted && !root.appOpen
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.namespace: "eyelinux-handoff"
        // Hyprland appends a layer change after the existing bar. Keep the
        // overlay plane free for auth, locks and notifications.
        WlrLayershell.layer: root.focusFilm && root.barMapped ? WlrLayer.Top : WlrLayer.Bottom
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        mask: Region {}

        FrameAnimation {
            running: !root.finished && mark.status === Image.Ready
            onTriggered: if (!root.opening(frameTime)) root.advance(frameTime)
        }

        Item {
            id: stage
            anchors.fill: parent
            visible: mark.status === Image.Ready
            opacity: root.finished ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: 260; easing.type: Easing.InOutSine } }

            readonly property real initial: Math.min(960, 0.63 * width, 0.65 * height * 16 / 9)
            readonly property real cover: Math.max(width, height * 16 / 9) + 2
            readonly property real t: Math.min(1, root.clock / 26)
            readonly property real span: initial + (cover - initial) * t * t * (3 - 2 * t)

            Rectangle {
                anchors.fill: parent
                color: "black"
                visible: root.shown < 26
            }
            Image {
                id: mark
                anchors.centerIn: parent
                source: "file:///usr/share/plymouth/themes/eyelinux/hold.png"
                fillMode: Image.PreserveAspectFit
                visible: root.pose === 195 && root.shown === 0
                width: stage.span
                height: width * 540 / 960
                onStatusChanged: if (status === Image.Error) root.finished = true

                // Match the three Plymouth glints while waiting for the real
                // wallpaper. Fade them away as the camera starts to move.
                Repeater {
                    model: root.focusFilm && mark.visible ? 3 : 0
                    delegate: Image {
                        required property int index
                        readonly property real p: ((root.sparkleTime - 0.8 * index) % 2.4) / 1.6
                        readonly property real pulse: p > 0 && p < 1 ? 4 * p * (1 - p) : 0
                        source: "file:///usr/share/plymouth/themes/eyelinux/glint.png"
                        width: 16 * mark.width / 480
                        height: width
                        x: ([272, 238, 208][index] - 8) * mark.width / 480
                        y: ([53, 111, 79][index] - 8) * mark.height / 270
                        opacity: 0.88 * pulse * pulse * Math.max(0, 1 - root.leadIn / 0.20)
                    }
                }
            }

            // Do not open any frame until the read boundary is captured.
            Repeater {
                id: strip
                model: root.pose >= 0 && root.pose < 195 ? 4 : 0
                delegate: Image {
                    required property int index
                    readonly property int frame: index + 4 * Math.ceil((root.pose - index) / 4)
                    anchors.centerIn: parent
                    width: stage.span
                    height: width * 9 / 16
                    visible: root.pose === frame && status === Image.Ready
                    asynchronous: true
                    cache: false
                    source: frame <= 195 ? "file:///usr/share/plymouth/themes/eyelinux/frame-" + frame + ".png" : ""
                    onStatusChanged: if (status === Image.Error) root.finished = true
                }
            }

            // Same stepped curve and upward shift as the opening in focus.c.
            // While login settles, leave one moving glint on the drawn stroke.
            Image {
                visible: root.pose >= 0 && root.pose < 195 && !root.desktopReady
                source: "file:///usr/share/plymouth/themes/eyelinux/glint.png"
                readonly property real phase: root.sparkleTime * Math.PI * 1.6
                readonly property real shift: Math.max(0, Math.min(1, (root.pose - 74) / 33))
                readonly property real lift: shift * shift * (3 - 2 * shift)
                readonly property real cell: 3.25 - 0.25 * lift
                readonly property int k: Math.max(0, Math.floor(136 * Math.min(1, root.pose / 65))
                                                    - Math.round(2 * (1 + Math.cos(phase))))
                readonly property int col: k <= 68 ? k - 34 : 102 - k
                readonly property int row: (k <= 68 ? -1 : 1) * Math.round(19 * (1 - col * col / 1156))
                anchors.centerIn: parent
                anchors.horizontalCenterOffset: cell * col * stage.span / 480
                anchors.verticalCenterOffset: (cell * row - 59 * lift) * stage.span / 480
                width: 16 * stage.span / 480
                height: width
                opacity: 0.55 - 0.38 * Math.cos(phase)
            }

            // Preload 1, 2 and 3 while the hold is on screen. Move only
            // retired slots forward, leaving the currently shown image alive.
            Repeater {
                id: pool
                model: 3
                delegate: Image {
                    required property int index
                    readonly property int frame: index + 3 * Math.ceil((Math.max(1, root.shown) - index) / 3)
                    anchors.centerIn: parent
                    width: stage.span
                    height: width * 9 / 16
                    visible: root.shown === frame && status === Image.Ready
                    asynchronous: true
                    cache: false
                    source: frame <= root.last ? "file:///usr/share/eyelinux/iris/zoom-" + frame + ".png" : ""
                    onStatusChanged: if (status === Image.Error) root.finished = true
                }
            }
        }
    }

    Process {
        command: ["python3", "-I", "-B", Quickshell.shellPath("ready.py"), root.output]
        running: !!root.output && !root.finished && !root.desktopReady
        onStarted: root.probedOutput = root.output
        stdout: SplitParser {
            onRead: function(line) {
                if (root.pose === -1 && /^resume [0-9]{1,3}$/.test(line)) {
                    const n = Number(line.split(" ")[1])
                    root.pose = n <= 195 ? n : 0
                    console.log("EYELINUX_FOCUS resume " + root.pose)
                }
                if (line === "bar" && !root.finished) root.barMapped = true
            }
        }
        onExited: function(exitCode, exitStatus) {
            if (root.finished || root.desktopReady) return
            if (exitCode === 2 || root.output !== root.probedOutput)
                root.interrupt()
            else if (exitCode !== 0 || exitStatus !== 0)
                root.finished = true
            else {
                if (root.pose < 0) root.pose = 0
                root.barMapped = true
                root.desktopReady = true
            }
        }
    }
    Timer {
        // Independent of frame callbacks, asset decoding and probe success.
        // Room for a complete continuation even when no early pose was read.
        interval: root.focusFilm ? 14750 : 7500
        running: !root.finished
        onTriggered: root.finished = true
    }
    Timer {
        interval: 300
        running: root.finished
        onTriggered: Qt.quit()
    }
}
