import QtQuick
import qs.Commons

// The bar panel header's status (Panel.qml; D202): shown once, as a chip: a dot that is lit (and breathes,
// unless motion is reduced) while Jarvis listens, works, speaks or waits for your answer, and the words.
Rectangle {
  id: chip
  property var p                    // the panel (Panel.qml)
  property real maxWidth: 400
  implicitWidth: chipRow.implicitWidth + Style.space(16)
  implicitHeight: chipRow.implicitHeight + Style.space(8)
  width: Math.min(implicitWidth, maxWidth)
  height: implicitHeight
  radius: height / 2
  readonly property bool lit: p.busy || p.awaiting || p.mood === "listening"
  color: Qt.rgba(p.fg.r, p.fg.g, p.fg.b, lit ? 0.12 : 0.06)
  border.width: 1
  border.color: lit ? Color.accent : Qt.rgba(p.fg.r, p.fg.g, p.fg.b, 0.25)
  Row {
    id: chipRow
    anchors.centerIn: parent
    spacing: Style.space(6)
    Rectangle {
      width: Style.space(7); height: width; radius: width / 2
      anchors.verticalCenter: parent.verticalCenter
      color: !p.alive ? p.dim : chip.lit ? Color.accent : p.fg
      SequentialAnimation on opacity {
        running: chip.lit && !p.reducedMotion && p.opened
        loops: Animation.Infinite
        NumberAnimation { to: 0.3; duration: 600 }
        NumberAnimation { to: 1; duration: 600 }
      }
    }
    Text {
      text: p.statusText
      textFormat: Text.PlainText
      color: chip.lit ? p.fg : p.dim
      font.family: p.font
      font.pixelSize: Style.font.caption
      elide: Text.ElideRight
      // capped by maxWidth, never by the chip's own width (that depends on this text: a layout loop)
      width: Math.min(implicitWidth, Math.max(0, chip.maxWidth - Style.space(30)))
    }
  }
}
