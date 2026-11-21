import QtQuick
import QtQuick.Shapes
import "../common"

// The plain orb (v1.7's overlay, kept as a choice for anyone who wants no character, D102): three
// rings in the accent colour. The outer ring pulses while listening, the middle one turns while
// thinking or working, the core follows the voice; a dot while hands-free keeps the mic open, and a
// countdown arc during the follow-up window. Red on errors, amber while it asks, grey when off.
// The stage is 10 x 10 units.
MascotBase {
  id: c

  readonly property color tint: wError > 0.5 ? "#FF5D5D" : off ? "#777777" : (awaiting || stranger) ? "#FFB547"
                                : deep ? "#B48CFF" : "#4FD1FF"
  readonly property real busy: Math.max(wSway, wWork)

  accent: "#4FD1FF"
  padX: 2
  padTop: 2
  implicitWidth: (10 + 2 * padX) * u
  implicitHeight: (10 + 2 * padTop) * u
  hitbox: hit
  bubbleAnchorY: padTop * u

  Item {
    x: c.padX * c.u
    y: c.padTop * c.u
    width: 10 * c.u
    height: 10 * c.u
    scale: 1 + c.lv * 0.2 * Math.max(c.wSpeak, c.wListen) - 0.1 * c.squashA
    opacity: c.asleep ? 0.6 : 1

    Rectangle {   // outer ring: pulses while listening
      anchors.centerIn: parent
      width: 10 * c.u * (1 + 0.1 * c.wListen * c.pulse(0.8))
      height: width
      radius: width / 2
      color: "transparent"
      border.color: c.tint
      border.width: Math.max(1, 0.3 * c.u)
      opacity: 0.8
      antialiasing: true
    }
    Item {        // middle ring: turns while thinking or working
      anchors.centerIn: parent
      width: 6.8 * c.u
      height: width
      rotation: c.t * 260 * c.busy
      Rectangle {
        anchors.fill: parent
        radius: width / 2
        color: "transparent"
        border.color: c.tint
        border.width: Math.max(1, 0.3 * c.u)
        opacity: 0.7
        antialiasing: true
      }
      Rectangle {
        visible: c.busy > 0.05
        width: 1.2 * c.u
        height: width
        radius: width / 2
        x: parent.width / 2 - width / 2
        y: -width / 2
        color: c.tint
        antialiasing: true
      }
    }
    Rectangle {   // core
      anchors.centerIn: parent
      width: 3.4 * c.u * (0.85 + 0.3 * Math.max(c.wSpeak * c.lv, 0.3 * c.breath))
      height: width
      radius: width / 2
      color: c.tint
      opacity: c.mood === "idle" && !c.awaiting ? 0.55 : 1
      antialiasing: true
    }
    Shape {       // follow-up window: a countdown arc outside the rings
      visible: c.follow > 0
      anchors.fill: parent
      anchors.margins: -1.0 * c.u
      preferredRendererType: Shape.CurveRenderer
      ShapePath {
        fillColor: "transparent"
        strokeColor: c.tint
        strokeWidth: Math.max(1, 0.25 * c.u)
        capStyle: ShapePath.RoundCap
        PathAngleArc { centerX: 6 * c.u; centerY: 6 * c.u; radiusX: 5.8 * c.u; radiusY: 5.8 * c.u
                       startAngle: -90; sweepAngle: 360 * c.follow }
      }
    }
    Rectangle {   // hands-free: the mic is open (privacy marker)
      visible: c.handsFree && !c.off
      width: 1.6 * c.u
      height: width
      radius: width / 2
      anchors { right: parent.right; top: parent.top }
      color: c.tint
      border.color: "#0b0f14"
      border.width: Math.max(1, 0.3 * c.u)
    }
    Item { id: hit; anchors.fill: parent }
  }
}
