import QtQuick
import qs.Commons

// The Jarvis icon in the Omarchy bar (Panel.qml; D202): the pixel character in its mood, a small number when
// something waits for you (things held, a coding agent waiting for your answer), and a thin line under it while
// a focus session runs, shorter as it runs out.
Item {
  id: icon
  property var p                    // the panel (Panel.qml)
  property color foreground: "white"
  implicitWidth: mini.implicitWidth
  implicitHeight: mini.implicitHeight
  MiniMascot {
    id: mini
    anchors.fill: parent
    kind: p.kind
    mood: p.awaiting ? "awaiting" : p.mood
    asking: p.awaiting
    foreground: icon.foreground
  }
  Rectangle {   // D202: things waiting for you (held, an agent waiting): a small number
    readonly property int count: p.heldCount + p.agentsWaiting
    visible: count > 0 && p.alive
    anchors.right: parent.right
    anchors.top: parent.top
    anchors.rightMargin: -width / 3
    anchors.topMargin: -height / 3
    width: Math.max(height, badgeText.implicitWidth + 4)
    height: Math.max(9, Math.round(parent.height * 0.5))
    radius: height / 2
    color: Color.accent
    Text { id: badgeText; anchors.centerIn: parent; text: parent.count > 9 ? "9+" : String(parent.count)
           color: Color.background !== undefined ? Color.background : "black"; font.pixelSize: parent.height * 0.75
           font.bold: true; font.family: p.font }
  }
  Rectangle {   // D202: a focus session runs: a thin line under the character, shorter as it runs out
    visible: p.focusLeft > 0
    anchors.top: parent.bottom
    anchors.topMargin: 1
    anchors.horizontalCenter: parent.horizontalCenter
    width: parent.width * Math.min(1, p.focusLeft / Math.max(60, p.focusMinutes * 60))
    height: 2
    radius: 1
    color: Color.accent
  }
}
