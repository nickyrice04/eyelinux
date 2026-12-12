// Optional user-session continuation after Plymouth releases the framebuffer.
// No exclusive area, keyboard or pointer capture, and no overlay over apps.
import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Io

ShellRoot {
    id: root
    property bool finished: false
    property bool missing: false
    property bool zooming: false
    property real clock: 0
    readonly property int last: 40
    readonly property int due: Math.floor(clock)
    property int shown: 0

    // Keep the previous picture until its replacement is decoded. The clock
    // can catch up after a late callback without queuing obsolete loads.
    function present() {
        if (!zooming || finished) return
        for (let n = Math.min(due, shown + 2); n > shown; --n) {
            const slot = pool.itemAt(n % 3)
            if (slot && slot.frame === n && slot.status === Image.Ready) {
                shown = n
                return
            }
        }
    }
    onDueChanged: present()

    NumberAnimation {
        id: zoom
        target: root
        property: "clock"
        from: 0
        to: root.last
        duration: 1600
        onFinished: root.finished = true
    }

    PanelWindow {
        id: panel
        color: "transparent"
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.namespace: "eyelinux-handoff"
        WlrLayershell.layer: WlrLayer.Bottom
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        mask: Region {}

        Item {
            id: stage
            anchors.fill: parent
            visible: mark.status === Image.Ready
            opacity: root.finished ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: 260; easing.type: Easing.InOutSine } }

            readonly property real initial: Math.min(960, 0.63 * width, 0.65 * height * 16 / 9)
            readonly property real cover: Math.max(width, height * 16 / 9) + 2
            readonly property real t: Math.min(1, root.shown / 26)
            readonly property real span: initial + (cover - initial) * t * t * (3 - 2 * t)

            // Remove the matte once the zoom covers the entire output. The
            // alpha in the pupil now looks through to the live wallpaper.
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
                visible: root.shown === 0
                width: stage.initial
                height: width * 540 / 960
                onStatusChanged: if (status === Image.Error) root.finished = true
            }

            // Each slot loads its next picture only when its previous one
            // has left the screen. A stopped hold has no animation loop.
            Repeater {
                id: pool
                model: 3
                delegate: Image {
                    required property int index
                    readonly property int frame: index + 3 * Math.ceil((root.shown - index) / 3)
                    anchors.centerIn: parent
                    width: stage.span
                    height: width * 9 / 16
                    visible: root.shown > 0 && root.shown === frame && status === Image.Ready
                    asynchronous: true
                    cache: false
                    source: frame <= root.last ? "file:///usr/share/eyelinux/iris/zoom-" + frame + ".png" : ""
                    onStatusChanged: {
                        if (status === Image.Error) {
                            root.missing = true
                            if (root.zooming) root.finished = true
                        } else if (status === Image.Ready && root.zooming) {
                            Qt.callLater(root.present)
                        }
                    }
                }
            }
        }
    }

    Process {
        command: ["python3", "-I", "-B", Quickshell.shellPath("ready.py"),
                  panel.screen ? panel.screen.name : ""]
        running: !!panel.screen && !root.finished && !root.zooming
        onExited: function(exitCode, exitStatus) {
            if (root.finished || root.zooming) return
            if (exitCode !== 0 || exitStatus !== 0 || root.missing) {
                root.finished = true
                return
            }
            root.zooming = true
            zoom.start()
        }
    }
    Timer {
        // No compositor or shell failure should leave the cover up.
        interval: 6000
        running: true
        onTriggered: root.finished = true
    }
    Timer {
        interval: 300
        running: root.finished
        onTriggered: Qt.quit()
    }
}
