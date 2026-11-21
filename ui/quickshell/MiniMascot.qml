// Ported from Auren (MIT License, Copyright (c) 2026 Auren contributors; full text in ui/quickshell/LICENSE-AUREN).
import QtQuick

// The character at bar size, in pixels (one unit = 1 px on a 16 px canvas): Jarvis, Panda, Owl or Penguin.
// Bar colour when idle, the character's own colour while Jarvis works, red on errors, dim with shut eyes
// when off. Bobs while active, quicker while listening. A dot when a question waits.
Item {
  id: m

  property string kind: "jarvis"      // jarvis, panda, owl, penguin
  property string mood: "idle"        // off, idle, listening, thinking, working, speaking, error, awaiting
  property color foreground: "white"
  readonly property bool active: mood !== "idle" && mood !== "off"
  readonly property bool lit: active || mood === "awaiting"
  readonly property bool off: mood === "off"
  readonly property color brand: kind === "panda" ? "#8FD694" : kind === "owl" ? "#A78BFA" : kind === "penguin" ? "#FF9F43" : "#5FE3FF"
  readonly property color skin: off ? Qt.darker(foreground, 1.9) : mood === "error" ? "#e05d5d" : lit ? brand : foreground
  property bool asking: false         // a yes/no question waits: a small dot
  readonly property real u: Math.max(1, Math.floor(width / 16))

  // [x, y, w, h, role]. Roles: s skin, v dark (visor, patches, eyes), l LED eyes, g gold/orange (ears, beak,
  // feet; the penguin's scarf), o orange (the penguin's beak and feet), r chest ring, h thruster
  readonly property var pixels: {
    var listen = mood === "listening"
    if (kind === "panda") return [         // round head, dark ears and eye patches, a belly
      [3, 0, 3, 2, "v"], [10, 0, 3, 2, "v"],
      [3, 2, 10, 7, "s"], [4, 1, 8, 1, "s"], [4, 9, 8, 1, "s"],
      [4, 4, 3, 3, "v"], [9, 4, 3, 3, "v"],
      off ? [5, 5, 1, 1, "s"] : [5, 4, 1, 2, "s"], off ? [10, 5, 1, 1, "s"] : [10, 4, 1, 2, "s"],
      [7, 7, 2, 1, "v"], [4, 10, 8, 2, "s"]
    ]
    if (kind === "owl") return [           // ear tufts, a round body, two big eyes, a beak, feet
      [3, 0, 2, 2, "s"], [11, 0, 2, 2, "s"], listen ? [2, 0, 1, 1, "s"] : [3, 2, 1, 1, "s"],
      [3, 2, 10, 9, "s"], [4, 11, 8, 1, "s"],
      [4, 3, 4, 4, "v"], [8, 3, 4, 4, "v"],
      off ? [5, 5, 2, 1, "l"] : [5, 4, 2, 2, "l"], off ? [9, 5, 2, 1, "l"] : [9, 4, 2, 2, "l"],
      [7, 7, 2, 2, "g"], [5, 12, 2, 1, "g"], [9, 12, 2, 1, "g"]
    ]
    if (kind === "penguin") return [       // a tall body, a white face, a beak, a scarf, flippers, feet
      [5, 0, 6, 1, "s"], [4, 1, 8, 10, "s"], [5, 11, 6, 1, "s"],
      [5, 2, 6, 3, "v"],
      off ? [6, 4, 1, 1, "s"] : [6, 3, 1, 1, "s"], off ? [9, 4, 1, 1, "s"] : [9, 3, 1, 1, "s"],
      [7, 4, 2, 1, "o"], [4, 6, 8, 1, "g"], [9, 7, 1, 2, "g"],
      [2, 6, 2, 3, "s"], listen ? [12, 3, 2, 3, "s"] : [12, 6, 2, 3, "s"],
      [5, 12, 2, 1, "o"], [9, 12, 2, 1, "o"]
    ]
    return [                               // Jarvis: round body, faceplate, chest ring, brass ears, mitts
      [5, 0, 6, 1, "s"], [4, 1, 8, 1, "s"], [3, 2, 10, 8, "s"], [4, 10, 8, 1, "s"],
      [2, 3, 1, 3, "g"], [13, 3, 1, 3, "g"],
      [4, 3, 8, 3, "v"],
      off ? [5, 5, 2, 1, "l"] : [5, 4, 2, 1, "l"], off ? [9, 5, 2, 1, "l"] : [9, 4, 2, 1, "l"],
      [7, 7, 2, 2, "r"],
      [0, 7, 2, 2, "s"], listen ? [14, 3, 2, 2, "s"] : [14, 7, 2, 2, "s"],
      [7, 11, 2, 1, "h"]
    ]
  }
  readonly property int rows: kind === "jarvis" ? 12 : 13

  function colorOf(role) {
    switch (role) {
      case "v": return "#151a26"
      case "l": return kind === "jarvis" ? (lit ? "#5FE3FF" : off ? "#3a3f48" : foreground)
                                          : lit ? "#F5A623" : off ? "#151a26" : foreground    // the owl's amber eyes
      case "o": return lit ? "#FF9F43" : skin
      case "r": return lit ? "#E8FCFF" : off ? "#3a3f48" : foreground     // Jarvis's chest ring
      case "g": return lit ? (kind === "jarvis" ? "#C9A35B" : kind === "penguin" ? "#E0483E" : "#E8A33D") : skin
      case "h": return active ? "#7FDBFF" : "transparent"
    }
    return skin
  }

  property real bob: 0
  SequentialAnimation on bob {
    running: m.active
    loops: Animation.Infinite
    NumberAnimation { to: -1; duration: m.mood === "listening" ? 180 : 320; easing.type: Easing.OutQuad }
    NumberAnimation { to: 0; duration: m.mood === "listening" ? 180 : 320; easing.type: Easing.InQuad }
    onRunningChanged: if (!running) m.bob = 0
  }

  Item {
    width: 16 * m.u
    height: m.rows * m.u
    anchors.centerIn: parent
    anchors.verticalCenterOffset: Math.round(m.bob) * m.u
    Repeater {
      model: m.pixels
      Rectangle {
        required property var modelData
        x: modelData[0] * m.u
        y: modelData[1] * m.u
        width: modelData[2] * m.u
        height: modelData[3] * m.u
        color: m.colorOf(modelData[4])
      }
    }
  }

  // a question waits for your yes or no
  Rectangle {
    visible: m.asking
    width: Math.max(4, Math.round(parent.width / 4))
    height: width
    radius: width / 2
    anchors.right: parent.right
    anchors.top: parent.top
    anchors.rightMargin: -width / 2
    anchors.topMargin: -width / 3
    color: "#FFC857"
  }
}
