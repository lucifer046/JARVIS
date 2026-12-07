import QtQuick
import QtQuick.Shapes

// Vector art in stage units (D268): a Shape whose path numbers are units of the character's 16 x 13 stage, scaled to
// pixels by `u`, so a drawing stays sharp at any size. Put ShapePaths with PathSvg data inside:
//
//   Art { u: c.u; ShapePath { fillColor: c.ink; PathSvg { path: "M 8 0.6 C 10.9 0.6 …" } } }
//
// Stroke widths are in units too. Used by the Panda, Owl and Penguin (and Limb).
Shape {
  property real u: 6
  width: 16
  height: 13
  preferredRendererType: Shape.CurveRenderer
  transform: Scale { xScale: u; yScale: u }
}
