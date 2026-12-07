import QtQuick
import QtQuick.Shapes
import "../common"

// Owl (owner's request, 2026-11-17, D111; redrawn as a baby owl 2026-12-07, D268): a fluffy round owlet in warm
// brown, with soft curled ear tufts, a heart-shaped cream face disc, big shiny amber eyes behind thin round brass
// glasses (it is still the wise one), a little hooked beak, pink cheeks, scalloped chest feathers, feathered wings
// and round toes; purple is its colour. It sits behind a little keyboard and types with its wing tips. Built on
// MascotBase; the art is vector paths in stage units (common/Art.qml, common/Limb.qml), like the Panda's.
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
  readonly property bool eyesOpen: (eyes === "normal" || eyes === "wide") && blink < 0.3
  // the face disc: a heart of cream feathers round the eyes (an owl's disc), dipping at the top in the middle
  readonly property string discPath: "M 8 2.9 C 8.7 2.05 11.35 1.95 11.45 4.25 C 11.55 5.95 9.8 6.65 8 6.45 "
                                     + "C 6.2 6.65 4.45 5.95 4.55 4.25 C 4.65 1.95 7.3 2.05 8 2.9 Z"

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
    x = mix(x, r ? 13.0 : 3.0, wAngry); y = mix(y, 9.5 + 0.15 * osc(4, r ? 0.5 : 0), wAngry)  // angry: wings on hips (D269)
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

        // ear tufts: soft curled feathers that stand up and twitch (the left one cyan while hands-free keeps the
        // mic open)
        Repeater {
          model: [-1, 1]
          Item {
            required property var modelData
            readonly property bool mic: modelData < 0 && c.handsFree && !c.off
            readonly property real s: modelData   // mirror the right one
            x: (8 + modelData * 2.75) * c.u   // the base tucked behind the head, so no edge shows
            y: 2.65 * c.u
            rotation: modelData * c.tuft
            Art {
              u: c.u
              ShapePath {
                fillColor: mic ? "#5FE3FF" : c.featherDark
                strokeColor: "transparent"
                PathSvg { path: `M ${-0.95 * s} 0.4 Q ${-0.95 * s} -1.2 ${0.45 * s} -2.3 Q ${0.15 * s} -1.3 `
                                + `${1.0 * s} -0.85 Q ${1.05 * s} -0.2 ${0.95 * s} 0.4 Z` }
              }
            }
          }
        }

        Art {   // the body, the chest, the face disc, a fluff on top
          u: c.u
          ShapePath {   // a round egg of warm feathers, lighter at the top left
            strokeColor: c.featherDark
            strokeWidth: 0.12
            fillGradient: RadialGradient {
              centerX: 6.6; centerY: 3.6; centerRadius: 9; focalX: 6.2; focalY: 3.0
              GradientStop { position: 0; color: c.featherLight }
              GradientStop { position: 0.55; color: c.feather }
              GradientStop { position: 1; color: c.featherDark }
            }
            PathSvg { path: "M 8 1.3 C 11.1 1.3 12.7 3.9 12.7 7.0 C 12.7 9.9 10.9 11.7 8 11.7 "
                            + "C 5.1 11.7 3.3 9.9 3.3 7.0 C 3.3 3.9 4.9 1.3 8 1.3 Z" }
          }
          ShapePath {   // the chest: a soft pale oval
            strokeColor: "transparent"
            fillGradient: RadialGradient {
              centerX: 7.6; centerY: 8.6; centerRadius: 3.6; focalX: 7.4; focalY: 8.4
              GradientStop { position: 0; color: Qt.lighter(c.belly, 1.05) }
              GradientStop { position: 0.75; color: c.belly }
              GradientStop { position: 1; color: Qt.darker(c.belly, 1.08) }
            }
            PathSvg { path: "M 8 6.6 C 10.1 6.6 11.0 8.4 10.9 9.5 C 10.8 10.8 9.6 11.4 8 11.4 "
                            + "C 6.4 11.4 5.2 10.8 5.1 9.5 C 5.0 8.4 5.9 6.6 8 6.6 Z" }
          }
          ShapePath {   // scalloped feathers on the chest: rows of little "u"s
            fillColor: "transparent"
            strokeColor: c.featherLight
            strokeWidth: 0.12
            capStyle: ShapePath.RoundCap
            PathSvg { path: [[6.6, 8.0], [7.6, 8.0], [8.6, 8.0], [6.1, 9.0], [7.1, 9.0], [8.1, 9.0], [9.1, 9.0],
                             [6.6, 10.0], [7.6, 10.0], [8.6, 10.0]].map(function(p) {
                        return `M ${p[0]} ${p[1]} q 0.35 0.4 0.7 0`
                      }).join(" ") }
          }
          ShapePath {   // the face disc, with a darker rim like a real owl's
            strokeColor: Qt.darker(c.feather, 1.1)
            strokeWidth: 0.14
            fillGradient: RadialGradient {
              centerX: 7.6; centerY: 3.9; centerRadius: 4.2; focalX: 7.4; focalY: 3.6
              GradientStop { position: 0; color: Qt.lighter(c.cream, 1.04) }
              GradientStop { position: 0.75; color: c.cream }
              GradientStop { position: 1; color: Qt.darker(c.cream, 1.08) }
            }
            PathSvg { path: c.discPath }
          }
          ShapePath {   // red tint on errors and crashes
            strokeColor: "transparent"
            fillColor: Qt.rgba(1, 0.23, 0.23, 0.22 * Math.max(c.wError, c.wCrash))
            PathSvg { path: c.discPath }
          }
          ShapePath {   // a baby's fluff on the crown
            fillColor: "transparent"
            strokeColor: c.featherLight
            strokeWidth: 0.16
            capStyle: ShapePath.RoundCap
            PathSvg { path: "M 7.5 1.45 Q 7.6 0.9 7.95 0.8 M 8.05 1.4 Q 8.25 0.85 8.6 0.92" }
          }
        }

        // the eyes: big shiny amber eyes with large dark pupils
        CuteEye { u: c.u; size: 1.85; sclera: c.amber; iris: "#20140B"; pupil: "black"; irisRatio: 0.66; ink: c.featherDark
                  x: 6.45 * c.u; y: 4.25 * c.u; shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
        CuteEye { u: c.u; size: 1.85; sclera: c.amber; iris: "#20140B"; pupil: "black"; irisRatio: 0.66; ink: c.featherDark
                  x: 9.55 * c.u; y: 4.25 * c.u; shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
        Repeater {   // a second, smaller shine low in each eye
          model: c.eyesOpen ? [6.45, 9.55] : []
          Rectangle {
            required property var modelData
            width: 0.24 * c.u
            height: width
            radius: width / 2
            x: (modelData - 0.3) * c.u - width / 2
            y: 4.6 * c.u - height / 2
            color: "white"
            opacity: 0.75
            antialiasing: true
          }
        }
        Art {   // thin round brass glasses and their bridge
          u: c.u
          ShapePath {
            fillColor: "transparent"
            strokeColor: c.brass
            strokeWidth: 0.14
            PathSvg { path: "M 5.25 4.25 a 1.2 1.2 0 1 0 2.4 0 a 1.2 1.2 0 1 0 -2.4 0 "
                            + "M 8.35 4.25 a 1.2 1.2 0 1 0 2.4 0 a 1.2 1.2 0 1 0 -2.4 0 M 7.65 4.05 Q 8 3.85 8.35 4.05" }
          }
        }

        // feathered brows above the glasses: always there, they move with the face
        Brows { m: c; color: c.featherDark; gap: 1.6; length: 1.3; thickness: 0.32; x: 8 * c.u; y: 2.75 * c.u
                opacity: 0.5 + 0.5 * c.browShow }
        Repeater {    // pink cheeks: always a little (a baby), more when happy or straining
          model: [-1, 1]
          Rectangle {
            required property var modelData
            width: 1.05 * c.u
            height: 0.58 * c.u
            radius: height / 2
            x: (8 + modelData * 2.55) * c.u - width / 2
            y: 5.6 * c.u
            color: "#F4A6A0"
            opacity: c.off ? 0.1 : 0.35 + 0.4 * Math.max(c.wHappy, c.wDetermined)
            antialiasing: true
          }
        }

        // the beak: a little hooked upper half; the lower one drops (showing the mouth) while speaking
        Item {
          y: 0.55 * c.beakOpen * c.u
          Art {
            u: c.u
            ShapePath {
              fillColor: Qt.darker(c.beak, 1.15)
              strokeColor: "transparent"
              PathSvg { path: "M 7.6 5.45 Q 8 5.4 8.4 5.45 Q 8.25 5.95 8 6.0 Q 7.75 5.95 7.6 5.45 Z" }
            }
          }
        }
        Art {
          u: c.u
          ShapePath {   // the open mouth between the halves
            strokeColor: "transparent"
            fillColor: c.beakOpen >= 0.05 ? "#3A1E25" : "transparent"
            PathSvg { path: "M 7.62 5.4 L 8.38 5.4 L 8.38 " + (5.45 + 0.55 * c.beakOpen) + " L 7.62 " + (5.45 + 0.55 * c.beakOpen) + " Z" }
          }
          ShapePath {   // the upper beak, hooked at the tip, with a shine
            fillColor: c.beak
            strokeColor: Qt.darker(c.beak, 1.4)
            strokeWidth: 0.07
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: "M 7.45 5.0 Q 8 4.8 8.55 5.0 Q 8.5 5.55 8.05 5.95 Q 7.95 6.0 7.9 5.9 Q 7.5 5.55 7.45 5.0 Z" }
          }
          ShapePath {
            strokeColor: "transparent"
            fillColor: Qt.rgba(1, 1, 1, c.off ? 0.15 : 0.4)
            PathSvg { path: "M 7.7 5.0 Q 7.95 4.92 8.15 4.97 Q 7.95 5.08 7.7 5.0 Z" }
          }
        }

        // feet on the ground: three round toes each
        Repeater {
          model: [-1, 1]
          Item {
            required property var modelData
            x: (8 + modelData * 1.8) * c.u
            y: 11.55 * c.u
            Art {
              u: c.u
              ShapePath {
                fillColor: c.beak
                strokeColor: Qt.darker(c.beak, 1.4)
                strokeWidth: 0.07
                PathSvg { path: "M -0.75 -0.35 a 0.27 0.42 0 1 0 0.01 0 Z M 0 -0.4 a 0.27 0.45 0 1 0 0.01 0 Z "
                                + "M 0.75 -0.35 a 0.27 0.42 0 1 0 0.01 0 Z" }
              }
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

      // the wings: feathered, tapered from the shoulder to a rounded tip, in front of the body
      Limb { u: c.u; from: Qt.point(4.0, 6.9 + c.headDrop); to: c.wingL; base: 1.9; tip: 1.1; feathers: true
             fill: c.feather; edge: c.featherDark }
      Limb { u: c.u; from: Qt.point(12.0, 6.9 + c.headDrop); to: c.wingR; base: 1.9; tip: 1.1; feathers: true
             fill: c.feather; edge: c.featherDark }

      Reactions { m: c; halfWidth: 4.2; x: 8 * c.u; y: (1.0 + c.headDrop) * c.u }
    }

    Zzz { m: c; color: c.accent; x: 12.6 * c.u; y: 1.2 * c.u }

    Item {   // the input area: body and wings
      id: hit
      x: 0.5 * c.u
      y: 0.2 * c.u
      width: 15 * c.u
      height: 11.8 * c.u
    }
  }
}
