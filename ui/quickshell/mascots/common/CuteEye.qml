import QtQuick
import QtQuick.Shapes

// A round cartoon eye for the animal characters (Panda, Owl, Penguin), drawn around its centre (this item
// has no size). Jarvis uses LedEye instead. A white (or coloured) ball, an iris, a pupil and a shine;
// an upper lid comes down for focused and sleepy.
// Shapes (MascotBase.eyeShape): normal, wide, focused, sleepy, closed, happy (^), x (dizzy).
Item {
  id: eye

  property real u: 6
  property real size: 1.2              // the ball's diameter, in units
  property color sclera: "white"
  property color iris: "#3A2A20"
  property color pupil: "#111111"
  property color ink: "#23262E"        // lids and the line shapes (closed, ^, x)
  property real irisRatio: 0.7         // iris diameter / ball diameter
  property string shape: "normal"
  property real blink: 0               // 0 open .. 1 shut
  property real lookX: 0               // -1..1
  property real lookY: 0

  readonly property bool ball: shape === "normal" || shape === "wide" || shape === "focused" || shape === "sleepy"
  readonly property real d: size * u * (shape === "wide" ? 1.15 : 1)
  // how much of the ball shows from the bottom up: the upper lid comes down (and blinks)
  readonly property real open: (shape === "focused" ? 0.55 : shape === "sleepy" ? 0.4 : 1) * (1 - blink * 0.92)

  // the ball, clipped from the top by the lid
  Item {
    visible: eye.ball
    x: -eye.d / 2
    y: -eye.d / 2 + eye.d * (1 - eye.open)
    width: eye.d
    height: eye.d * eye.open
    clip: true
    Item {
      y: -eye.d * (1 - eye.open)
      width: eye.d
      height: eye.d
      Rectangle { anchors.fill: parent; radius: width / 2; color: eye.sclera; antialiasing: true }
      Rectangle {    // iris, moved by the look
        readonly property real r: eye.d * eye.irisRatio * (eye.shape === "wide" ? 0.85 : 1)
        width: r
        height: r
        radius: r / 2
        x: (eye.d - r) / 2 + eye.lookX * (eye.d - r) * 0.45
        y: (eye.d - r) / 2 + eye.lookY * (eye.d - r) * 0.45
        color: eye.iris
        antialiasing: true
        Rectangle {  // pupil (smaller when wide: surprised)
          width: parent.width * (eye.shape === "wide" ? 0.4 : 0.55)
          height: width
          radius: width / 2
          anchors.centerIn: parent
          color: eye.pupil
          antialiasing: true
        }
        Rectangle {  // the shine
          width: parent.width * 0.32
          height: width
          radius: width / 2
          x: parent.width * 0.52
          y: parent.width * 0.14
          color: "white"
          opacity: 0.9
          antialiasing: true
        }
      }
    }
  }
  Rectangle {        // the lid's edge
    visible: eye.ball && eye.open < 0.98
    width: eye.d * 1.05
    height: Math.max(1, 0.14 * eye.u)
    radius: height / 2
    x: -width / 2
    y: -eye.d / 2 + eye.d * (1 - eye.open) - height / 2
    color: eye.ink
    antialiasing: true
  }

  // closed: a soft downward curve
  Shape {
    visible: eye.shape === "closed"
    x: -eye.d / 2
    y: -0.1 * eye.u
    width: eye.d
    height: eye.d / 2
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
      fillColor: "transparent"
      strokeColor: eye.ink
      strokeWidth: Math.max(1, 0.2 * eye.u)
      capStyle: ShapePath.RoundCap
      startX: 0.1 * eye.d; startY: 0
      PathQuad { x: 0.9 * eye.d; y: 0; controlX: 0.5 * eye.d; controlY: 0.45 * eye.d }
    }
  }
  // ^ happy
  Shape {
    visible: eye.shape === "happy"
    x: -eye.d / 2
    y: -eye.d / 2
    width: eye.d
    height: eye.d
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
      fillColor: "transparent"
      strokeColor: eye.ink
      strokeWidth: Math.max(1, 0.24 * eye.u)
      capStyle: ShapePath.RoundCap
      joinStyle: ShapePath.RoundJoin
      startX: 0.1 * eye.d; startY: 0.7 * eye.d
      PathLine { x: 0.5 * eye.d; y: 0.3 * eye.d }
      PathLine { x: 0.9 * eye.d; y: 0.7 * eye.d }
    }
  }
  // x dizzy
  Repeater {
    model: eye.shape === "x" ? [45, -45] : []
    Rectangle {
      required property var modelData
      width: eye.d * 0.95
      height: Math.max(1, 0.24 * eye.u)
      radius: height / 2
      x: -width / 2
      y: -height / 2
      rotation: modelData
      color: eye.ink
      antialiasing: true
    }
  }
}
