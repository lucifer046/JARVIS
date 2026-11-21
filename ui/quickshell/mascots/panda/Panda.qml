import QtQuick
import "../common"

// Panda (owner's request, 2026-11-17, D111): a round, calm panda that sits behind a little keyboard. White
// face and belly, black ears, eye patches and paws, pink cheeks; green is its colour. Built on MascotBase
// (clock, moods, blinking, acting), drawn only with plain shapes.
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
    var x = r ? 12.0 : 4.0
    var y = 8.6 + 0.2 * osc(0.42, r ? 0.45 : 0.2) * (1 - wSleep)
    x = mix(x, r ? 11.0 : 5.0, wSleep); y = mix(y, 10.4, wSleep)
    if (r) { x = mix(x, 12.8, wListen); y = mix(y, 3.9, wListen) }                          // cupped at the ear
    if (r) { x = mix(x, 9.6, wSway); y = mix(y, 6.9 + 0.15 * Math.max(0, osc(2)), wSway) }   // on the chin
    var wx = mouse ? (r ? 13.2 : 2.8) : (r ? 9.9 : 6.1)                                     // keyboard or mouse
    var wy = mouse ? (r ? 10.0 : 9.0) : 11.2 - 0.6 * typing(r ? 0.5 : 0)
    x = mix(x, wx, wWork); y = mix(y, wy, wWork)
    if (r) { x = mix(x, 9.6, wHmm); y = mix(y, 6.9, wHmm) }                                  // "hmm": paw to the chin
    x += side * wSpeak * lv * 0.4
    y -= wSpeak * lv * 1.2 * pulse(1.1, r ? 0.5 : 0)
    if (r) { x = mix(x, 11.4, wAsk); y = mix(y, 1.8 + 0.2 * osc(2.5), wAsk) }               // scratching its head
    x = mix(x, r ? 14.6 : 1.4, wShrug); y = mix(y, 5.6 + 0.25 * osc(1.2), wShrug)           // a shrug
    x = mix(x, r ? 14.4 : 1.6, wError); y = mix(y, 6.0 + 0.8 * osc(5, r ? 0.5 : 0), wError)
    x = mix(x, r ? 12.0 : 4.0, wCrash); y = mix(y, 11.6, wCrash)                            // flat on the keyboard
    x = mix(x, r ? 14.2 : 1.8, wHappy); y = mix(y, 4.6 + 0.3 * osc(3, r ? 0.5 : 0), wHappy)
    return Qt.point(x, y)
  }
  readonly property point pawL: paw(-1)
  readonly property point pawR: paw(1)
  // the head drops onto the keyboard after a mishap (units down, degrees)
  readonly property real headDrop: wCrash * 5.0
  readonly property real headTilt: wCrash * 9 - wHmm * 7    // "hmm" tilts only the head, never the keyboard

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
        transform: Scale { origin.x: 8 * c.u; origin.y: 11.5 * c.u; xScale: c.stretchX; yScale: c.stretchY }

        Rectangle {   // the body: a round white belly with a soft shade underneath
          x: 3.7 * c.u
          y: 5.9 * c.u
          width: 8.6 * c.u
          height: 6.2 * c.u
          radius: 3.1 * c.u
          border.color: c.furShade
          border.width: Math.max(1, 0.18 * c.u)
          antialiasing: true
          gradient: Gradient {
            GradientStop { position: 0; color: c.fur }
            GradientStop { position: 1; color: c.furShade }
          }
        }
        Rectangle {   // the black shoulder band: a panda's arms join it
          x: 3.9 * c.u
          y: 6.5 * c.u
          width: 8.2 * c.u
          height: 1.5 * c.u
          radius: 0.75 * c.u
          color: c.ink
          antialiasing: true
        }

        // ---- the head (it drops onto the keyboard after a mishap) ----
        Item {
          id: head
          z: 2
          width: parent.width
          height: parent.height
          transform: [
            Translate { y: c.headDrop * c.u },
            Rotation { origin.x: 8 * c.u; origin.y: 4 * c.u; angle: c.headTilt }
          ]

          // ears (cyan inside the left one while hands-free keeps the mic open)
          Repeater {
            model: [-1, 1]
            Rectangle {
              required property var modelData
              readonly property bool mic: modelData < 0 && c.handsFree && !c.off
              width: 2.4 * c.u
              height: width
              radius: width / 2
              x: (8 + modelData * 3.3) * c.u - width / 2
              y: 1.5 * c.u - height / 2 + (modelData > 0 ? c.wListen * 0.3 * c.u : 0)
              color: c.ink
              antialiasing: true
              Rectangle {
                width: parent.width * 0.5
                height: width
                radius: width / 2
                anchors.centerIn: parent
                color: parent.mic ? "#5FE3FF" : c.furShade
                opacity: parent.mic ? 0.9 : 0.25
              }
            }
          }

          Rectangle {   // the face: a big round white head
            id: face
            x: 4.8 * c.u
            y: 0.9 * c.u
            width: 6.4 * c.u
            height: 5.9 * c.u
            radius: 3.0 * c.u
            border.color: c.furShade
            border.width: Math.max(1, 0.18 * c.u)
            antialiasing: true
            gradient: Gradient {
              GradientStop { position: 0; color: c.fur }
              GradientStop { position: 1; color: c.furShade }
            }
            Rectangle {   // red tint on errors and crashes
              anchors.fill: parent
              radius: parent.radius
              color: "#FF3B3B"
              opacity: 0.18 * Math.max(c.wError, c.wCrash)
            }
          }

          // eye patches (tilted outwards like a panda's) and the eyes
          Repeater {
            model: [-1, 1]
            Rectangle {
              required property var modelData
              width: 1.9 * c.u
              height: 2.4 * c.u
              radius: width / 2
              x: (8 + modelData * 1.65) * c.u - width / 2
              y: 3.5 * c.u - height / 2
              rotation: modelData * 18
              color: c.ink
              antialiasing: true
            }
          }
          CuteEye { u: c.u; size: 0.95; sclera: "white"; iris: "#2B2B2B"; ink: "white"; x: 6.35 * c.u; y: 3.5 * c.u
                    shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
          CuteEye { u: c.u; size: 0.95; sclera: "white"; iris: "#2B2B2B"; ink: "white"; x: 9.65 * c.u; y: 3.5 * c.u
                    shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY }
          Brows { m: c; color: c.ink; gap: 1.75; length: 1.0; thickness: 0.3; x: 8 * c.u; y: 2.05 * c.u; opacity: c.browShow }

          // cheeks (a blush when happy, and while it strains)
          Repeater {
            model: [-1, 1]
            Rectangle {
              required property var modelData
              width: 1.1 * c.u
              height: 0.6 * c.u
              radius: height / 2
              x: (8 + modelData * 2.6) * c.u - width / 2
              y: 5.0 * c.u
              color: c.cheek
              opacity: 0.15 + 0.45 * Math.max(c.wHappy, c.wDetermined)
              antialiasing: true
            }
          }
          Rectangle {   // the nose
            width: 1.2 * c.u
            height: 0.8 * c.u
            radius: height / 2
            x: 8 * c.u - width / 2
            y: 4.5 * c.u
            color: c.ink
            antialiasing: true
          }
          // the mouth: the acting shape when closed, an opening one while speaking
          Mouth { m: c; color: c.ink; size: 1.3; speaking: c.mouthOpen; x: 8 * c.u; y: 5.75 * c.u }
          Rectangle {
            visible: c.mouthOpen >= 0.05
            width: (0.7 + 0.5 * c.mouthOpen) * c.u
            height: (0.16 + 0.9 * c.mouthOpen) * c.u
            radius: Math.min(width, height) / 2
            x: 8 * c.u - width / 2
            y: 5.45 * c.u
            color: c.ink
            antialiasing: true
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

      // the arms and paws, in front of the body: black, round
      Repeater {
        model: [-1, 1]
        Item {
          required property var modelData
          readonly property point p: modelData < 0 ? c.pawL : c.pawR
          // the arm: a black bar from the shoulder to the paw
          readonly property real sx: (8 + modelData * 3.9) * c.u
          readonly property real sy: 7.2 * c.u
          readonly property real dx: p.x * c.u - sx
          readonly property real dy: p.y * c.u - sy
          Rectangle {
            width: Math.sqrt(parent.dx * parent.dx + parent.dy * parent.dy)
            height: 1.6 * c.u
            radius: height / 2
            x: parent.sx
            y: parent.sy - height / 2
            transformOrigin: Item.Left
            rotation: Math.atan2(parent.dy, parent.dx) * 180 / Math.PI
            color: c.ink
            antialiasing: true
          }
          Rectangle {
            width: 1.9 * c.u
            height: 1.8 * c.u
            radius: 0.9 * c.u
            x: parent.p.x * c.u - width / 2
            y: parent.p.y * c.u - height / 2
            color: c.ink
            antialiasing: true
            Rectangle {   // a soft pad on the paw
              width: parent.width * 0.4
              height: width
              radius: width / 2
              anchors.centerIn: parent
              color: "white"
              opacity: 0.18
            }
          }
        }
      }

      // sweat, steam, light bulb, crash stars, "?": around the head, following it down
      Reactions { m: c; halfWidth: 3.2; x: 8 * c.u; y: (0.9 + c.headDrop) * c.u }
    }

    Zzz { m: c; color: c.accent; x: 12.4 * c.u; y: 1.2 * c.u }

    Item {   // the input area: body and paws
      id: hit
      x: 0.5 * c.u
      y: 0.5 * c.u
      width: 15 * c.u
      height: 11.5 * c.u
    }
  }
}
