import QtQuick
import QtQuick.Shapes
import "../common"

// Penguin (owner's request, 2026-11-17, D111; redrawn as a baby penguin 2026-12-07, D268): a round navy baby
// penguin with a heart-shaped white face, big shiny eyes, a little rounded orange beak, pink cheeks, a white belly,
// webbed orange feet and a striped red knitted scarf whose fringed end flutters; orange is its colour. It stands
// behind a little keyboard and types with its flippers. Built on MascotBase; the art is vector paths in stage units
// (common/Art.qml, common/Limb.qml), like the Panda's.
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
  readonly property color navyDark: Qt.darker(navy, 1.45)
  readonly property bool eyesOpen: (eyes === "normal" || eyes === "wide") && blink < 0.3
  // the body: one round egg (a penguin's head and body are one), fuller at the bottom
  readonly property string bodyPath: "M 8 0.8 C 11 0.8 12.6 3.5 12.6 6.8 C 12.6 9.8 10.9 11.7 8 11.7 "
                                     + "C 5.1 11.7 3.4 9.8 3.4 6.8 C 3.4 3.5 5 0.8 8 0.8 Z"
  // the face: a white heart round the eyes, dipping at the top in the middle
  readonly property string facePath: "M 8 2.55 C 8.6 1.75 10.95 1.65 11.35 3.6 C 11.65 5.05 10.4 6.05 8 6.05 "
                                     + "C 5.6 6.05 4.35 5.05 4.65 3.6 C 5.05 1.65 7.4 1.75 8 2.55 Z"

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
    x = mix(x, r ? 13.3 : 2.7, wAngry); y = mix(y, 9.6 + 0.15 * osc(4, r ? 0.5 : 0), wAngry)  // angry: flippers out stiff (D269)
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
      y: 11.9 * c.u
      color: "black"
      opacity: c.off ? 0.08 : 0.2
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

        // webbed feet, in front at the bottom: three round toes each
        Repeater {
          model: [-1, 1]
          Item {
            required property var modelData
            x: (8 + modelData * 1.8) * c.u
            y: 11.45 * c.u
            rotation: modelData * -10
            Art {
              u: c.u
              ShapePath {
                fillColor: c.orange
                strokeColor: Qt.darker(c.orange, 1.35)
                strokeWidth: 0.08
                joinStyle: ShapePath.RoundJoin
                PathSvg { path: "M -1.15 0.1 C -1.1 -0.55 1.1 -0.55 1.15 0.1 Q 0.95 0.5 0.6 0.3 "
                                + "Q 0.35 0.6 0 0.35 Q -0.35 0.6 -0.6 0.3 Q -0.95 0.5 -1.15 0.1 Z" }
              }
            }
          }
        }

        Art {   // the body, the belly, the face, a fluff on top
          u: c.u
          ShapePath {   // navy, lighter at the top left
            strokeColor: c.navyDark
            strokeWidth: 0.12
            fillGradient: RadialGradient {
              centerX: 6.6; centerY: 3.2; centerRadius: 9; focalX: 6.2; focalY: 2.6
              GradientStop { position: 0; color: c.navyLight }
              GradientStop { position: 0.55; color: c.navy }
              GradientStop { position: 1; color: c.navyDark }
            }
            PathSvg { path: c.bodyPath }
          }
          ShapePath {   // the white belly
            strokeColor: "transparent"
            fillGradient: RadialGradient {
              centerX: 7.4; centerY: 8.4; centerRadius: 4.2; focalX: 7.2; focalY: 8.2
              GradientStop { position: 0; color: Qt.lighter(c.white, 1.03) }
              GradientStop { position: 0.7; color: c.white }
              GradientStop { position: 1; color: c.whiteShade }
            }
            PathSvg { path: "M 8 6.5 C 10.4 6.5 11.4 8.5 11.3 9.6 C 11.2 11 9.8 11.5 8 11.5 "
                            + "C 6.2 11.5 4.8 11 4.7 9.6 C 4.6 8.5 5.6 6.5 8 6.5 Z" }
          }
          ShapePath {   // the white heart face
            strokeColor: "transparent"
            fillGradient: RadialGradient {
              centerX: 7.4; centerY: 3.3; centerRadius: 4.2; focalX: 7.2; focalY: 3.0
              GradientStop { position: 0; color: Qt.lighter(c.white, 1.03) }
              GradientStop { position: 0.75; color: c.white }
              GradientStop { position: 1; color: c.whiteShade }
            }
            PathSvg { path: c.facePath }
          }
          ShapePath {   // red tint on errors and crashes
            strokeColor: "transparent"
            fillColor: Qt.rgba(1, 0.23, 0.23, 0.22 * Math.max(c.wError, c.wCrash))
            PathSvg { path: c.facePath }
          }
          ShapePath {   // a baby's fluff on the crown
            fillColor: "transparent"
            strokeColor: c.navyLight
            strokeWidth: 0.16
            capStyle: ShapePath.RoundCap
            PathSvg { path: "M 7.5 0.95 Q 7.6 0.4 7.95 0.3 M 8.05 0.9 Q 8.25 0.35 8.6 0.42" }
          }
        }

        // the eyes: big, dark and shiny on the white face
        CuteEye { u: c.u; size: 1.25; sclera: "#15161B"; iris: "#2B2622"; pupil: "#0B0B0C"; irisRatio: 0.9
                  ink: c.navy; x: 6.55 * c.u; y: 3.75 * c.u; shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
        CuteEye { u: c.u; size: 1.25; sclera: "#15161B"; iris: "#2B2622"; pupil: "#0B0B0C"; irisRatio: 0.9
                  ink: c.navy; x: 9.45 * c.u; y: 3.75 * c.u; shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
        Repeater {   // a second, smaller shine low in each eye
          model: c.eyesOpen ? [6.55, 9.45] : []
          Rectangle {
            required property var modelData
            width: 0.2 * c.u
            height: width
            radius: width / 2
            x: (modelData - 0.3) * c.u - width / 2
            y: 4.05 * c.u - height / 2
            color: "white"
            opacity: 0.75
            antialiasing: true
          }
        }
        Brows { m: c; color: c.navy; gap: 1.45; length: 0.85; thickness: 0.24; x: 8 * c.u; y: 2.65 * c.u; opacity: c.browShow }
        Repeater {    // pink cheeks: always a little (a baby), more when happy or straining
          model: [-1, 1]
          Rectangle {
            required property var modelData
            width: 1.1 * c.u
            height: 0.62 * c.u
            radius: height / 2
            x: (8 + modelData * 2.45) * c.u - width / 2
            y: 4.55 * c.u
            color: "#F4A6A0"
            opacity: c.off ? 0.1 : 0.4 + 0.4 * Math.max(c.wHappy, c.wDetermined)
            antialiasing: true
          }
        }

        // the beak: a rounded upper half, and a lower half that drops (showing the mouth) while speaking
        Item {
          y: 0.6 * c.beakOpen * c.u
          Art {
            u: c.u
            ShapePath {
              fillColor: Qt.darker(c.orange, 1.12)
              strokeColor: "transparent"
              PathSvg { path: "M 7.45 4.8 Q 8 4.75 8.55 4.8 Q 8.35 5.35 8 5.4 Q 7.65 5.35 7.45 4.8 Z" }
            }
          }
        }
        Art {
          u: c.u
          ShapePath {   // the open mouth between the halves
            strokeColor: "transparent"
            fillColor: c.beakOpen >= 0.05 ? "#3A1E25" : "transparent"
            PathSvg { path: "M 7.5 4.75 L 8.5 4.75 L 8.5 " + (4.8 + 0.6 * c.beakOpen) + " L 7.5 " + (4.8 + 0.6 * c.beakOpen) + " Z" }
          }
          ShapePath {   // the upper beak, with a shine
            fillColor: c.orange
            strokeColor: Qt.darker(c.orange, 1.35)
            strokeWidth: 0.07
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: "M 7.2 4.5 Q 8 4.2 8.8 4.5 Q 8.65 5.0 8 5.15 Q 7.35 5.0 7.2 4.5 Z" }
          }
          ShapePath {
            strokeColor: "transparent"
            fillColor: Qt.rgba(1, 1, 1, c.off ? 0.15 : 0.4)
            PathSvg { path: "M 7.55 4.48 Q 7.85 4.36 8.15 4.42 Q 7.9 4.55 7.55 4.48 Z" }
          }
        }

        // the scarf: a knitted red band following the neck, with lighter stripes, and its fringed end
        Art {
          u: c.u
          ShapePath {
            fillColor: c.scarf
            strokeColor: Qt.darker(c.scarf, 1.35)
            strokeWidth: 0.09
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: "M 4.05 5.9 Q 8 7.05 11.95 5.9 Q 12.15 6.4 11.95 6.9 Q 8 8.0 4.05 6.9 Q 3.85 6.4 4.05 5.9 Z" }
          }
          ShapePath {   // the knit: two pale stripes along the band
            fillColor: "transparent"
            strokeColor: Qt.lighter(c.scarf, 1.35)
            strokeWidth: 0.12
            capStyle: ShapePath.RoundCap
            PathSvg { path: "M 4.4 6.25 Q 8 7.25 11.6 6.25 M 4.4 6.6 Q 8 7.6 11.6 6.6" }
          }
        }
        Item {   // the end of the scarf, hanging from the knot; it swings and flies out
          x: 9.8 * c.u
          y: 6.9 * c.u
          rotation: -c.scarfAngle
          Art {
            u: c.u
            ShapePath {
              fillColor: c.scarf
              strokeColor: Qt.darker(c.scarf, 1.35)
              strokeWidth: 0.09
              joinStyle: ShapePath.RoundJoin
              PathSvg { path: "M -0.45 0 L 0.45 0 L 0.5 2.2 L -0.4 2.2 Z" }
            }
            ShapePath {   // a pale stripe and the fringe
              fillColor: "transparent"
              strokeColor: Qt.lighter(c.scarf, 1.35)
              strokeWidth: 0.12
              capStyle: ShapePath.RoundCap
              PathSvg { path: "M -0.42 1.0 L 0.47 1.0 M -0.3 2.25 L -0.3 2.6 M 0.05 2.25 L 0.05 2.6 M 0.4 2.25 L 0.4 2.6" }
            }
          }
        }
        Rectangle {   // hands-free: a cyan dot on the scarf, the microphone is open
          visible: c.handsFree && !c.off
          width: 0.6 * c.u
          height: width
          radius: width / 2
          x: 5.4 * c.u - width / 2
          y: 6.55 * c.u - height / 2
          color: "#5FE3FF"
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

      // the flippers: soft tapered blades from the shoulder to the tip, in front of the body
      Limb { u: c.u; from: Qt.point(4.2, 6.8 + c.headDrop); to: c.flipL; base: 1.5; tip: 0.85
             fill: c.navy; edge: c.navyDark }
      Limb { u: c.u; from: Qt.point(11.8, 6.8 + c.headDrop); to: c.flipR; base: 1.5; tip: 0.85
             fill: c.navy; edge: c.navyDark }

      Reactions { m: c; halfWidth: 4.2; x: 8 * c.u; y: (0.8 + c.headDrop) * c.u }
    }

    Zzz { m: c; color: c.accent; x: 12.6 * c.u; y: 1.0 * c.u }

    Item {   // the input area: body and flippers
      id: hit
      x: 0.5 * c.u
      y: 0.5 * c.u
      width: 15 * c.u
      height: 11.5 * c.u
    }
  }
}
