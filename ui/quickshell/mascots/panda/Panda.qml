import QtQuick
import QtQuick.Shapes
import "../common"

// Panda (owner's request, 2026-11-17, D111; redrawn as a baby panda 2026-12-07, D268): a chubby baby panda that
// sits behind a little keyboard and smiles. A big fluffy head, drooping teardrop eye patches with shiny dark
// eyes, a soft muzzle with a button nose and an "ω" smile, pink cheeks, fuzzy ears, little feet with pink pads;
// green is its colour. Built on MascotBase (clock, moods, blinking, acting).
//
// The art is vector paths (SVG path data) written in stage units and scaled to pixels (common/Art.qml), so it is sharp
// at any size and needs no image files: Quickshell only serves the QML files it finds, and a picture can't blink,
// type or talk. Each part (ears, head, patches, body, feet, paws) is its own path, so each can move.
// The Owl and the Penguin are drawn the same way (D268).
//
//   idle        breathes, blinks, glances around
//   listening   sits tall, a paw cupped at the ear, big eyes, brows up
//   thinking    looks up, a paw on the chin, sways; now and then a light bulb ("aha")
//   working     types on the keyboard (also while you dictate), and acts it out: focused, determined
//               (tongue out, fast typing, steam), "hmm" (paw on the chin), "aha" (light bulb); sweats on long jobs
//   mouse       holds a mouse pointer
//   speaking    the mouth opens with the voice, paws gesture        textOnly: the mouth stays shut
//   yes/no      head tilt, scratching its head, "?"                 stranger: a shrug and a "?"
//   handsFree   the left ear glows cyan: the microphone is open (privacy marker)
//   error       X eyes, worried brows, paws up; asleep: eyes shut, z's; standby: dozing; off: grey
//   crash       after a mishap the head slams onto the keyboard, stars circle it (MascotBase.crash)
//
// The stage is 16 x 13 units, the same as Jarvis, so the shell and the bubble treat them alike.
MascotBase {
  id: c

  // ---- colours (grey when off) --------------------------------------------------------------------
  readonly property color fur: off ? "#c9ccd2" : "#F7F5EF"
  readonly property color furShade: off ? "#aeb2ba" : "#DDD9CE"
  readonly property color ink: off ? "#5a5f6a" : "#23262E"
  readonly property color cheek: "#F4A6A0"
  readonly property color glow: (wError > 0.5 || wCrash > 0.3) ? "#FF5D5D" : (awaiting || stranger) ? "#FFC857" : "#8FD694"

  accent: "#8FD694"
  padX: 4
  padTop: 5
  implicitWidth: (16 + 2 * padX) * u
  implicitHeight: (13 + padTop + 1) * u
  hitbox: hit
  bubbleAnchorY: (wAsk > 0.5 || stranger) ? (padTop - 3.4) * u : (padTop - 0.6) * u

  // the eyes: the base shapes, plus dozing and the puzzled stranger look
  readonly property string eyes: eyeShape !== "normal" ? eyeShape
                               : wDoze > 0.5 ? "sleepy"
                               : wShrug > 0.5 ? "wide" : "normal"

  // ---- the pose -----------------------------------------------------------------------------------
  // a panda sits on the ground: it only bobs a little (hops, a taller back when listening)
  readonly property real hover: hopA + wSpeak * lv * 0.4 + wTall * 0.2
  readonly property real stretchY: 1 + 0.02 * breath * wBreath + 0.04 * wTall + 0.04 * lv * wSpeak
                                   - 0.15 * squashA - 0.04 * wSleep
  readonly property real stretchX: 1 - 0.015 * wTall + 0.15 * squashA + 0.02 * wSleep
  readonly property real lean: wSway * 4 * osc(0.45) + wAsk * 8 + wShrug * 5 * osc(0.6) + wDoze * 4
  readonly property real mouthOpen: textOnly ? 0 : wSpeak * lv

  // where the paws are (centres, in units); each mood pulls them somewhere
  function paw(side) {          // side -1 left, 1 right
    var r = side > 0
    var x = r ? 11.0 : 5.0     // at rest the paws hold the round belly
    var y = 9.5 + 0.2 * osc(0.42, r ? 0.45 : 0.2) * (1 - wSleep)
    x = mix(x, r ? 10.6 : 5.4, wSleep); y = mix(y, 10.4, wSleep)
    if (r) { x = mix(x, 13.0, wListen); y = mix(y, 3.3, wListen) }                          // cupped at the ear
    if (r) { x = mix(x, 9.4, wSway); y = mix(y, 7.6 + 0.15 * Math.max(0, osc(2)), wSway) }   // on the chin
    var wx = mouse ? (r ? 13.2 : 2.8) : (r ? 9.9 : 6.1)                                     // keyboard or mouse
    var wy = mouse ? (r ? 10.0 : 9.0) : 11.2 - 0.6 * typing(r ? 0.5 : 0)
    x = mix(x, wx, wWork); y = mix(y, wy, wWork)
    if (r) { x = mix(x, 9.4, wHmm); y = mix(y, 7.6, wHmm) }                                  // "hmm": paw to the chin
    x += side * wSpeak * lv * 0.4
    y -= wSpeak * lv * 1.2 * pulse(1.1, r ? 0.5 : 0)
    if (r) { x = mix(x, 11.2, wAsk); y = mix(y, 1.0 + 0.2 * osc(2.5), wAsk) }               // scratching its head
    x = mix(x, r ? 14.6 : 1.4, wShrug); y = mix(y, 5.6 + 0.25 * osc(1.2), wShrug)           // a shrug
    x = mix(x, r ? 14.4 : 1.6, wError); y = mix(y, 6.0 + 0.8 * osc(5, r ? 0.5 : 0), wError)
    x = mix(x, r ? 12.4 : 3.6, wAngry); y = mix(y, 9.8 + 0.15 * osc(4, r ? 0.5 : 0), wAngry)  // angry: paws on hips (D269)
    x = mix(x, r ? 12.0 : 4.0, wCrash); y = mix(y, 11.6, wCrash)                            // flat on the keyboard
    x = mix(x, r ? 14.2 : 1.8, wHappy); y = mix(y, 4.6 + 0.3 * osc(3, r ? 0.5 : 0), wHappy)
    return Qt.point(x, y)
  }
  readonly property point pawL: paw(-1)
  readonly property point pawR: paw(1)
  // the head drops onto the keyboard after a mishap (units down, degrees)
  readonly property real headDrop: wCrash * 3.8   // the big head is lower already: 3.8 lands it on the keys
  readonly property real headTilt: wCrash * 9 - wHmm * 7    // "hmm" tilts only the head, never the keyboard

  // ---- art helpers (Art is in ../common: vector paths in stage units) -------------------------------
  // the head's outline: a soft mochi shape, fuller at the cheeks (used for the face and its red tint)
  readonly property string headPath: "M 8 0.6 C 10.9 0.6 12.5 2.3 12.5 4.5 C 12.5 6.4 10.6 7.6 8 7.6 "
                                     + "C 5.4 7.6 3.5 6.4 3.5 4.5 C 3.5 2.3 5.1 0.6 8 0.6 Z"
  // an eye patch around its own centre: an egg, narrow at the top; rotated so it droops outwards
  readonly property string patchPath: "M 0 -1.65 C 0.95 -1.65 1.4 -0.45 1.35 0.45 C 1.3 1.3 0.65 1.75 0 1.75 "
                                      + "C -0.65 1.75 -1.3 1.3 -1.35 0.45 C -1.4 -0.45 -0.95 -1.65 0 -1.65 Z"
  readonly property color pad: off ? "#9a9ea6" : "#E9A3AA"   // the pink pads on paws and feet
  readonly property bool eyesOpen: (eyes === "normal" || eyes === "wide") && blink < 0.3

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
      y: 11.8 * c.u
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
        transform: Scale { origin.x: 8 * c.u; origin.y: 11.5 * c.u; xScale: c.stretchX; yScale: c.stretchY }

        // ---- the body: a chubby pear with a white belly and the black band over the shoulders ----
        Art {
          u: c.u
          ShapePath {   // the body
            strokeColor: c.furShade
            strokeWidth: 0.12
            fillGradient: RadialGradient {
              centerX: 7.2; centerY: 8.6; centerRadius: 5.2; focalX: 7.2; focalY: 8.6
              GradientStop { position: 0; color: Qt.lighter(c.fur, 1.03) }
              GradientStop { position: 0.75; color: c.fur }
              GradientStop { position: 1; color: c.furShade }
            }
            PathSvg { path: "M 8 6.2 C 10.4 6.2 12.2 8.2 12.2 10.0 C 12.2 11.5 10.6 12.2 8 12.2 "
                            + "C 5.4 12.2 3.8 11.5 3.8 10.0 C 3.8 8.2 5.6 6.2 8 6.2 Z" }
          }
          ShapePath {   // the black band over the shoulders (a real panda's "vest"): it runs down into the arms;
                        // the head hides its middle
            strokeColor: "transparent"
            fillColor: c.ink
            PathSvg { path: "M 3.95 9.9 C 3.9 7.6 5.8 6.3 8 6.3 C 10.2 6.3 12.1 7.6 12.05 9.9 "
                            + "C 11.4 9.3 10.6 8.95 10.2 8.9 C 9.4 8.75 8.7 8.7 8 8.7 C 7.3 8.7 6.6 8.75 5.8 8.9 "
                            + "C 5.4 8.95 4.6 9.3 3.95 9.9 Z" }
          }
        }
        // the feet: black, sitting forward, with pink pads (a main pad and three toes)
        Repeater {
          model: [-1, 1]
          Item {
            required property var modelData
            x: (8 + modelData * 2.5) * c.u
            y: 11.55 * c.u
            rotation: modelData * -14
            Art {
              u: c.u
              ShapePath {
                strokeColor: "transparent"
                fillColor: c.ink
                PathSvg { path: "M -1.2 0 C -1.2 -0.85 1.2 -0.85 1.2 0 C 1.2 0.8 -1.2 0.8 -1.2 0 Z" }
              }
              ShapePath {
                strokeColor: "transparent"
                fillColor: c.pad
                PathSvg { path: "M -0.5 0.15 C -0.5 -0.35 0.5 -0.35 0.5 0.15 C 0.5 0.5 -0.5 0.5 -0.5 0.15 Z "
                                + "M -0.75 -0.38 a 0.17 0.17 0 1 0 0.01 0 Z M -0.02 -0.55 a 0.17 0.17 0 1 0 0.01 0 Z "
                                + "M 0.72 -0.38 a 0.17 0.17 0 1 0 0.01 0 Z" }
              }
            }
          }
        }

        // ---- the head (it drops onto the keyboard after a mishap) ----
        Item {
          id: head
          z: 2
          width: parent.width
          height: parent.height
          transform: [
            Translate { y: c.headDrop * c.u },
            Rotation { origin.x: 8 * c.u; origin.y: 4.1 * c.u; angle: c.headTilt }
          ]

          // ears: round and fuzzy, behind the head (cyan inside the left one while hands-free keeps the mic open)
          Repeater {
            model: [-1, 1]
            Item {
              required property var modelData
              readonly property bool mic: modelData < 0 && c.handsFree && !c.off
              x: (8 + modelData * 3.55) * c.u
              y: (1.55 + (modelData > 0 ? c.wListen * 0.3 : 0)) * c.u
              Art {
                u: c.u
                ShapePath {   // the ear, its edge a little uneven like fur
                  strokeColor: "transparent"
                  fillColor: c.ink
                  PathSvg { path: "M 0 -1.55 C 0.95 -1.6 1.6 -0.9 1.55 0 C 1.6 0.95 0.9 1.6 0 1.55 "
                                  + "C -0.95 1.6 -1.6 0.9 -1.55 0 C -1.6 -0.95 -0.9 -1.5 0 -1.55 Z" }
                }
                ShapePath {   // the inside, a shade lighter (cyan: the microphone is open)
                  strokeColor: "transparent"
                  fillColor: mic ? "#5FE3FF" : Qt.lighter(c.ink, 1.6)   // the delegate's own mic flag
                  PathSvg { path: "M 0.25 -0.45 a 0.75 0.75 0 1 0 0.01 0 Z" }
                }
              }
            }
          }

          Art {   // the face: a big soft head, a tuft of fur on top, a lighter muzzle
            u: c.u
            ShapePath {
              strokeColor: c.furShade
              strokeWidth: 0.12
              fillGradient: RadialGradient {
                centerX: 7.0; centerY: 2.9; centerRadius: 6.2; focalX: 6.6; focalY: 2.4
                GradientStop { position: 0; color: Qt.lighter(c.fur, 1.04) }
                GradientStop { position: 0.6; color: c.fur }
                GradientStop { position: 1; color: c.furShade }
              }
              PathSvg { path: c.headPath }
            }
            ShapePath {   // the tuft: three short hairs on the crown
              fillColor: "transparent"
              strokeColor: c.furShade
              strokeWidth: 0.16
              capStyle: ShapePath.RoundCap
              PathSvg { path: "M 7.5 0.75 Q 7.6 0.25 7.9 0.15 M 8 0.7 Q 8.15 0.2 8.5 0.25 M 8.4 0.8 Q 8.7 0.5 9 0.55" }
            }
            ShapePath {   // the muzzle: a soft white bump around the nose and mouth
              strokeColor: "transparent"
              fillGradient: RadialGradient {
                centerX: 8; centerY: 5.6; centerRadius: 1.9; focalX: 8; focalY: 5.4
                GradientStop { position: 0; color: Qt.lighter(c.fur, 1.05) }
                GradientStop { position: 1; color: Qt.rgba(c.fur.r, c.fur.g, c.fur.b, 0) }
              }
              PathSvg { path: "M 8 4.6 C 9.4 4.6 10.0 5.3 10.0 5.9 C 10.0 6.6 9.2 7.0 8 7.0 "
                              + "C 6.8 7.0 6.0 6.6 6.0 5.9 C 6.0 5.3 6.6 4.6 8 4.6 Z" }
            }
            ShapePath {   // red tint on errors and crashes
              strokeColor: "transparent"
              fillColor: Qt.rgba(1, 0.23, 0.23, 0.2 * Math.max(c.wError, c.wCrash))
              PathSvg { path: c.headPath }
            }
          }

          // eye patches: eggs that droop outwards and down, the way a real panda's do
          Repeater {
            model: [-1, 1]
            Item {
              required property var modelData
              x: (8 + modelData * 2.1) * c.u
              y: 4.0 * c.u
              rotation: modelData * -36
              Art {
                u: c.u
                ShapePath { strokeColor: "transparent"; fillColor: c.ink; PathSvg { path: c.patchPath } }
              }
            }
          }
          // the eyes: big, dark and shiny inside the patches (white lines when shut, happy or dizzy)
          CuteEye { u: c.u; size: 1.25; sclera: "#121317"; iris: "#2A211C"; pupil: "#0B0B0C"; irisRatio: 0.9
                    ink: c.fur; x: 6.05 * c.u; y: 3.75 * c.u
                    shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
          CuteEye { u: c.u; size: 1.25; sclera: "#121317"; iris: "#2A211C"; pupil: "#0B0B0C"; irisRatio: 0.9
                    ink: c.fur; x: 9.95 * c.u; y: 3.75 * c.u
                    shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
          Repeater {   // a second, smaller shine low in each eye: what makes cartoon eyes look wet and cute
            model: c.eyesOpen ? [6.05, 9.95] : []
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
          // brows: soft fur-coloured tufts, not black lines (a panda has no dark brows of its own); dark only while
          // angry, so the glare reads (D269)
          Brows { m: c; color: c.wAngry > 0.5 ? c.ink : Qt.darker(c.furShade, 1.45); gap: 2.0; length: 0.85; thickness: 0.24; x: 8 * c.u
                  y: 1.8 * c.u; opacity: c.browShow }

          // cheeks: always a little blush (a baby), more when happy or straining
          Repeater {
            model: [-1, 1]
            Rectangle {
              required property var modelData
              width: 1.35 * c.u
              height: 0.75 * c.u
              radius: height / 2
              x: (8 + modelData * 3.1) * c.u - width / 2
              y: 5.45 * c.u
              color: c.cheek
              opacity: c.off ? 0.1 : 0.4 + 0.4 * Math.max(c.wHappy, c.wDetermined)
              antialiasing: true
            }
          }

          Art {   // the nose: a rounded triangle with a shine; the mouth hangs below it
            u: c.u
            ShapePath {
              strokeColor: "transparent"
              fillColor: c.ink
              PathSvg { path: "M 7.35 4.75 Q 8 4.55 8.65 4.75 Q 8.75 4.95 8.5 5.2 L 8.12 5.55 Q 8 5.65 7.88 5.55 "
                              + "L 7.5 5.2 Q 7.25 4.95 7.35 4.75 Z" }
            }
            ShapePath {
              strokeColor: "transparent"
              fillColor: Qt.rgba(1, 1, 1, c.off ? 0.15 : 0.45)
              PathSvg { path: "M 7.62 4.82 C 7.75 4.74 8.0 4.72 8.1 4.8 C 8.0 4.9 7.75 4.92 7.62 4.82 Z" }
            }
            ShapePath {   // at rest: a little "ω" smile under the nose (hidden while another mouth shows)
              fillColor: "transparent"
              strokeColor: c.mouthShape === "line" && c.mouthOpen < 0.05 ? c.ink : "transparent"
              strokeWidth: 0.16
              capStyle: ShapePath.RoundCap
              joinStyle: ShapePath.RoundJoin
              PathSvg { path: "M 8 5.55 L 8 5.85 M 7.2 5.8 Q 7.6 6.3 8 5.85 Q 8.4 6.3 8.8 5.8" }
            }
            ShapePath {   // happy: a big open smile with a pink tongue
              strokeColor: "transparent"
              fillColor: c.mouthShape === "smile" && c.mouthOpen < 0.05 ? "#3A1E25" : "transparent"
              PathSvg { path: "M 7.05 5.85 Q 8 6.05 8.95 5.85 Q 8.85 7.0 8 7.0 Q 7.15 7.0 7.05 5.85 Z" }
            }
            ShapePath {
              strokeColor: "transparent"
              fillColor: c.mouthShape === "smile" && c.mouthOpen < 0.05 ? "#F27C8C" : "transparent"
              PathSvg { path: "M 7.5 6.75 Q 8 6.35 8.5 6.75 Q 8.3 6.98 8 6.98 Q 7.7 6.98 7.5 6.75 Z" }
            }
          }
          // the other acting mouths (o, tongue, hmm, frown, ouch) are the shared ones; the panda draws its own
          // resting and happy smiles above
          Mouth { m: c; color: c.ink; size: 1.3; speaking: c.mouthOpen; skip: ["line", "smile"]
                  x: 8 * c.u; y: 6.15 * c.u }
          Rectangle {   // speaking: a round open mouth with a pink tongue, opening with the voice
            visible: c.mouthOpen >= 0.05
            width: (0.75 + 0.55 * c.mouthOpen) * c.u
            height: (0.3 + 0.95 * c.mouthOpen) * c.u
            radius: Math.min(width, height) / 2
            x: 8 * c.u - width / 2
            y: 5.8 * c.u
            color: "#3A1E25"
            antialiasing: true
            clip: true
            Rectangle {
              width: parent.width * 0.75
              height: parent.height * 0.5
              radius: height / 2
              x: (parent.width - width) / 2
              y: parent.height * 0.6
              color: "#F27C8C"
              antialiasing: true
            }
          }
        }   // end of the head
      }

      // working (and crashing): the keyboard under the paws
      Keyboard { m: c; ink: c.accent; x: 4.5 * c.u; y: 11.2 * c.u }

      // using the mouse: a pointer held in the right paw
      Pointer {
        m: c
        ink: c.ink
        visible: c.mouse && c.mood === "working"
        x: (c.pawR.x - 0.5) * c.u
        y: (c.pawR.y - 2.4) * c.u
      }

      // the arms and paws, in front of the body: black and chubby, a pink pad on each paw
      Repeater {
        model: [-1, 1]
        Item {
          required property var modelData
          readonly property point p: modelData < 0 ? c.pawL : c.pawR
          // the arm: a black bar from the shoulder to the paw
          readonly property real sx: (8 + modelData * 3.4) * c.u
          readonly property real sy: 8.0 * c.u
          readonly property real dx: p.x * c.u - sx
          readonly property real dy: p.y * c.u - sy
          Rectangle {
            width: Math.sqrt(parent.dx * parent.dx + parent.dy * parent.dy)
            height: 1.75 * c.u
            radius: height / 2
            x: parent.sx
            y: parent.sy - height / 2
            transformOrigin: Item.Left
            rotation: Math.atan2(parent.dy, parent.dx) * 180 / Math.PI
            color: c.ink
            antialiasing: true
          }
          Rectangle {
            width: 2.0 * c.u
            height: 1.9 * c.u
            radius: 0.95 * c.u
            x: parent.p.x * c.u - width / 2
            y: parent.p.y * c.u - height / 2
            color: c.ink
            antialiasing: true
            Rectangle {   // the pink pad
              width: parent.width * 0.42
              height: width * 0.85
              radius: height / 2
              anchors.centerIn: parent
              anchors.verticalCenterOffset: parent.height * 0.08
              color: c.pad
              opacity: 0.85
              antialiasing: true
            }
          }
        }
      }

      // sweat, steam, light bulb, crash stars, "?": around the head, following it down
      Reactions { m: c; halfWidth: 4.3; x: 8 * c.u; y: (0.6 + c.headDrop) * c.u }
    }

    Zzz { m: c; color: c.accent; x: 13.0 * c.u; y: 0.6 * c.u }

    Item {   // the input area: body and paws
      id: hit
      x: 0.5 * c.u
      y: 0.2 * c.u
      width: 15 * c.u
      height: 11.8 * c.u
    }
  }
}
