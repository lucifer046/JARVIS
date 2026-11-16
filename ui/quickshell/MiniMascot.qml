// Ported from Auren (MIT License, Copyright (c) 2026 Auren contributors; full text in ui/quickshell/LICENSE-AUREN).
import QtQuick

// The character at bar size, in pixels (one unit = 1 px on a 16 px canvas): Jarvis, Auren, Veyra or
// the plain orb. Bar colour when idle, the character's own colour while Jarvis works, red on errors,
// dim with shut eyes when off. Bobs while active, quicker while listening. A dot when a question waits.
Item {
  id: m

  property string kind: "jarvis"      // jarvis, auren, veyra, orb
  property string mood: "idle"        // off, idle, listening, thinking, working, speaking, error, awaiting
  property color foreground: "white"
  readonly property bool active: mood !== "idle" && mood !== "off"
  readonly property bool lit: active || mood === "awaiting"
  readonly property bool off: mood === "off"
  readonly property color brand: kind === "veyra" ? "#A08BF7" : kind === "auren" ? "#6F92D8" : "#5FE3FF"
  readonly property color skin: off ? Qt.darker(foreground, 1.9) : mood === "error" ? "#e05d5d" : lit ? brand : foreground
  property bool asking: false         // a yes/no question waits: a small dot
  readonly property real u: Math.max(1, Math.floor(width / 16))

  // [x, y, w, h, role]. Roles: s skin, e eye, v visor, l LED eyes, g gold (antenna, ears), t tail tip, h thruster, r chest ring
  readonly property var pixels: {
    var listen = mood === "listening"
    if (kind === "orb") return []          // drawn with circles below
    if (kind === "jarvis") return [        // round body, faceplate, chest ring, brass ears, mitts
      [5, 0, 6, 1, "s"], [4, 1, 8, 1, "s"], [3, 2, 10, 8, "s"], [4, 10, 8, 1, "s"],
      [2, 3, 1, 3, "g"], [13, 3, 1, 3, "g"],
      [4, 3, 8, 3, "v"],
      off ? [5, 5, 2, 1, "l"] : [5, 4, 2, 1, "l"], off ? [9, 5, 2, 1, "l"] : [9, 4, 2, 1, "l"],
      [7, 7, 2, 2, "r"],
      [0, 7, 2, 2, "s"], listen ? [14, 3, 2, 2, "s"] : [14, 7, 2, 2, "s"],
      [7, 11, 2, 1, "h"]
    ]
    if (kind === "veyra") return [
      [3, 0, 1, 1, "s"], [3, 1, 2, 1, "s"], [3, 2, 3, 1, "s"], [12, 0, 1, 1, "s"], [11, 1, 2, 1, "s"], [10, 2, 3, 1, "s"],
      [3, 3, 10, 1, "s"], [2, 4, 12, 5, "s"], [3, 9, 10, 1, "s"],
      [14, 6, 1, 3, "s"], [15, 3, 1, 4, "t"],
      off ? [5, 6, 2, 1, "e"] : [5, 5, 2, 2, "e"], off ? [9, 6, 2, 1, "e"] : [9, 5, 2, 2, "e"],
      [5, 10, 2, 1, "s"], [9, 10, 2, 1, "s"]
    ]
    return [
      [7, 0, 2, 2, "g"],
      [4, 2, 8, 1, "s"], [3, 3, 10, 6, "s"], [4, 9, 8, 1, "s"],
      [5, 4, 6, 3, "v"],
      off ? [6, 6, 1, 1, "v"] : [6, 4, 1, 2, "l"], off ? [9, 6, 1, 1, "v"] : [9, 4, 1, 2, "l"],
      [0, 5, 2, 2, "s"], listen ? [14, 3, 2, 2, "s"] : [14, 5, 2, 2, "s"],
      [7, 11, 2, 1, "h"]
    ]
  }
  readonly property int rows: kind === "veyra" ? 11 : 12

  function colorOf(role) {
    switch (role) {
      case "e": return "#1d1310"
      case "v": return "#151a26"
      case "l": return kind === "jarvis" ? (lit ? "#5FE3FF" : off ? "#3a3f48" : foreground)
                                          : lit ? "#FFD15C" : off ? "#151a26" : foreground
      case "r": return lit ? "#E8FCFF" : off ? "#3a3f48" : foreground     // Jarvis's chest ring
      case "g": return lit ? (kind === "jarvis" ? "#C9A35B" : "#F5B83D") : skin
      case "t": return lit ? "#FFF3FA" : skin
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

  // the plain orb: two rings and a core
  Repeater {
    model: m.kind === "orb" ? [14, 9, 4] : []
    Rectangle {
      required property var modelData
      required property int index
      width: modelData * m.u
      height: width
      radius: width / 2
      anchors.centerIn: parent
      anchors.verticalCenterOffset: Math.round(m.bob) * m.u
      color: index === 2 ? m.skin : "transparent"
      border.color: m.skin
      border.width: index === 2 ? 0 : m.u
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
