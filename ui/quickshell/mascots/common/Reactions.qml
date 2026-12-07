import QtQuick
import QtQuick.Shapes

// The cartoon effects every character shows around its head (owner's request, 2026-11-17). Place this item
// at the top-centre of the head in stage coordinates, following the head (hover, crash); it has no size.
// halfWidth = half the head's width, in units, so the sweat drop and steam sit at its sides.
//   working long   a sweat drop runs down the side of the head (m.effort)
//   determined     two little steam puffs rise from the head
//   aha            a light bulb pops up above the head
//   crash          stars circle the head, and a sign says why: ? didn't understand, × can't or won't,
//                  ! failed, … froze
//   yes/no, stranger   a question mark
//   angry          a red anger mark pulses at the side of the head, and steam puffs (D269)
// Nothing here animates unless its effect is showing, so an idle character costs nothing extra.
Item {
  id: fx

  required property Item m             // the MascotBase
  property real halfWidth: 3
  readonly property real u: m.u

  // ---------- working: a sweat drop ----------
  Item {
    visible: fx.m.effort > 0.01 && fx.m.wCrash < 0.3
    // slides down, then starts again; tied to the clock only while showing (an idle character costs nothing)
    readonly property real p: visible ? (fx.m.t * 0.7) % 1 : 0
    x: (fx.halfWidth + 0.1) * fx.u
    y: (1.2 + 1.6 * p) * fx.u
    opacity: fx.m.effort * Math.min(1, (1 - p) * 3)
    Rectangle {      // a drop: a circle with a pointed top (a rotated rounded square)
      width: 0.75 * fx.u
      height: width
      radius: width / 2
      color: "#8FD3FF"
      border.color: "#3E8FC7"
      border.width: Math.max(1, 0.08 * fx.u)
      antialiasing: true
      Rectangle {
        width: parent.width * 0.5
        height: width
        x: (parent.width - width) / 2
        y: -width * 0.25
        rotation: 45
        color: "#8FD3FF"
        antialiasing: true
      }
      Rectangle { width: parent.width * 0.22; height: width; radius: width / 2; x: parent.width * 0.25; y: parent.width * 0.3
                  color: "white"; opacity: 0.8 }
    }
  }

  // ---------- determined: steam puffs ----------
  Repeater {
    model: [-1, 1]
    Rectangle {
      required property var modelData
      required property int index
      readonly property real w: Math.max(fx.m.wDetermined, fx.m.wAngry)   // determined, or fuming (D269)
      visible: w > 0.01
      readonly property real p: visible ? (fx.m.t * 1.3 + index * 0.5) % 1 : 0
      width: (0.5 + 0.7 * p) * fx.u
      height: width
      radius: width / 2
      x: (modelData * (fx.halfWidth - 0.4 + 0.6 * p)) * fx.u - width / 2
      y: (0.2 - 1.6 * p) * fx.u
      color: "white"
      opacity: w * 0.7 * (1 - p)
      antialiasing: true
    }
  }

  // ---------- aha: a light bulb ----------
  Item {
    visible: fx.m.wAha > 0.01
    opacity: Math.min(1, fx.m.wAha)
    scale: 0.5 + 0.5 * fx.m.wAha
    y: -2.6 * fx.u
    Repeater {        // rays
      model: 5
      Rectangle {
        required property int index
        readonly property real a: (-150 + index * 30) * Math.PI / 180
        width: 0.18 * fx.u
        height: (0.5 + (fx.m.wAha > 0.01 ? 0.15 * fx.m.pulse(3, index * 0.2) : 0)) * fx.u
        radius: width / 2
        x: Math.cos(a) * 1.25 * fx.u - width / 2
        y: Math.sin(a) * 1.25 * fx.u - height / 2
        rotation: index * 30 - 60
        color: "#FFE27A"
        antialiasing: true
      }
    }
    Rectangle {      // the glass
      width: 1.3 * fx.u
      height: width
      radius: width / 2
      x: -width / 2
      y: -width / 2
      color: "#FFE27A"
      border.color: "#E0A82E"
      border.width: Math.max(1, 0.1 * fx.u)
      antialiasing: true
    }
    Rectangle { width: 0.7 * fx.u; height: 0.45 * fx.u; radius: 0.1 * fx.u; x: -width / 2; y: 0.5 * fx.u
                color: "#9AA0AA"; antialiasing: true }     // the base
  }

  // ---------- crash: stars circling the head, and why ----------
  Repeater {
    model: 3
    Sparkle {
      required property int index
      visible: fx.m.wCrash > 0.6
      readonly property real a: visible ? 2 * Math.PI * (fx.m.t * 0.8 + index / 3) : 0
      opacity: 0.6 + 0.4 * Math.sin(a)          // the ones "behind" the head are dimmer
      size: (0.9 + 0.4 * (0.5 + 0.5 * Math.sin(a))) * fx.u
      color: "#FFE27A"
      x: Math.cos(a) * (fx.halfWidth + 0.4) * fx.u
      y: -0.4 * fx.u + Math.sin(a) * 0.7 * fx.u
    }
  }
  Text {
    visible: fx.m.wCrash > 0.6
    text: fx.m.crashKind === "unheard" ? "?" : fx.m.crashKind === "refused" ? "×" : fx.m.crashKind === "stuck" ? "…" : "!"
    color: "#FFE27A"
    style: Text.Outline
    styleColor: "#5a3d00"
    font.family: "monospace"
    font.bold: true
    font.pixelSize: 2.6 * fx.u
    x: (fx.halfWidth + 1.0) * fx.u
    y: -3.2 * fx.u + (visible ? 0.3 * fx.m.osc(1.2) * fx.u : 0)
    rotation: 10
  }

  // ---------- waiting for a yes or no, or a voice it doesn't know: a question mark ----------
  Text {
    visible: fx.m.wAsk > 0.01 || fx.m.wShrug > 0.01
    opacity: Math.max(fx.m.wAsk, fx.m.wShrug)
    text: "?"
    color: "#FFC857"
    font.family: "monospace"
    font.bold: true
    font.pixelSize: fx.u * (fx.m.wShrug > fx.m.wAsk ? 3 : 4)
    x: (fx.halfWidth + 1.0) * fx.u
    y: -5.6 * fx.u + (visible ? fx.m.osc(0.7) * fx.u * 0.35 : 0)
    rotation: 12
  }

  // ---------- angry: the red anger mark (four curved strokes, as in comics), pulsing (D269) ----------
  Item {
    visible: fx.m.wAngry > 0.01
    x: (fx.halfWidth - 0.6) * fx.u
    y: -0.4 * fx.u
    scale: fx.m.wAngry * (visible ? 1 + 0.12 * fx.m.osc(2.2) : 1)
    Art {
      u: fx.u
      ShapePath {
        fillColor: "transparent"
        strokeColor: "#FF4D4D"
        strokeWidth: 0.26
        capStyle: ShapePath.RoundCap
        PathSvg { path: "M -0.7 -0.22 Q -0.22 -0.22 -0.22 -0.7 M 0.22 -0.7 Q 0.22 -0.22 0.7 -0.22 "
                        + "M 0.7 0.22 Q 0.22 0.22 0.22 0.7 M -0.22 0.7 Q -0.22 0.22 -0.7 0.22" }
      }
    }
  }
}
