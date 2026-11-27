import QtQuick
import QtQuick.Layouts
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Commons as Commons
import qs.Ui

// The listening / transcribing popup, drawn like Baseline's music popup (the
// same card, size and place near the top): a tile with the microphone, what's
// happening, and a small skyline that moves with your voice.
Item {
  id: root

  required property string phase
  required property string title
  property string instruction: ""

  readonly property bool transcribing: phase === "processing"
  readonly property color accent: Commons.Color.accent
  readonly property int pad: Style.space(14)
  readonly property int tile: Style.space(64)

  // The theme's teal, for the far end of the bars (the shell's palette has no cyan).
  property color cyan: Commons.Color.foreground
  FileView {
    path: Quickshell.env("HOME") + "/.local/state/omarchy/current/theme/colors.toml"
    onLoaded: {
      const match = /^\s*cyan\s*=\s*"(#[0-9a-fA-F]{6})"/m.exec(text())
      if (match) root.cyan = match[1]
    }
  }

  implicitWidth: card.width
  implicitHeight: card.height

  BorderSurface {
    id: card
    width: card.borderLeft + root.pad + row.implicitWidth + root.pad + card.borderRight
    height: card.borderTop + root.pad + root.tile + root.pad + card.borderBottom
    color: Util.alpha(Commons.Color.background, 0.97)
    borderSpec: Border.surfaceSpec("popups", "border", Commons.Color.popups.border, Math.max(1, Style.space(2)))
    radius: Style.cornerRadius

    RowLayout {
      id: row
      x: card.borderLeft + root.pad
      y: card.borderTop + root.pad
      height: root.tile
      spacing: Style.space(14)

      // The microphone, where the music popup has its cover.
      Rectangle {
        Layout.preferredWidth: root.tile
        Layout.preferredHeight: root.tile
        radius: Style.cornerRadius > 0 ? Style.space(3) : 0
        color: Util.alpha(root.accent, 0.12)
        border.width: 1
        border.color: Util.alpha(root.accent, 0.35)
        Text {
          anchors.centerIn: parent
          text: root.transcribing ? "󰍦" : "󰍬"
          textFormat: Text.PlainText
          font.family: "Iosevka Nerd Font Propo"
          font.pixelSize: Style.font.icon * 1.4
          color: root.accent
          SequentialAnimation on opacity {
            running: root.visible && !root.transcribing && !Style.reduceMotion
            loops: Animation.Infinite
            NumberAnimation { to: 0.55; duration: Style.duration(700); easing.type: Easing.InOutSine }
            NumberAnimation { to: 1; duration: Style.duration(700); easing.type: Easing.InOutSine }
          }
        }
      }

      ColumnLayout {
        spacing: Style.space(2)
        Layout.preferredWidth: Style.space(190)
        Text {
          Layout.fillWidth: true
          text: root.title
          textFormat: Text.PlainText
          elide: Text.ElideRight
          color: root.accent
          font.family: Style.font.family
          font.pixelSize: Style.font.subtitle
          font.bold: true
        }
        Text {
          Layout.fillWidth: true
          visible: root.instruction !== ""
          text: root.instruction
          textFormat: Text.PlainText
          elide: Text.ElideRight
          color: Commons.Color.popups.text
          opacity: 0.8
          font.family: Style.font.family
          font.pixelSize: Style.font.body
        }
      }

      MicVisualizer {
        Layout.preferredWidth: Style.space(150)
        Layout.preferredHeight: root.tile
        active: root.visible
        listening: !root.transcribing
        from: root.accent
        to: root.cyan
      }
    }
  }
}
