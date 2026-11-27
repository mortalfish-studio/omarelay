import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Wayland
import qs.Commons
import qs.Commons as Commons

Item {
  id: root

  property string phase: "ready"
  property double expiry: 0
  property var captureScreen: null

  function focusedScreen() {
    const name = Hyprland.focusedMonitor ? Hyprland.focusedMonitor.name : ""
    for (const screen of Quickshell.screens) {
      if (screen.name === name) return screen
    }
    return Quickshell.screens[0] || null
  }

  function updateStatus() {
    try {
      const status = JSON.parse(activity.text)
      const expiry = Number(status.until)
      if (status.overlay === true && expiry > Date.now() && ["listening", "processing"].includes(status.phase)) {
        if (root.phase === "ready") root.captureScreen = root.focusedScreen()
        root.expiry = expiry
        root.phase = status.phase
        return
      }
    } catch (_) {}
    root.phase = "ready"
  }

  ShellIpc {
    target: "omarelay-capture"
    function ping(): string { return Quickshell.screens.length > 0 ? "ready" : "unavailable" }
  }

  Commons.Translations {
    id: strings
    directory: Qt.resolvedUrl("../i18n")
  }

  Commons.WatchedFile {
    id: activity
    path: Quickshell.env("XDG_RUNTIME_DIR") + "/omarchy-voice-nav.status"
    onTextChanged: Qt.callLater(root.updateStatus)
  }

  Component.onCompleted: Qt.callLater(root.updateStatus)

  Connections {
    target: Quickshell
    function onScreensChanged() {
      if (root.phase !== "ready" && Quickshell.screens.indexOf(root.captureScreen) < 0)
        root.captureScreen = root.focusedScreen()
    }
  }

  Timer {
    running: root.phase !== "ready"
    interval: 500
    repeat: true
    onTriggered: if (Date.now() >= root.expiry) root.phase = "ready"
  }

  LazyLoader {
    active: root.phase !== "ready" && !!root.captureScreen

    PanelWindow {
      id: surface
      screen: root.captureScreen
      visible: true
      // Where Baseline's music popup sits: near the top, in the middle.
      anchors.top: true
      margins.top: Style.space(40)
      implicitWidth: indicator.implicitWidth
      implicitHeight: indicator.implicitHeight
      color: "transparent"
      exclusionMode: ExclusionMode.Ignore
      WlrLayershell.namespace: "omarelay-voice-capture"
      WlrLayershell.layer: WlrLayer.Overlay
      WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
      mask: Region {}

      CaptureIndicator {
        id: indicator
        anchors.fill: parent
        phase: root.phase
        title: strings.t(phase === "listening" ? "capture.listening" : "capture.transcribing")
        instruction: phase === "listening" ? strings.t("capture.release") : ""
        opacity: surface.backingWindowVisible ? 1 : 0
        scale: surface.backingWindowVisible ? 1 : 0.97
        Behavior on opacity { NumberAnimation { duration: Style.duration(180); easing.type: Easing.OutCubic } }
        Behavior on scale { NumberAnimation { duration: Style.duration(180); easing.type: Easing.Bezier; easing.bezierCurve: Style.easeOut } }
      }
    }
  }
}
