import QtQuick

// Two eyebrows that act out the face (MascotBase.face): down and in while focused or determined, up and
// apart when worried or after a crash, one raised when puzzled ("hmm"). Placed at the point midway
// between the eyes, at brow height; this item has no size.
Item {
  id: b

  required property Item m             // the MascotBase (browAngle, browLift, browRaiseR)
  property color color: "#23262E"
  property real gap: 1.2               // from the middle to each brow's centre, in units
  property real length: 1.0            // in units
  property real thickness: 0.28        // in units
  property real reach: 1               // how far the brows move (0.5 = half as much, for a small face)

  Repeater {
    model: [-1, 1]
    Rectangle {
      required property var modelData
      readonly property real lift: (b.m.browLift + (modelData > 0 ? b.m.browRaiseR : 0)) * b.reach
      width: b.length * b.m.u
      height: b.thickness * b.m.u
      radius: height / 2
      x: modelData * b.gap * b.m.u - width / 2
      y: -lift * b.m.u - height / 2
      // the left brow turns by browAngle, the right one by the mirror of it
      rotation: modelData < 0 ? b.m.browAngle * b.reach : -b.m.browAngle * b.reach
      color: b.color
      antialiasing: true
    }
  }
}
