import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons

// A small skyline of bars, like Baseline's Deck equalizer, that moves with
// your voice while OmaRelay listens (cava reading the microphone) and ripples
// gently while it transcribes. Without cava it ripples the whole time.
Item {
  id: viz
  property bool listening: false
  property bool active: false
  property color from: "#ff5aa5"
  property color to: "#62b6ff"
  readonly property int count: 18
  readonly property real floorY: Math.round(height * 0.74)

  property var levels: []
  property var peaks: []
  property var holds: []
  property bool haveCava: false
  readonly property bool live: active && listening && haveCava
  property bool heard: false            // cava has sent a frame

  function blank() { const a = []; for (let i = 0; i < count; i++) a.push(0); return a }
  Component.onCompleted: { levels = blank(); peaks = blank(); holds = blank(); probe.running = true }

  Process {
    id: probe
    command: ["sh", "-c", "command -v cava"]
    onExited: function(code) { viz.haveCava = code === 0 }
  }
  // The default microphone, written into a copy of mic.conf, then cava.
  Process {
    id: cava
    running: viz.live
    onRunningChanged: if (!running) viz.heard = false
    command: ["sh", "-c",
      "src=$(pactl get-default-source 2>/dev/null | tr -cd 'A-Za-z0-9._:-'); conf=\"${XDG_RUNTIME_DIR:-/tmp}/omarelay-mic.conf\"; "
      + "sed \"s/^source = .*/source = ${src:-auto}/\" \"$1\" > \"$conf\" && exec cava -p \"$conf\"",
      "sh", String(Qt.resolvedUrl("mic.conf")).replace(/^file:\/\//, "")]
    stdout: SplitParser {
      onRead: function(line) {
        const parts = line.split(";")
        if (parts.length < viz.count) return
        const next = []
        for (let i = 0; i < viz.count; i++) next.push(Math.max(0.03, Math.min(1, (parseInt(parts[i]) || 0) / 100)))
        viz.heard = true
        viz.take(next)
      }
    }
  }

  function take(next) {
    const p = peaks.slice(), h = holds.slice()
    for (let i = 0; i < count; i++) {
      if (next[i] >= p[i]) { p[i] = next[i]; h[i] = 10 }
      else if (h[i] > 0) h[i]--
      else p[i] = Math.max(next[i], p[i] - 0.03)
    }
    peaks = p; holds = h; levels = next
  }

  // Transcribing (or no cava yet): a soft wave travelling across.
  property real phase: 0
  Timer {
    interval: 33
    repeat: true
    running: viz.active && !viz.heard
    onTriggered: {
      viz.phase += 0.033
      const next = []
      for (let i = 0; i < viz.count; i++) {
        const x = i / (viz.count - 1)
        const wave = viz.listening ? 0.08 + 0.05 * (1 + Math.sin(viz.phase * 2 + x * 5)) / 2
                                   : 0.12 + 0.3 * Math.pow((1 + Math.sin(viz.phase * 5 - x * 7)) / 2, 3)
        next.push(viz.levels[i] + (wave - viz.levels[i]) * 0.25)
      }
      viz.take(next)
    }
  }

  readonly property real gap: 3
  readonly property real barWidth: Math.max(2, (width - gap * (count - 1)) / count)
  function tone(i) { return Qt.tint(from, Qt.rgba(to.r, to.g, to.b, i / (count - 1))) }

  clip: true
  Repeater {
    model: viz.count
    delegate: Item {
      required property int index
      readonly property color c: viz.tone(index)
      readonly property real barHeight: Math.max(2, (viz.floorY - 4) * (viz.levels[index] || 0))
      x: index * (viz.barWidth + viz.gap)
      width: viz.barWidth
      height: viz.height
      Rectangle {
        x: -viz.gap / 2
        width: parent.width + viz.gap
        height: parent.barHeight + 6
        y: viz.floorY - height
        radius: 3
        opacity: 0.3
        gradient: Gradient {
          GradientStop { position: 0; color: Qt.rgba(c.r, c.g, c.b, 0) }
          GradientStop { position: 1; color: Qt.rgba(c.r, c.g, c.b, 0.55) }
        }
      }
      Rectangle {
        width: parent.width
        height: parent.barHeight
        y: viz.floorY - height
        radius: Math.min(2, width / 2)
        gradient: Gradient {
          GradientStop { position: 0; color: Qt.lighter(c, 1.25) }
          GradientStop { position: 1; color: Qt.rgba(c.r, c.g, c.b, 0.45) }
        }
      }
      Rectangle {
        width: parent.width
        height: 2
        radius: 1
        y: viz.floorY - (viz.floorY - 4) * (viz.peaks[index] || 0) - 3
        visible: (viz.peaks[index] || 0) > 0.08
        color: Qt.lighter(c, 1.5)
      }
      Rectangle {
        width: parent.width
        y: viz.floorY + 2
        height: Math.min(viz.height - viz.floorY - 2, parent.barHeight * 0.55)
        radius: Math.min(2, width / 2)
        gradient: Gradient {
          GradientStop { position: 0; color: Qt.rgba(c.r, c.g, c.b, 0.28) }
          GradientStop { position: 1; color: Qt.rgba(c.r, c.g, c.b, 0) }
        }
      }
    }
  }
  Rectangle {
    y: viz.floorY + 1
    width: viz.width
    height: 1
    gradient: Gradient {
      orientation: Gradient.Horizontal
      GradientStop { position: 0; color: Qt.rgba(viz.from.r, viz.from.g, viz.from.b, 0.5) }
      GradientStop { position: 1; color: Qt.rgba(viz.to.r, viz.to.g, viz.to.b, 0.5) }
    }
  }
}
