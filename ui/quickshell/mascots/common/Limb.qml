import QtQuick
import QtQuick.Shapes

// A tapered limb drawn from a shoulder to a tip, in stage units (D268): the Penguin's flippers and the Owl's wings.
// Round at both ends, wider at the shoulder; `feathers` adds three soft feather lines near the tip (the Owl).
//
//   Limb { u: c.u; from: Qt.point(4.1, 6.6); to: c.flipL; base: 1.5; tip: 0.9; fill: c.navy; edge: c.navyDark }
Item {
  id: limb

  property real u: 6
  property point from: Qt.point(0, 0)      // the shoulder, in units
  property point to: Qt.point(1, 0)        // the tip, in units
  property real base: 1.5                  // width at the shoulder, in units
  property real tip: 0.9                   // width at the tip, in units
  property color fill: "#1F2A44"
  property color edge: "#111111"
  property bool feathers: false

  readonly property real len: Math.max(0.6, Math.hypot(to.x - from.x, to.y - from.y))
  readonly property real b: base / 2
  readonly property real t: tip / 2

  // the item has no size, so it turns about the shoulder
  x: from.x * u
  y: from.y * u
  rotation: Math.atan2(to.y - from.y, to.x - from.x) * 180 / Math.PI

  Art {
    u: limb.u
    ShapePath {
      fillColor: limb.fill
      strokeColor: limb.edge
      strokeWidth: 0.1
      joinStyle: ShapePath.RoundJoin
      PathSvg {
        path: `M 0 ${-limb.b} Q ${limb.len * 0.55} ${-limb.b * 1.1} ${limb.len} ${-limb.t} `
              + `A ${limb.t} ${limb.t} 0 0 1 ${limb.len} ${limb.t} `
              + `Q ${limb.len * 0.55} ${limb.b * 1.1} 0 ${limb.b} A ${limb.b} ${limb.b} 0 0 1 0 ${-limb.b} Z`
      }
    }
    ShapePath {   // feather lines near the tip
      fillColor: "transparent"
      strokeColor: limb.feathers ? limb.edge : "transparent"
      strokeWidth: 0.09
      capStyle: ShapePath.RoundCap
      PathSvg {
        path: [0.25, 0.55, 0.85].map(function(f) {
          var x = limb.len - f * Math.min(2, limb.len * 0.6)
          return `M ${x - 0.15} ${-limb.t * 0.85} Q ${x + 0.2} 0 ${x - 0.15} ${limb.t * 0.85}`
        }).join(" ")
      }
    }
  }
}
