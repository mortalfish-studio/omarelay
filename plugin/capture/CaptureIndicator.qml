import QtQuick
import qs.Commons
import qs.Commons as Commons

Item {
  id: root

  required property string phase
  required property string title
  property string instruction: ""

  readonly property bool transcribing: phase === "processing"
  readonly property color accent: Commons.Color.accent
  readonly property int padding: Style.space(13)
  readonly property int halo: Style.space(7)

  implicitWidth: Math.max(Style.space(252), row.implicitWidth + 2 * padding + Style.space(27)) + 2 * halo
  implicitHeight: Math.max(Style.space(51), row.implicitHeight + Style.space(16)) + 2 * halo

  Rectangle {
    anchors.fill: card
    anchors.margins: -root.halo
    radius: card.radius + root.halo
    color: Util.alpha(root.accent, 0.05)
  }

  Rectangle {
    anchors.fill: card
    anchors.margins: -Style.space(3)
    radius: card.radius + Style.space(3)
    color: Util.alpha(root.accent, 0.12)
  }

  Rectangle {
    id: card
    anchors.fill: parent
    anchors.margins: root.halo
    radius: Math.max(Style.cornerRadius, Style.space(13))
    color: Commons.Color.popups.background
    border.width: Math.max(1, Style.space(1))
    border.color: Util.alpha(root.accent, 0.62)

    Row {
      id: row
      anchors.left: parent.left
      anchors.leftMargin: root.padding
      anchors.verticalCenter: parent.verticalCenter
      spacing: Style.space(11)

      Rectangle {
        width: Style.space(32)
        height: width
        radius: width / 2
        anchors.verticalCenter: row.verticalCenter
        color: Util.alpha(root.accent, 0.14)
        border.color: Util.alpha(root.accent, 0.34)

        Text {
          anchors.centerIn: parent
          textFormat: Text.PlainText
          text: root.transcribing ? "󰍦" : "󰍬"
          font.family: Style.font.family
          font.pixelSize: Style.font.title
          color: root.accent
        }
      }

      Column {
        anchors.verticalCenter: row.verticalCenter
        spacing: Style.space(2)

        Text {
          textFormat: Text.PlainText
          text: root.title
          font.family: Style.font.family
          font.pixelSize: Style.font.title
          font.bold: true
          color: Commons.Color.popups.text
        }

        Text {
          visible: root.instruction !== ""
          textFormat: Text.PlainText
          text: root.instruction
          font.family: Style.font.family
          font.pixelSize: Style.font.body
          color: Util.alpha(Commons.Color.popups.text, 0.74)
        }
      }
    }

    Item {
      width: Style.space(18)
      height: width
      anchors.right: parent.right
      anchors.rightMargin: root.padding
      anchors.verticalCenter: parent.verticalCenter

      Rectangle {
        anchors.centerIn: parent
        width: Style.space(root.transcribing ? 15 : 11)
        height: width
        radius: width / 2
        color: root.transcribing ? "transparent" : Util.alpha(root.accent, 0.18)
        border.width: 1
        border.color: Util.alpha(root.accent, 0.3)

        Rectangle {
          anchors.horizontalCenter: parent.horizontalCenter
          y: root.transcribing ? 0 : (parent.height - height) / 2
          width: Style.space(4)
          height: width
          radius: width / 2
          color: root.accent
        }

        RotationAnimator on rotation {
          from: 0
          to: 360
          duration: Style.duration(950)
          loops: Animation.Infinite
          running: root.visible && root.transcribing && !Style.reduceMotion
        }
      }
    }
  }
}
