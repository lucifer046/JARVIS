import QtQuick
import QtQuick.Shapes
import "../common"

// Jarvis, the arc-reactor bot (chosen by the owner, v1.18, D102): a small round navy bot with brass
// trim, a dark faceplate with cyan LED eyes, and a glowing ring in its chest that is Jarvis's state
// light. Built on Auren's MascotBase (clock, moods, blinking), drawn only with vector shapes.
//
//   starting     the ring lights up dot by dot, sleepy eyes opening
//   idle         hovers, blinks, glances around; the ring breathes
//   listening    radio rings grow out of the chest with your voice, a hand cupped at the ear
//   thinking     looks up, hand on the chin, the ring spins       deep (Sonnet): violet, faster, sparks
//   working      types on a hologram keyboard (or holds a mouse pointer), eyes narrow
//   dictating    writes on a hologram pad with a pen
//   speaking     the mouth is a small equaliser, the ring pulses with the voice, hands gesture
//   textOnly     the mouth stays shut (answers are only in the bubble)
//   yes/no       head tilt, scratching its head, "?"
//   stranger     a shrug, both hands up, a small "?" ("voice not recognised")
//   follow-up    a countdown arc around the ring
//   handsFree    the left ear glows: the microphone is open (privacy marker)
//   standby      dozing: half-closed eyes, the ring dim
//   error        red ring and eyes, dizzy, sparks; asleep: sinks, eyes shut, z's; off: grey
//   acting       (D111) while working the face changes: LED brows and mouth go focused, determined (fast
//                typing, steam), "hmm" (hand to the chin) or "aha" (a light bulb); sweats on long jobs
//   crash        after a mishap it face-plants onto its hologram keyboard, stars circle it (MascotBase.crash)
//
// The stage is 16 x 13 units.
MascotBase {
  id: c

  // ---- colours (grey when Jarvis is off) ----------------------------------------------------------
  readonly property color shell: off ? "#7a808a" : "#22314F"
  readonly property color shellLight: off ? "#9097a2" : "#3A5482"
  readonly property color shellDark: off ? "#5d626b" : "#172238"
  readonly property color edge: off ? "#4b4f57" : "#0E1626"
  readonly property color brass: off ? "#8f8a80" : "#C9A35B"
  readonly property color plate: "#070B14"
  // red on errors, crashes and when angry (D269: red LED eyes on your behalf)
  readonly property color glow: wError > 0.5 || wCrash > 0.3 || wAngry > 0.5 ? "#FF5D5D" : off ? "#5a5f6a" : deep ? "#B48CFF"
                                : (awaiting || stranger) ? "#FFC857" : "#5FE3FF"
  readonly property color hot: wError > 0.5 || wCrash > 0.3 || wAngry > 0.5 ? "#FFD6D6" : deep ? "#EFE4FF" : "#E8FCFF"

  accent: "#5FE3FF"
  padX: 4
  padTop: 5
  implicitWidth: (16 + 2 * padX) * u
  implicitHeight: (13 + padTop + 1) * u
  hitbox: hit
  bubbleAnchorY: (wAsk > 0.5 || stranger || deep) ? (padTop - 3.4) * u : (padTop - 0.6) * u
  extraLively: wWrite > 0.01 || follow > 0 || mood === "starting"

  // ---- Jarvis's own mood weights (eased like the base ones; wHappy, wShrug, wDoze are in MascotBase) ----
  property real wWrite: dictating && !off && (mood === "idle" || mood === "listening" || mood === "working") ? 1 : 0
  property real wDeep: deep && mood === "thinking" ? 1 : 0
  Behavior on wWrite { NumberAnimation { duration: 300 } }
  Behavior on wDeep { NumberAnimation { duration: 400 } }

  // the eyes: the base shapes, plus dozing (standby), starting up and the puzzled stranger look
  readonly property string eyes: eyeShape !== "normal" ? eyeShape
                               : mood === "starting" ? (pulse(0.8) > 0.5 ? "sleepy" : "normal")
                               : wDoze > 0.5 ? "sleepy"
                               : wShrug > 0.5 ? "wide"
                               : wWrite > 0.5 ? "focused" : "normal"

  // ---- the pose ------------------------------------------------------------------------------------
  // how high it floats (units): a slow hover, hops, sinking when asleep, lower when dozing
  readonly property real hover: hopA + wSpeak * lv * 0.6 + wTall * 0.4 + (1 - wSleep) * 0.3 * osc(0.42)
                                - wSleep * 1.0 - wDoze * 0.4
  readonly property real stretchY: 1 + 0.025 * breath * wBreath + 0.05 * wTall + 0.05 * lv * wSpeak
                                   - 0.15 * squashA - 0.03 * wSleep
  readonly property real stretchX: 1 - 0.02 * wTall - 0.03 * lv * wSpeak + 0.15 * squashA + 0.02 * wSleep
  readonly property real lean: wSway * 4 * osc(0.45) + wAsk * 8 + wSpeak * lv * 2.5 * osc(0.8)
                               + wShrug * 5 * osc(0.6) + wDoze * 4
  // the chest ring: how fast its dots turn (degrees) and how bright its core is (0..1)
  property real ringAngle: 0
  readonly property real ringSpeed: off ? 0 : 20 + 200 * wSway + 320 * wDeep + 260 * wWork + 120 * wWrite
  property real lastT: 0
  onTChanged: { ringAngle = (ringAngle + ringSpeed * Math.max(0, t - lastT)) % 360; lastT = t }  // turns with the clock
  readonly property real core: off ? 0.15 : 0.35 + 0.65 * Math.max(wSpeak * lv, wListen * lv, 0.35 * breath * (1 - wDoze),
                                                                  wSway * pulse(1.2), wError * pulse(4))
  readonly property real mouthOpen: textOnly ? 0 : wSpeak * lv
  readonly property int litDots: mood === "starting" ? Math.floor(t * 4) % 7 : 6

  // where the hands are (centres, in units): at the sides, then each mood pulls them somewhere
  function hand(side) {        // side -1 left, 1 right
    var r = side > 0
    var x = r ? 14.6 : 1.4
    var y = 7.6 + 0.28 * osc(0.42, r ? 0.45 : 0.2) * (1 - wSleep)
    x = mix(x, r ? 13.6 : 2.4, wSleep); y = mix(y, 10.2, wSleep)
    if (r) { x = mix(x, 13.7, wListen); y = mix(y, 4.0, wListen) }                       // cupped at the ear
    if (r) { x = mix(x, 10.6, wSway); y = mix(y, 7.0 + 0.15 * Math.max(0, osc(2)), wSway) }  // on the chin
    var wx = mouse ? (r ? 14.4 : 1.6) : (r ? 9.8 : 6.2)                                // keyboard or mouse
    var wy = mouse ? (r ? 9.6 : 8.6) : 11.0 - 0.45 * typing(r ? 0.5 : 0)
    x = mix(x, wx, wWork * (1 - wWrite)); y = mix(y, wy, wWork * (1 - wWrite))
    if (r) { x = mix(x, 10.6, wHmm); y = mix(y, 7.0, wHmm) }                              // "hmm": hand to the chin
    // dictating: the left hand holds the pad, the right one writes across it
    x = mix(x, r ? 9.0 + 1.6 * osc(0.9) : 5.2, wWrite); y = mix(y, r ? 10.6 + 0.2 * osc(3.1) : 11.2, wWrite)
    x += side * wSpeak * lv * 0.4
    y -= wSpeak * lv * 1.4 * pulse(1.1, r ? 0.5 : 0)
    if (r) { x = mix(x, 12.2, wAsk); y = mix(y, 1.6 + 0.2 * osc(2.5), wAsk) }            // scratching its head
    x = mix(x, r ? 15.6 : 0.4, wShrug); y = mix(y, 5.4 + 0.25 * osc(1.2), wShrug)        // a shrug
    x = mix(x, r ? 15.4 : 0.6, wError); y = mix(y, 6.0 + 0.8 * osc(5, r ? 0.5 : 0), wError)
    x = mix(x, r ? 13.4 : 2.6, wAngry); y = mix(y, 9.2 + 0.15 * osc(4, r ? 0.5 : 0), wAngry)  // angry: fists on hips (D269)
    x = mix(x, r ? 12.4 : 3.6, wCrash); y = mix(y, 11.6, wCrash)                          // flat beside the keys
    x = mix(x, r ? 15.2 : 0.8, wHappy); y = mix(y, 4.4 + 0.3 * osc(3, r ? 0.5 : 0), wHappy)
    return Qt.point(x, y)
  }
  readonly property point handL: hand(-1)
  readonly property point handR: hand(1)
  // after a mishap the body drops and tips forward onto the hologram keyboard (units down, degrees)
  readonly property real headDrop: wCrash * 1.9
  readonly property real headTilt: wCrash * 8 - wHmm * 5

  // ---- drawing -------------------------------------------------------------------------------------
  Item {
    id: stage
    x: c.padX * c.u
    y: c.padTop * c.u
    width: 16 * c.u
    height: 13 * c.u

    // shadow on the ground: smaller and fainter the higher it floats
    Rectangle {
      readonly property real k: Math.max(0.5, 1 - (c.hover + 1) * 0.12)
      width: 6.5 * c.u * k
      height: 0.8 * c.u
      radius: height / 2
      x: 8 * c.u - width / 2
      y: 12.1 * c.u
      color: "black"
      opacity: c.off ? 0.08 : 0.18 * k
      antialiasing: true
    }

    Item {
      id: rig
      width: parent.width
      height: parent.height
      transform: [
        Rotation { origin.x: 8 * c.u; origin.y: 10 * c.u; angle: c.lean },
        Translate { x: c.shakeA * c.u; y: -c.hover * c.u }
      ]

      // hover glow under the body (off while asleep)
      Repeater {
        model: [[3.4, 1.0, 0.2], [2.0, 0.6, 0.45]]
        Rectangle {
          required property var modelData
          readonly property real f: c.off ? 0 : (1 - c.wSleep) * (0.75 + 0.25 * c.pulse(5))
          width: modelData[0] * c.u
          height: modelData[1] * c.u
          radius: height / 2
          x: 8 * c.u - width / 2
          y: 10.5 * c.u
          color: c.glow
          opacity: modelData[2] * f
          antialiasing: true
        }
      }

      Item {
        id: torso
        width: 16 * c.u
        height: 13 * c.u
        transform: [
          Scale { origin.x: 8 * c.u; origin.y: 10 * c.u; xScale: c.stretchX; yScale: c.stretchY - 0.1 * c.wCrash },
          Rotation { origin.x: 8 * c.u; origin.y: 5 * c.u; angle: c.headTilt },
          Translate { y: c.headDrop * c.u }
        ]

        // brass ear discs; the left one is the microphone light while hands-free keeps the mic open
        Repeater {
          model: [-1, 1]
          Rectangle {
            required property var modelData
            readonly property bool mic: modelData < 0 && c.handsFree && !c.off
            x: (8 + modelData * 4.75 - 0.6) * c.u
            y: 3.3 * c.u
            width: 1.2 * c.u
            height: 2.4 * c.u
            radius: 0.55 * c.u
            color: mic ? "#5FE3FF" : c.wListen > 0.01 ? Qt.lighter(c.brass, 1 + 0.25 * c.lv * c.wListen) : c.brass
            border.color: Qt.darker(c.brass, 1.6)
            border.width: Math.max(1, 0.12 * c.u)
            antialiasing: true
            Rectangle {   // the mic light's halo
              visible: parent.mic
              anchors.centerIn: parent
              width: parent.width * 2.2
              height: parent.height * 1.6
              radius: width / 2
              color: "#5FE3FF"
              opacity: 0.25 + 0.1 * c.pulse(0.5)
              z: -1
            }
          }
        }

        // the body: an egg, lit from above
        Rectangle {
          x: 3.5 * c.u
          y: 1.2 * c.u
          width: 9 * c.u
          height: 9.4 * c.u
          radius: 4.5 * c.u
          border.color: c.edge
          border.width: Math.max(1, 0.2 * c.u)
          antialiasing: true
          gradient: Gradient {
            GradientStop { position: 0; color: c.shellLight }
            GradientStop { position: 0.55; color: c.shell }
            GradientStop { position: 1; color: c.shellDark }
          }
        }
        Rectangle {   // a highlight on the top
          x: 5.0 * c.u
          y: 1.75 * c.u
          width: 3.0 * c.u
          height: 0.5 * c.u
          radius: height / 2
          color: "white"
          opacity: 0.22
          antialiasing: true
        }

        // the faceplate: eyes and a small mouth light
        Rectangle {
          x: 4.6 * c.u
          y: 2.5 * c.u
          width: 6.8 * c.u
          height: 3.5 * c.u
          radius: 1.75 * c.u
          color: c.plate
          border.color: c.brass
          border.width: Math.max(1, 0.14 * c.u)
          antialiasing: true
          Rectangle {   // red tint on errors
            anchors.fill: parent
            radius: parent.radius
            color: "#FF3B3B"
            opacity: 0.22 * c.wError
          }
        }
        // angry (D269): the LED bars slant down towards the middle, a glare
        LedEye { u: c.u * 0.85; led: c.glow; core: c.hot; x: 6.8 * c.u; y: 4.0 * c.u; rotation: 16 * c.wAngry
                 shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY; opacity: 1 - 0.4 * c.wDoze }
        LedEye { u: c.u * 0.85; led: c.glow; core: c.hot; x: 9.2 * c.u; y: 4.0 * c.u; rotation: -16 * c.wAngry
                 shape: c.eyes; blink: c.blink; lookX: c.lookX; lookY: c.lookY; opacity: 1 - 0.4 * c.wDoze }
        // LED brows: only while it acts (working, thinking, puzzled, an error); half the reach, the plate is small
        Brows { m: c; color: c.glow; gap: 1.2; length: 1.2; thickness: 0.2; reach: 0.5; x: 8 * c.u; y: 2.95 * c.u
                opacity: c.browShow * (c.off ? 0 : 0.9) }
        // mouth: a dim line, a smile when happy, an equaliser while speaking (shut when text only);
        // the acting shapes (frown, smirk, o, tongue, wavy) come from Mouth
        Mouth { m: c; color: c.glow; size: 1.2; speaking: c.mouthOpen; skip: ["line", "smile"]; x: 8 * c.u; y: 5.35 * c.u }
        Rectangle {
          visible: c.mouthOpen < 0.05 && !c.happy && c.mouthShape === "line"
          width: 1.0 * c.u
          height: 0.18 * c.u
          radius: height / 2
          x: 8 * c.u - width / 2
          y: 5.35 * c.u
          color: c.glow
          opacity: c.off ? 0.3 : 0.55
          antialiasing: true
        }
        Shape {
          visible: c.happy && c.mouthOpen < 0.05
          x: 7.3 * c.u
          y: 4.95 * c.u
          width: 1.4 * c.u
          height: 0.8 * c.u
          preferredRendererType: Shape.CurveRenderer
          ShapePath {
            fillColor: "transparent"
            strokeColor: c.glow
            strokeWidth: 0.2 * c.u
            capStyle: ShapePath.RoundCap
            startX: 0.1 * c.u; startY: 0.2 * c.u
            PathQuad { x: 1.3 * c.u; y: 0.2 * c.u; controlX: 0.7 * c.u; controlY: 0.9 * c.u }
          }
        }
        Row {
          visible: c.mouthOpen >= 0.05
          spacing: 0.16 * c.u
          x: 8 * c.u - width / 2
          y: 4.85 * c.u
          height: 1.0 * c.u
          Repeater {
            model: 5
            Rectangle {
              required property int index
              width: 0.24 * c.u
              height: Math.min(1.0, 0.18 + c.mouthOpen * (0.5 + 0.6 * c.pulse(2.3 + index * 0.7, index * 0.21))) * c.u
              radius: width / 2
              y: (1.0 * c.u - height) / 2
              color: c.glow
              antialiasing: true
            }
          }
        }

        // the chest ring: Jarvis's state light
        Item {
          id: ring
          x: 8 * c.u
          y: 7.9 * c.u

          // listening: radio rings growing out of it with your voice
          Repeater {
            model: 3
            Rectangle {
              required property int index
              readonly property real p: (c.t * 1.1 + index / 3) % 1
              visible: c.wListen > 0.01
              width: (2.8 + p * (3.4 + 2.0 * c.lv)) * c.u
              height: width
              radius: width / 2
              x: -width / 2
              y: -height / 2
              color: "transparent"
              border.color: c.glow
              border.width: Math.max(1, 0.2 * c.u)
              opacity: c.wListen * (1 - p) * (0.3 + 0.7 * c.lv)
              antialiasing: true
            }
          }
          Rectangle {   // glow
            width: (3.4 + 0.8 * c.core) * c.u
            height: width
            radius: width / 2
            x: -width / 2
            y: -height / 2
            color: c.glow
            opacity: 0.12 + 0.3 * c.core
            antialiasing: true
          }
          Rectangle {   // the housing: dark glass in a brass rim
            width: 2.7 * c.u
            height: width
            radius: width / 2
            x: -width / 2
            y: -height / 2
            color: c.plate
            border.color: c.brass
            border.width: Math.max(1, 0.26 * c.u)
            antialiasing: true
          }
          Item {        // six dots turning around the core
            rotation: c.ringAngle
            Repeater {
              model: 6
              Rectangle {
                required property int index
                width: 0.42 * c.u
                height: width
                radius: width / 2
                x: Math.cos(index * Math.PI / 3) * 0.92 * c.u - width / 2
                y: Math.sin(index * Math.PI / 3) * 0.92 * c.u - height / 2
                color: c.glow
                opacity: c.off ? 0.3 : index < c.litDots ? 0.95 - 0.3 * c.wDoze : 0.15
                antialiasing: true
              }
            }
          }
          Rectangle {   // the hot core
            readonly property real k: 0.5 + 0.5 * c.core
            width: 1.15 * c.u * k
            height: width
            radius: width / 2
            x: -width / 2
            y: -height / 2
            color: c.hot
            opacity: c.off ? 0.2 : 0.6 + 0.4 * c.core
            antialiasing: true
          }
          // follow-up window: a countdown arc around the ring
          Shape {
            visible: c.follow > 0
            x: -2.2 * c.u
            y: -2.2 * c.u
            width: 4.4 * c.u
            height: 4.4 * c.u
            preferredRendererType: Shape.CurveRenderer
            ShapePath {
              fillColor: "transparent"
              strokeColor: c.glow
              strokeWidth: Math.max(1, 0.24 * c.u)
              capStyle: ShapePath.RoundCap
              PathAngleArc { centerX: 2.2 * c.u; centerY: 2.2 * c.u; radiusX: 1.95 * c.u; radiusY: 1.95 * c.u
                             startAngle: -90; sweepAngle: 360 * c.follow }
            }
          }
          // error: sparks flickering off the ring
          Repeater {
            model: [[-1.9, -1.6, -35], [1.8, -1.4, 40], [0.1, -2.4, 0]]
            Rectangle {
              required property var modelData
              required property int index
              visible: c.wError > 0.01 && c.osc(9, index * 0.3) > 0
              width: 0.25 * c.u
              height: 0.8 * c.u
              x: modelData[0] * c.u
              y: modelData[1] * c.u
              rotation: modelData[2]
              color: "#FFE27A"
              antialiasing: true
            }
          }
        }

        // thinking it through (Sonnet): two sparks circling the head
        Repeater {
          model: 2
          Sparkle {
            required property int index
            readonly property real a: 2 * Math.PI * (c.t * 0.5 + index / 2)
            visible: c.wDeep > 0.01
            opacity: c.wDeep * (0.55 + 0.45 * Math.sin(a))
            size: 1.3 * c.u
            color: "#D9C6FF"
            x: 8 * c.u + Math.cos(a) * 5.4 * c.u
            y: 1.4 * c.u + Math.sin(a) * 1.0 * c.u
          }
        }
      }

      // working: a hologram keyboard under the hands
      Rectangle {
        readonly property bool hit: c.wCrash > 0.3     // the crash: the keys flicker red under its face
        visible: c.wWork > 0.01 && !c.mouse && c.wWrite < 0.5 || c.wCrash > 0.01
        opacity: Math.max(c.wWork, c.wCrash)
        x: 4.6 * c.u
        y: 11.3 * c.u
        width: 6.8 * c.u
        height: 1.0 * c.u
        radius: 0.3 * c.u
        color: Qt.rgba(0.37, 0.89, 1, 0.2)
        border.color: Qt.rgba(0.37, 0.89, 1, 0.75)
        border.width: Math.max(1, 0.12 * c.u)
        antialiasing: true
        Row {
          anchors.centerIn: parent
          spacing: 0.35 * c.u
          Repeater {
            model: 7
            Rectangle {
              required property int index
              width: 0.55 * c.u
              height: 0.3 * c.u
              radius: height / 2
              color: c.glow
              opacity: parent.parent.hit ? 0.35 + 0.65 * Math.max(0, c.osc(11, index * 0.31))
                                         : 0.45 + 0.55 * c.typing(index * 0.37)
            }
          }
        }
      }

      // dictating: a hologram pad filling with lines of writing, and a pen
      Rectangle {
        visible: c.wWrite > 0.01
        opacity: c.wWrite
        x: 4.4 * c.u
        y: 10.2 * c.u
        width: 7.2 * c.u
        height: 2.2 * c.u
        radius: 0.3 * c.u
        color: Qt.rgba(0.37, 0.89, 1, 0.16)
        border.color: Qt.rgba(0.37, 0.89, 1, 0.7)
        border.width: Math.max(1, 0.12 * c.u)
        antialiasing: true
        Column {
          x: 0.5 * c.u
          y: 0.4 * c.u
          spacing: 0.35 * c.u
          Repeater {
            model: 3
            Rectangle {
              required property int index
              width: (index < 2 ? 6.0 : 6.0 * ((c.t * 0.3) % 1)) * c.u
              height: 0.2 * c.u
              radius: height / 2
              color: c.glow
              opacity: 0.7
            }
          }
        }
      }
      Rectangle {   // the pen, held in the right hand
        visible: c.wWrite > 0.01
        opacity: c.wWrite
        width: 0.3 * c.u
        height: 2.2 * c.u
        radius: width / 2
        x: (c.handR.x + 0.2) * c.u
        y: (c.handR.y - 2.0) * c.u
        rotation: 25
        transformOrigin: Item.Bottom
        color: c.brass
        antialiasing: true
      }

      // using the mouse: a pointer held in its right hand
      Pointer {
        m: c
        ink: c.edge
        visible: c.mouse && c.mood === "working"
        x: (c.handR.x - 0.5) * c.u
        y: (c.handR.y - 2.4) * c.u
      }

      // floating mitts, in front of the body
      Repeater {
        model: [-1, 1]
        Rectangle {
          required property var modelData
          readonly property point p: modelData < 0 ? c.handL : c.handR
          width: 1.8 * c.u
          height: 1.7 * c.u
          radius: 0.85 * c.u
          x: (p.x - 0.9) * c.u
          y: (p.y - 0.85) * c.u
          border.color: c.edge
          border.width: Math.max(1, 0.16 * c.u)
          antialiasing: true
          gradient: Gradient {
            GradientStop { position: 0; color: c.shellLight }
            GradientStop { position: 1; color: c.shell }
          }
          Rectangle {   // a brass band at the wrist
            width: parent.width * 0.5
            height: 0.26 * c.u
            radius: height / 2
            x: (parent.width - width) / 2
            y: parent.height - height - 0.22 * c.u
            color: c.brass
          }
        }
      }

      // sweat, steam, light bulb, crash stars, "?": around the head, following it down
      Reactions { m: c; halfWidth: 4.5; x: 8 * c.u; y: (1.2 + c.headDrop) * c.u }
    }

    Zzz { m: c; color: c.glow; x: 12.4 * c.u; y: 1.2 * c.u }

    // the input area: body and hands
    Item {
      id: hit
      x: 0.5 * c.u
      y: 0.5 * c.u
      width: 15 * c.u
      height: 11.5 * c.u
    }
  }
}
