import QtQuick

// The little keyboard the animal characters (Panda, Owl, Penguin) type on. Jarvis has its own hologram one.
// Shown while the character works (or types what you dictate) and while its head is down after a mishap
// (MascotBase.crash). Place it in the stage by its top-left corner; it is 7 x 1.5 units.
//   working   two rows of keys; a key lights up each time a paw comes down (MascotBase.typing)
//   crash     the board jolts, every key flickers red
Item {
  id: kb

  required property Item m             // the MascotBase (clock, typing, wWork, wCrash)
  property color ink: "#5FE3FF"        // the colour of a key being pressed
  property color board: "#EDE6D8"      // the keyboard's body
  property color key: "#4A4F5C"        // a key at rest
  readonly property bool hit: m.wCrash > 0.3

  width: 7 * m.u
  height: 1.5 * m.u
  visible: !m.mouse && m.wWork > 0.01 || m.wCrash > 0.01
  opacity: Math.max(m.mouse ? 0 : m.wWork, m.wCrash)

  // the jolt when the head lands: the board dips with the bump's shake
  transform: Translate { y: kb.hit ? Math.abs(m.shakeA) * 0.4 * m.u : 0 }

  Rectangle {     // the body, with a darker front edge so it reads as a slab seen from above
    anchors.fill: parent
    radius: 0.35 * m.u
    color: kb.board
    border.color: kb.hit ? "#FF5D5D" : Qt.darker(kb.board, 1.5)
    border.width: Math.max(1, 0.12 * m.u)
    antialiasing: true
    Rectangle {
      width: parent.width
      height: 0.25 * m.u
      anchors.bottom: parent.bottom
      radius: parent.radius
      color: Qt.darker(kb.board, 1.25)
    }
  }
  Column {
    x: 0.35 * m.u
    y: 0.22 * m.u
    spacing: 0.14 * m.u
    Repeater {
      model: 2
      Row {
        id: keyRow
        required property int index
        spacing: 0.14 * m.u
        x: index * 0.3 * m.u          // the second row is offset, like a real keyboard
        Repeater {
          model: 8 - keyRow.index
          Rectangle {
            required property int index
            // left-hand keys follow the left paw's beat, right-hand keys the right one's
            readonly property real press: !kb.visible ? 0 : kb.m.typing((index < 4 ? 0 : 0.5) + index * 0.11 + keyRow.index * 0.23)
            readonly property bool lit: !kb.hit && kb.m.wWork > 0.5 && press > 0.85
            width: 0.66 * m.u
            height: 0.42 * m.u
            radius: 0.1 * m.u
            color: kb.hit ? "#FF5D5D" : lit ? kb.ink : kb.key
            opacity: kb.hit ? 0.35 + 0.65 * Math.max(0, kb.m.osc(11, index * 0.31)) : 1
            antialiasing: true
          }
        }
      }
    }
  }
}
