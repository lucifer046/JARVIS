import QtQuick
import QtQuick.Shapes
import "../common"

// Penguin (owner's request, 2026-11-17, D111): a chubby navy penguin with a white face and belly, an orange
// beak and feet, and a small red scarf whose end flutters; orange is its colour. It stands behind a little
// keyboard and types with its flippers. Built on MascotBase, plain shapes only.
//
//   idle        breathes, blinks, glances around, a gentle waddle sway
//   listening   stands tall, a flipper at the ear, eyes wide
//   thinking    looks up, a flipper on the chin, sways; now and then a light bulb ("aha")
//   working     types (also while you dictate), and acts it out: focused, determined (fast typing, steam,
//               the scarf flying), "hmm" (flipper to the chin, one brow up), "aha"; sweats on long jobs
//   mouse       holds a mouse pointer
//   speaking    the beak opens with the voice, flippers flap        textOnly: the beak stays shut
//   yes/no      head tilt, scratching its head, "?"                 stranger: a shrug and a "?"
//   handsFree   a cyan dot on the scarf: the microphone is open (privacy marker)
//   error       X eyes, worried brows, flippers up; asleep: eyes shut, z's; standby: dozing; off: grey
//   crash       after a mishap it face-plants onto the keyboard, stars circle it (MascotBase.crash)
//
// The stage is 16 x 13 units, the same as Jarvis.
MascotBase {
  id: c

  // ---- colours (grey when off) --------------------------------------------------------------------
  readonly property color navy: off ? "#6d7077" : "#1F2A44"
  readonly property color navyLight: off ? "#8d9097" : "#34466E"
  readonly property color white: off ? "#c9ccd2" : "#F7F7F2"
  readonly property color whiteShade: off ? "#aeb2ba" : "#DCDDD6"
  readonly property color orange: off ? "#9a9da4" : "#FF9F43"
  readonly property color scarf: off ? "#8f8a80" : "#E0483E"

  accent: "#FF9F43"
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
  // a little waddle while idle, on top of the moods' leans
  readonly property real lean: wSway * 4 * osc(0.45) + wAsk * 8 + wShrug * 5 * osc(0.6) + wDoze * 4
                               + 1.5 * wBreath * osc(0.3) * (1 - wSleep)
  readonly property real beakOpen: textOnly ? 0 : Math.max(wSpeak * lv, 0.4 * wAha, 0.25 * wCrash)
  readonly property real headDrop: wCrash * 1.8
  readonly property real headTilt: wCrash * 8 - wHmm * 6
  // the scarf's end: hangs, swings with the waddle, flies out while determined
  readonly property real scarfAngle: 10 * osc(0.3) * (1 - wSleep) + wDetermined * (40 + 10 * osc(3)) + wSpeak * lv * 15

  // where the flipper tips are (centres, in units); each mood pulls them somewhere
  function flipper(side) {          // side -1 left, 1 right
    var r = side > 0
    var x = r ? 12.9 : 3.1
    var y = 8.6 + 0.2 * osc(0.42, r ? 0.45 : 0.2) * (1 - wSleep)
    x = mix(x, r ? 12.2 : 3.8, wSleep); y = mix(y, 10.0, wSleep)
    if (r) { x = mix(x, 12.4, wListen); y = mix(y, 3.6, wListen) }                          // at the ear
    if (r) { x = mix(x, 9.4, wSway); y = mix(y, 6.6 + 0.15 * Math.max(0, osc(2)), wSway) }   // on the chin
    var wx = mouse ? (r ? 13.4 : 2.6) : (r ? 9.9 : 6.1)                                     // keyboard or mouse
    var wy = mouse ? (r ? 10.0 : 9.0) : 11.2 - 0.6 * typing(r ? 0.5 : 0)
    x = mix(x, wx, wWork); y = mix(y, wy, wWork)
    if (r) { x = mix(x, 9.4, wHmm); y = mix(y, 6.6, wHmm) }                                  // "hmm": to the chin
    x += side * wSpeak * lv * 0.6
    y -= wSpeak * lv * 1.4 * pulse(1.6, r ? 0.5 : 0)                                        // flapping
    if (r) { x = mix(x, 11.6, wAsk); y = mix(y, 1.4 + 0.2 * osc(2.5), wAsk) }               // scratching its head
    x = mix(x, r ? 14.8 : 1.2, wShrug); y = mix(y, 5.6 + 0.25 * osc(1.2), wShrug)           // a shrug
    x = mix(x, r ? 14.6 : 1.4, wError); y = mix(y, 5.8 + 0.8 * osc(5, r ? 0.5 : 0), wError)
    x = mix(x, r ? 12.2 : 3.8, wCrash); y = mix(y, 11.7, wCrash)                            // flat beside the keys
    x = mix(x, r ? 14.4 : 1.6, wHappy); y = mix(y, 4.4 + 0.4 * osc(3, r ? 0.5 : 0), wHappy)
    return Qt.point(x, y)
  }
  readonly property point flipL: flipper(-1)
  readonly property point flipR: flipper(1)

  // ---- drawing ------------------------------------------------------------------------------------
  Item {
    id: stage
    x: c.padX * c.u
    y: c.padTop * c.u
    width: 16 * c.u
    height: 13 * c.u

    Rectangle {    // shadow on the ground
      width: 8.0 * c.u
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

        // feet (behind the body, toes showing)
        Repeater {
          model: [-1, 1]
          Rectangle {
            required property var modelData
            width: 2.2 * c.u
            height: 1.0 * c.u
            radius: height / 2
            x: (8 + modelData * 1.7) * c.u - width / 2
            y: 11.0 * c.u
            color: c.orange
            antialiasing: true
          }
        }

        Rectangle {   // the body: a navy egg
          x: 3.6 * c.u
          y: 0.9 * c.u
          width: 8.8 * c.u
          height: 10.7 * c.u
          radius: 4.4 * c.u
          border.color: Qt.darker(c.navy, 1.4)
          border.width: Math.max(1, 0.18 * c.u)
          antialiasing: true
          gradient: Gradient {
            GradientStop { position: 0; color: c.navyLight }
            GradientStop { position: 1; color: c.navy }
          }
        }
        Rectangle {   // the white belly
          x: 5.0 * c.u
          y: 5.6 * c.u
          width: 6.0 * c.u
          height: 5.8 * c.u
          radius: 3.0 * c.u
          antialiasing: true
          gradient: Gradient {
            GradientStop { position: 0; color: c.white }
            GradientStop { position: 1; color: c.whiteShade }
          }
        }
        // the white face: two round patches round the eyes
        Repeater {
          model: [-1, 1]
          Rectangle {
            required property var modelData
            width: 3.0 * c.u
            height: 3.2 * c.u
            radius: width / 2
            x: (8 + modelData * 1.25) * c.u - width / 2
            y: 2.0 * c.u
            color: c.white
            antialiasing: true
            Rectangle {   // red tint on errors and crashes
              anchors.fill: parent
              radius: parent.radius
              color: "#FF3B3B"
              opacity: 0.2 * Math.max(c.wError, c.wCrash)
            }
          }
        }

        CuteEye { u: c.u; size: 1.15; sclera: "white"; iris: "#1A1A22"; ink: c.navy; irisRatio: 0.75
                  x: 6.75 * c.u; y: 3.5 * c.u; shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
        CuteEye { u: c.u; size: 1.15; sclera: "white"; iris: "#1A1A22"; ink: c.navy; irisRatio: 0.75
                  x: 9.25 * c.u; y: 3.5 * c.u; shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
        Brows { m: c; color: c.navy; gap: 1.25; length: 0.95; thickness: 0.28; x: 8 * c.u; y: 2.45 * c.u; opacity: c.browShow }
        Repeater {    // rosy cheeks (stronger when happy or straining)
          model: [-1, 1]
          Rectangle {
            required property var modelData
            width: 0.9 * c.u
            height: 0.5 * c.u
            radius: height / 2
            x: (8 + modelData * 2.0) * c.u - width / 2
            y: 4.5 * c.u
            color: "#F4A6A0"
            opacity: 0.2 + 0.5 * Math.max(c.wHappy, c.wDetermined)
            antialiasing: true
          }
        }

        // the beak: two orange halves; the lower one drops while speaking
        Rectangle {
          width: 1.5 * c.u
          height: 0.55 * c.u
          radius: height / 2
          x: 8 * c.u - width / 2
          y: 4.35 * c.u
          color: c.orange
          border.color: Qt.darker(c.orange, 1.4)
          border.width: Math.max(1, 0.08 * c.u)
          antialiasing: true
        }
        Rectangle {
          width: 1.2 * c.u
          height: 0.45 * c.u
          radius: height / 2
          x: 8 * c.u - width / 2
          y: (4.65 + 0.7 * c.beakOpen) * c.u
          color: Qt.darker(c.orange, 1.15)
          antialiasing: true
          z: -1
        }

        // the scarf: a red band round the neck, and its end hanging off one side
        Rectangle {
          x: 4.4 * c.u
          y: 5.3 * c.u
          width: 7.2 * c.u
          height: 0.95 * c.u
          radius: height / 2
          color: c.scarf
          border.color: Qt.darker(c.scarf, 1.4)
          border.width: Math.max(1, 0.1 * c.u)
          antialiasing: true
          Rectangle {   // hands-free: the microphone is open
            visible: c.handsFree && !c.off
            width: 0.6 * c.u
            height: width
            radius: width / 2
            x: 1.0 * c.u
            anchors.verticalCenter: parent.verticalCenter
            color: "#5FE3FF"
          }
        }
        Rectangle {
          x: 9.6 * c.u
          y: 5.7 * c.u
          width: 0.9 * c.u
          height: 2.4 * c.u
          radius: 0.3 * c.u
          transformOrigin: Item.Top
          rotation: -c.scarfAngle
          color: c.scarf
          border.color: Qt.darker(c.scarf, 1.4)
          border.width: Math.max(1, 0.1 * c.u)
          antialiasing: true
        }
      }

      Keyboard { m: c; ink: c.accent; x: 4.5 * c.u; y: 11.2 * c.u }

      Pointer {
        m: c
        ink: c.navy
        visible: c.mouse && c.mood === "working"
        x: (c.flipR.x - 0.5) * c.u
        y: (c.flipR.y - 2.4) * c.u
      }

      // the flippers: a navy blade from the shoulder to the tip, in front of the body
      Repeater {
        model: [-1, 1]
        Item {
          required property var modelData
          readonly property point p: modelData < 0 ? c.flipL : c.flipR
          readonly property real sx: (8 + modelData * 3.9) * c.u
          readonly property real sy: (6.6 + c.headDrop) * c.u
          readonly property real dx: p.x * c.u - sx
          readonly property real dy: p.y * c.u - sy
          Rectangle {
            width: Math.sqrt(parent.dx * parent.dx + parent.dy * parent.dy) + 0.7 * c.u
            height: 1.3 * c.u
            radius: height / 2
            x: parent.sx - 0.35 * c.u
            y: parent.sy - height / 2
            transformOrigin: Item.Left
            rotation: Math.atan2(parent.dy, parent.dx) * 180 / Math.PI
            color: c.navy
            border.color: Qt.darker(c.navy, 1.5)
            border.width: Math.max(1, 0.12 * c.u)
            antialiasing: true
          }
        }
      }

      Reactions { m: c; halfWidth: 3.9; x: 8 * c.u; y: (0.9 + c.headDrop) * c.u }
    }

    Zzz { m: c; color: c.accent; x: 12.4 * c.u; y: 1.2 * c.u }

    Item {   // the input area: body and flippers
      id: hit
      x: 0.5 * c.u
      y: 0.5 * c.u
      width: 15 * c.u
      height: 11.5 * c.u
    }
  }
}
