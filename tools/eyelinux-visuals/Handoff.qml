// Optional user-session continuation after Plymouth releases the framebuffer.
// No exclusive area, keyboard or pointer capture, and no overlay over apps.
import QtQuick
import Quickshell
import Quickshell.Wayland
import Quickshell.Io

ShellRoot {
    id: root
    property bool finished: false

    PanelWindow {
        id: panel
        color: "transparent"
        anchors { top: true; bottom: true; left: true; right: true }
        exclusionMode: ExclusionMode.Ignore
        WlrLayershell.namespace: "eyelinux-handoff"
        WlrLayershell.layer: WlrLayer.Bottom
        WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
        mask: Region {}

        Rectangle {
            anchors.fill: parent
            visible: mark.status === Image.Ready
            color: "#000000"
            opacity: root.finished ? 0 : 1
            Behavior on opacity { NumberAnimation { duration: 260; easing.type: Easing.InOutSine } }
            Image {
                id: mark
                anchors.centerIn: parent
                source: "file:///usr/share/plymouth/themes/eyelinux/frame-215.png"
                fillMode: Image.PreserveAspectFit
                width: Math.min(960, 0.63 * parent.width, 0.65 * parent.height * 960 / 540)
                height: width * 540 / 960
                onStatusChanged: if (status === Image.Error) root.finished = true
            }
        }
    }

    Process {
        command: ["python3", "-I", "-B", Quickshell.shellPath("ready.py"),
                  panel.screen ? panel.screen.name : ""]
        running: !!panel.screen && !root.finished
        onExited: root.finished = true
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
