import QtQuick
import QtQuick.Shapes
import "../common"

// Owl (owner's request, 2026-11-17, D111): a wise round owl in warm brown, with ear tufts, a cream face
// disc, big amber eyes behind round brass glasses, a small beak and feathered brows; purple is its colour.
// It sits behind a little keyboard and types with its wing tips. Built on MascotBase, plain shapes only.
//
//   idle        breathes, blinks, glances around (the tufts twitch now and then)
//   listening   sits tall, the tufts stand up, eyes wide
//   thinking    looks up, a wing on the chin, sways; now and then a light bulb ("aha")
//   working     types (also while you dictate), and acts it out: focused, determined (fast typing, steam),
//               "hmm" (wing to the chin, one brow up), "aha" (light bulb); sweats on long jobs
//   mouse       holds a mouse pointer
//   speaking    the beak opens with the voice, wings gesture          textOnly: the beak stays shut
//   yes/no      head tilt, scratching its head, "?"                   stranger: a shrug and a "?"
//   handsFree   the left tuft glows cyan: the microphone is open (privacy marker)
//   error       X eyes, worried brows, wings up; asleep: eyes shut, z's; standby: dozing; off: grey
//   crash       after a mishap it face-plants onto the keyboard, stars circle it (MascotBase.crash)
//
// The stage is 16 x 13 units, the same as Jarvis.
MascotBase {
  id: c

  // ---- colours (grey when off) --------------------------------------------------------------------
  readonly property color feather: off ? "#8d9097" : "#8B5E3C"
  readonly property color featherLight: off ? "#a3a6ad" : "#B07A4F"
  readonly property color featherDark: off ? "#6d7077" : "#5E3D24"
  readonly property color cream: off ? "#c9ccd2" : "#F1E2C6"
  readonly property color belly: off ? "#b4b7be" : "#E3C9A0"
  readonly property color amber: off ? "#9a9da4" : "#F5A623"
  readonly property color brass: off ? "#8f8a80" : "#C9A35B"
  readonly property color beak: off ? "#8f8a80" : "#E8A33D"

  accent: "#A78BFA"
  padX: 4
  padTop: 5
  implicitWidth: (16 + 2 * padX) * u
  implicitHeight: (13 + padTop + 1) * u
  hitbox: hit
  bubbleAnchorY: (wAsk > 0.5 || stranger) ? (padTop - 3.4) * u : (padTop - 0.6) * u

  readonly property string eyes: eyeShape !== "normal" ? eyeShape
                               : wDoze > 0.5 ? "sleepy"
                               : wShrug > 0.5 ? "wide" : "normal"

  // ---- the pose -----------------------------------------------------------------------------------
  readonly property real hover: hopA + wSpeak * lv * 0.4 + wTall * 0.3
  readonly property real stretchY: 1 + 0.02 * breath * wBreath + 0.05 * wTall + 0.04 * lv * wSpeak
                                   - 0.15 * squashA - 0.04 * wSleep - 0.12 * wCrash
  readonly property real stretchX: 1 - 0.02 * wTall + 0.15 * squashA + 0.02 * wSleep + 0.06 * wCrash
  readonly property real lean: wSway * 4 * osc(0.45) + wAsk * 8 + wShrug * 5 * osc(0.6) + wDoze * 4
  readonly property real beakOpen: textOnly ? 0 : Math.max(wSpeak * lv, 0.4 * wAha, 0.25 * wCrash)
  // the whole owl is its head: after a mishap it drops and tips forward onto the keyboard
  readonly property real headDrop: wCrash * 1.8
  readonly property real headTilt: wCrash * 8 - wHmm * 6
  // the tufts: up while listening, a twitch now and then while idle
  readonly property real tuft: 10 * wTall - 6 * wSleep + 6 * Math.max(0, osc(0.13)) * Math.max(0, osc(1.7)) * (1 - wSleep)

  // where the wing tips are (centres, in units); each mood pulls them somewhere
  function wing(side) {          // side -1 left, 1 right
    var r = side > 0
    var x = r ? 12.6 : 3.4
    var y = 8.4 + 0.2 * osc(0.42, r ? 0.45 : 0.2) * (1 - wSleep)
    x = mix(x, r ? 11.8 : 4.2, wSleep); y = mix(y, 10.2, wSleep)
    if (r) { x = mix(x, 12.4, wListen); y = mix(y, 3.2, wListen) }                          // cupped at the tuft
    if (r) { x = mix(x, 9.4, wSway); y = mix(y, 7.0 + 0.15 * Math.max(0, osc(2)), wSway) }   // on the chin
    var wx = mouse ? (r ? 13.4 : 2.6) : (r ? 9.9 : 6.1)                                     // keyboard or mouse
    var wy = mouse ? (r ? 10.0 : 9.0) : 11.2 - 0.6 * typing(r ? 0.5 : 0)
    x = mix(x, wx, wWork); y = mix(y, wy, wWork)
    if (r) { x = mix(x, 9.4, wHmm); y = mix(y, 7.0, wHmm) }                                  // "hmm": wing to the chin
    x += side * wSpeak * lv * 0.4
    y -= wSpeak * lv * 1.2 * pulse(1.1, r ? 0.5 : 0)
    if (r) { x = mix(x, 11.6, wAsk); y = mix(y, 1.6 + 0.2 * osc(2.5), wAsk) }               // scratching its head
    x = mix(x, r ? 14.8 : 1.2, wShrug); y = mix(y, 5.6 + 0.25 * osc(1.2), wShrug)           // a shrug
    x = mix(x, r ? 14.6 : 1.4, wError); y = mix(y, 5.8 + 0.8 * osc(5, r ? 0.5 : 0), wError)
    x = mix(x, r ? 12.2 : 3.8, wCrash); y = mix(y, 11.7, wCrash)                            // flat beside the keys
    x = mix(x, r ? 14.4 : 1.6, wHappy); y = mix(y, 4.6 + 0.3 * osc(3, r ? 0.5 : 0), wHappy)
    return Qt.point(x, y)
  }
  readonly property point wingL: wing(-1)
  readonly property point wingR: wing(1)

  // ---- drawing ------------------------------------------------------------------------------------
  Item {
    id: stage
    x: c.padX * c.u
    y: c.padTop * c.u
    width: 16 * c.u
    height: 13 * c.u

    Rectangle {    // shadow on the ground
      width: 8.4 * c.u
      height: 0.9 * c.u
      radius: height / 2
      x: 8 * c.u - width / 2
      y: 12.1 * c.u
      color: "black"
      opacity: c.off ? 0.08 : 0.18
      antialiasing: true
    }

    Item {
      id: rig
      width: parent.width
      height: parent.height
      transform: [
        Rotation { origin.x: 8 * c.u; origin.y: 11.5 * c.u; angle: c.lean },
        Translate { x: c.shakeA * c.u; y: -c.hover * c.u }
      ]

      Item {
        id: torso
        width: 16 * c.u
        height: 13 * c.u
        transform: [
          Scale { origin.x: 8 * c.u; origin.y: 11.5 * c.u; xScale: c.stretchX; yScale: c.stretchY },
          Rotation { origin.x: 8 * c.u; origin.y: 6 * c.u; angle: c.headTilt },
          Translate { y: c.headDrop * c.u }
        ]

        // ear tufts (the left one glows cyan while hands-free keeps the mic open)
        Repeater {
          model: [-1, 1]
          Shape {
            required property var modelData
            readonly property bool mic: modelData < 0 && c.handsFree && !c.off
            x: (8 + modelData * 3.2) * c.u - width / 2
            y: 0.0
            width: 2.2 * c.u
            height: 2.6 * c.u
            rotation: modelData * (12 + c.tuft)
            transformOrigin: Item.Bottom
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
              fillColor: mic ? "#5FE3FF" : c.featherDark
              strokeColor: "transparent"
              startX: 0.2 * c.u; startY: 2.6 * c.u
              PathLine { x: (1.1 + modelData * 0.6) * c.u; y: 0 }
              PathLine { x: 2.0 * c.u; y: 2.6 * c.u }
            }
          }
        }

        Rectangle {   // the body: a round egg of brown feathers
          x: 3.4 * c.u
          y: 1.4 * c.u
          width: 9.2 * c.u
          height: 10.2 * c.u
          radius: 4.6 * c.u
          border.color: c.featherDark
          border.width: Math.max(1, 0.18 * c.u)
          antialiasing: true
          gradient: Gradient {
            GradientStop { position: 0; color: c.featherLight }
            GradientStop { position: 0.6; color: c.feather }
            GradientStop { position: 1; color: c.featherDark }
          }
        }
        Rectangle {   // the belly, with rows of little feather marks
          x: 5.2 * c.u
          y: 6.6 * c.u
          width: 5.6 * c.u
          height: 4.8 * c.u
          radius: 2.8 * c.u
          color: c.belly
          antialiasing: true
          Repeater {
            model: [[1.6, 1.2], [2.8, 1.2], [4.0, 1.2], [2.2, 2.3], [3.4, 2.3], [2.8, 3.4]]
            Rectangle {
              required property var modelData
              width: 0.7 * c.u
              height: 0.35 * c.u
              radius: height / 2
              x: modelData[0] * c.u - width / 2
              y: modelData[1] * c.u
              color: c.featherLight
              opacity: 0.7
            }
          }
        }

        // the face disc: two cream circles round the eyes
        Repeater {
          model: [-1, 1]
          Rectangle {
            required property var modelData
            width: 3.6 * c.u
            height: 3.5 * c.u
            radius: width / 2
            x: (8 + modelData * 1.55) * c.u - width / 2
            y: 4.1 * c.u - height / 2
            color: c.cream
            antialiasing: true
            Rectangle {   // red tint on errors and crashes
              anchors.fill: parent
              radius: parent.radius
              color: "#FF3B3B"
              opacity: 0.2 * Math.max(c.wError, c.wCrash)
            }
          }
        }

        CuteEye { u: c.u; size: 2.0; sclera: c.amber; iris: "#2A1A0E"; pupil: "black"; irisRatio: 0.55; ink: c.featherDark
                  x: 6.45 * c.u; y: 4.1 * c.u; shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
        CuteEye { u: c.u; size: 2.0; sclera: c.amber; iris: "#2A1A0E"; pupil: "black"; irisRatio: 0.55; ink: c.featherDark
                  x: 9.55 * c.u; y: 4.1 * c.u; shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
        // round brass glasses and their bridge
        Repeater {
          model: [-1, 1]
          Rectangle {
            required property var modelData
            width: 2.7 * c.u
            height: width
            radius: width / 2
            x: (8 + modelData * 1.55) * c.u - width / 2
            y: 4.1 * c.u - height / 2
            color: "transparent"
            border.color: c.brass
            border.width: Math.max(1, 0.2 * c.u)
            antialiasing: true
          }
        }
        Rectangle { x: 7.6 * c.u; y: 3.8 * c.u; width: 0.8 * c.u; height: Math.max(1, 0.2 * c.u); color: c.brass }

        // feathered brows above the glasses: always there, they move with the face
        Brows { m: c; color: c.featherDark; gap: 1.6; length: 1.6; thickness: 0.4; x: 8 * c.u; y: 2.45 * c.u
                opacity: 0.55 + 0.45 * c.browShow }

        // the beak: a small hooked triangle; its lower half drops while speaking
        Shape {
          x: 7.35 * c.u
          y: 5.15 * c.u
          width: 1.3 * c.u
          height: 1.6 * c.u
          preferredRendererType: Shape.CurveRenderer
          ShapePath {        // upper beak
            fillColor: c.beak
            strokeColor: Qt.darker(c.beak, 1.5)
            strokeWidth: Math.max(1, 0.08 * c.u)
            joinStyle: ShapePath.RoundJoin
            startX: 0; startY: 0
            PathLine { x: 1.3 * c.u; y: 0 }
            PathLine { x: 0.65 * c.u; y: 1.0 * c.u }
            PathLine { x: 0; y: 0 }
          }
          ShapePath {        // lower beak
            fillColor: Qt.darker(c.beak, 1.15)
            strokeColor: "transparent"
            startX: 0.25 * c.u; startY: (0.35 + 0.6 * c.beakOpen) * c.u
            PathLine { x: 1.05 * c.u; y: (0.35 + 0.6 * c.beakOpen) * c.u }
            PathLine { x: 0.65 * c.u; y: (0.85 + 0.75 * c.beakOpen) * c.u }
          }
        }

        // feet on the ground: three orange toes each
        Repeater {
          model: [-1, 1]
          Row {
            required property var modelData
            x: (8 + modelData * 1.8) * c.u - width / 2
            y: 11.2 * c.u
            spacing: 0.1 * c.u
            Repeater {
              model: 3
              Rectangle { width: 0.45 * c.u; height: 0.8 * c.u; radius: width / 2; color: c.beak; antialiasing: true }
            }
          }
        }
      }

      // working (and crashing): the keyboard under the wings
      Keyboard { m: c; ink: c.accent; x: 4.5 * c.u; y: 11.2 * c.u }

      Pointer {
        m: c
        ink: c.featherDark
        visible: c.mouse && c.mood === "working"
        x: (c.wingR.x - 0.5) * c.u
        y: (c.wingR.y - 2.4) * c.u
      }

      // the wings: a feathered arm from the shoulder to a rounded tip, in front of the body
      Repeater {
        model: [-1, 1]
        Item {
          required property var modelData
          readonly property point p: modelData < 0 ? c.wingL : c.wingR
          readonly property real sx: (8 + modelData * 3.8) * c.u
          readonly property real sy: (6.6 + c.headDrop) * c.u
          readonly property real dx: p.x * c.u - sx
          readonly property real dy: p.y * c.u - sy
          Rectangle {
            width: Math.sqrt(parent.dx * parent.dx + parent.dy * parent.dy) + 0.8 * c.u
            height: 1.7 * c.u
            radius: height / 2
            x: parent.sx - 0.4 * c.u
            y: parent.sy - height / 2
            transformOrigin: Item.Left
            rotation: Math.atan2(parent.dy, parent.dx) * 180 / Math.PI
            border.color: c.featherDark
            border.width: Math.max(1, 0.14 * c.u)
            antialiasing: true
            gradient: Gradient {
              orientation: Gradient.Horizontal
              GradientStop { position: 0; color: c.feather }
              GradientStop { position: 1; color: c.featherDark }
            }
          }
        }
      }

      Reactions { m: c; halfWidth: 4.0; x: 8 * c.u; y: (1.2 + c.headDrop) * c.u }
    }

    Zzz { m: c; color: c.accent; x: 12.4 * c.u; y: 1.2 * c.u }

    Item {   // the input area: body and wings
      id: hit
      x: 0.5 * c.u
      y: 0.5 * c.u
      width: 15 * c.u
      height: 11.5 * c.u
    }
  }
}
