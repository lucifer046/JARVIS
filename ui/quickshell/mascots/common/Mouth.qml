import QtQuick
import QtQuick.Shapes

// A closed mouth that acts out the face (MascotBase.mouthShape), drawn around its centre (this item has
// no size). Speaking is drawn by each character itself (Jarvis: an equaliser, Panda: an opening mouth),
// so this hides while the mouth is open.
//   line, smile, side (a smirk: "hmm"), o (surprised: "aha"), tongue (concentrating), frown, wavy (ouch),
//   grit (gritted teeth: angry, D269)
Item {
  id: mo

  required property Item m             // the MascotBase (mouthShape, mouthOpen is the character's own)
  property color color: "#23262E"
  property real size: 1.4              // the width, in units
  property real speaking: 0            // the character's mouthOpen: hidden above 0.05
  property var skip: []                // shapes the character draws itself (Jarvis keeps its own line and smile)

  readonly property string shape: m.mouthShape
  readonly property real w: size * m.u
  readonly property real h: 0.8 * w
  visible: speaking < 0.05 && skip.indexOf(shape) < 0

  // the shape as an SVG path in a w x h box; its centre is the mouth's centre
  function path(s) {
    var w = mo.w, h = mo.h, cy = h / 2, r = 0.17 * w
    switch (s) {
      case "smile": return `M ${0.1 * w} ${cy - 0.1 * h} Q ${0.5 * w} ${cy + 0.55 * h} ${0.9 * w} ${cy - 0.1 * h}`
      case "frown": return `M ${0.15 * w} ${cy + 0.25 * h} Q ${0.5 * w} ${cy - 0.35 * h} ${0.85 * w} ${cy + 0.25 * h}`
      case "side": return `M ${0.3 * w} ${cy + 0.08 * h} Q ${0.62 * w} ${cy + 0.18 * h} ${0.88 * w} ${cy - 0.18 * h}`
      case "o": return `M ${0.5 * w - r} ${cy} A ${r} ${r} 0 1 0 ${0.5 * w + r} ${cy} A ${r} ${r} 0 1 0 ${0.5 * w - r} ${cy}`
      case "grit": return `M ${0.12 * w} ${cy - 0.2 * h} L ${0.88 * w} ${cy - 0.2 * h} L ${0.88 * w} ${cy + 0.2 * h}`
                          + ` L ${0.12 * w} ${cy + 0.2 * h} Z M ${0.12 * w} ${cy} L ${0.88 * w} ${cy}`
                          + ` M ${0.37 * w} ${cy - 0.2 * h} L ${0.37 * w} ${cy + 0.2 * h}`
                          + ` M ${0.63 * w} ${cy - 0.2 * h} L ${0.63 * w} ${cy + 0.2 * h}`
      case "wavy": return `M ${0.08 * w} ${cy} L ${0.26 * w} ${cy - 0.14 * h} L ${0.44 * w} ${cy + 0.14 * h}`
                          + ` L ${0.62 * w} ${cy - 0.14 * h} L ${0.8 * w} ${cy + 0.14 * h} L ${0.92 * w} ${cy}`
    }
    return `M ${0.25 * w} ${cy} L ${0.75 * w} ${cy}`      // line (and the line above the tongue)
  }

  Rectangle {        // concentrating: the tip of the tongue pokes out of one corner
    visible: mo.shape === "tongue"
    width: 0.32 * mo.w
    height: 0.3 * mo.w
    radius: width / 2
    x: 0.08 * mo.w
    y: -0.02 * mo.w
    color: "#F27C8C"
    border.color: Qt.darker("#F27C8C", 1.4)
    border.width: Math.max(1, 0.06 * mo.m.u)
    antialiasing: true
  }
  Shape {
    x: -mo.w / 2
    y: -mo.h / 2
    width: mo.w
    height: mo.h
    preferredRendererType: Shape.CurveRenderer
    ShapePath {
      fillColor: mo.shape === "grit" ? "white" : "transparent"   // gritted teeth are white
      strokeColor: mo.color
      strokeWidth: Math.max(1, 0.2 * mo.m.u)
      capStyle: ShapePath.RoundCap
      joinStyle: ShapePath.RoundJoin
      PathSvg { path: mo.path(mo.shape) }
    }
  }
}
