// Ported from Auren (MIT License, Copyright (c) 2026 Auren contributors; full text in ui/quickshell/LICENSE-AUREN).
import QtQuick

// What every mascot shares: the contract with shell.qml and the bar plugin, the clock, mood weights,
// one-off moves (poke, shake, cheer, crash), blinking, glancing, where the eyes look, and the acting
// (the face it pulls while it works). A mascot is a MascotBase plus its own drawing (see jarvis/, panda/,
// owl/, penguin/).
//
// The contract (shell.qml and the bar plugin rely on it):
//   in:  u, mood, level, drowsy, asleep, sleepAnimation, mouse, awaiting, hovered, pointerX/Y, off
//        Jarvis's extra states (v1.18; a character may ignore them, the bubble still says them):
//        handsFree, follow (0..1 of the follow-up window left), stranger, dictating, standby, deep,
//        textOnly, calm (fewer, slower animations)
//   out: implicitWidth/Height, padX/padTop (where the stage starts), hitbox (an Item placed in stage
//        coordinates, for the input mask), bubbleAnchorY, accent (the mascot's colour)
//   fn:  poke(), cheer(), crash(kind)  (crash: the head slams onto the keyboard after a mishap; see wCrash),
//        anger(why)  (D269: angry on your behalf for a few seconds: a dangerous command blocked, a security alert)
//   acting (read by the drawings): face, mouthShape, browAngle/browLift/browRaiseR/browShow, typing(),
//        wHmm, wAha, wDetermined, effort; and the shared weights wHappy, wShrug, wDoze, wAngry
//
// Every pose is a sum of oscillators (driven by one clock, t) times mood weights that fade in and
// out, so moods blend into each other instead of jumping.
Item {
  id: c

  property real u: 6
  property string mood: "idle"      // starting, idle, listening, thinking, working, speaking, error
  property real level: 0            // mic or voice loudness, 0..1
  property bool drowsy: false
  property bool asleep: false
  property bool sleepAnimation: true   // smooth breathing and drifting z's when faded or asleep (costs a bit of CPU)
  property bool mouse: false
  property bool awaiting: false
  property bool hovered: false
  property real pointerX: 0.5       // pointer over the body, 0..1
  property real pointerY: 0.5
  property bool off: false
  property bool handsFree: false    // the mic stays open for "Jarvis" (a privacy marker on the character)
  property real follow: 0           // follow-up window: 1 just opened .. 0 closed
  property bool stranger: false     // the last command wasn't your voice: puzzled
  property bool dictating: false    // typing what you say: writing pose
  property bool standby: false      // "go to sleep": dozing, not the full sleep
  property bool deep: false         // Sonnet is thinking it through: a deeper thinking pose
  property bool textOnly: false     // muted: answers in the bubble only, the mouth stays shut
  property bool calm: false         // the "calm animations" setting: stepped clock, no hops or shakes

  // set by each mascot
  property real padX: 4             // the stage (the character's own grid) starts at (padX, padTop) units
  property real padTop: 6
  property Item hitbox: null
  property real bubbleAnchorY: 0
  property color accent: "#D77757"
  property bool extraLively: false  // a mascot's own one-off animation is running: keep the clock smooth

  // ---- mood weights (0..1, eased) ----------------------------------------------------
  property real wBreath: off ? 0 : (mood === "idle" || mood === "speaking" || mood === "starting") ? 1 : 0.4
  property real wTall: mood === "listening" ? 1 : 0
  property real wListen: mood === "listening" ? 1 : 0
  property real wSway: mood === "thinking" ? 1 : 0
  property real wWork: mood === "working" ? 1 : 0
  property real wSpeak: mood === "speaking" ? 1 : 0
  property real wAsk: awaiting && mood === "idle" ? 1 : 0
  property real wSleep: asleep ? 1 : 0
  property real wError: mood === "error" ? 1 : 0
  property real wHappy: happy ? 1 : 0
  property real wShrug: stranger && !off ? 1 : 0
  property real wDoze: standby && mood === "idle" && !asleep ? 1 : 0
  // wCrash is driven by crash() below (0 = normal, 1 = the head is down on the keyboard); crashKind says why
  property real wCrash: 0
  property string crashKind: ""     // unheard (didn't understand), refused (can't or won't), failed, stuck (froze)
  // wAngry is driven by anger() below (0 = calm, 1 = angry); angerWhy says why: blocked or security (D269)
  property real wAngry: 0
  property string angerWhy: ""
  Behavior on wBreath { NumberAnimation { duration: 400 } }
  Behavior on wTall { NumberAnimation { duration: 220; easing.type: Easing.OutBack } }
  Behavior on wListen { NumberAnimation { duration: 250 } }
  Behavior on wSway { NumberAnimation { duration: 350 } }
  Behavior on wWork { NumberAnimation { duration: 250 } }
  Behavior on wSpeak { NumberAnimation { duration: 250 } }
  Behavior on wAsk { NumberAnimation { duration: 400; easing.type: Easing.OutBack } }
  Behavior on wSleep { NumberAnimation { duration: 900 } }
  Behavior on wError { NumberAnimation { duration: 250 } }
  Behavior on wHappy { NumberAnimation { duration: 250 } }
  Behavior on wShrug { NumberAnimation { duration: 300; easing.type: Easing.OutBack } }
  Behavior on wDoze { NumberAnimation { duration: 900 } }

  // Smoothed loudness: quick to rise, slower to fall, like a VU meter.
  property real lv: 0
  onLevelChanged: if (level > lv) lv = level

  // ---- the clock -------------------------------------------------------------------------
  // Smooth (every frame) while auren is doing something, and always when sleepAnimation is on (the
  // mascot keeps breathing while faded and asleep). With it off: stepped at 10 fps for idle breathing,
  // stopped once faded or asleep, so a quiet mascot costs almost nothing.
  property real t: 0
  readonly property bool lively: !off && (mood !== "idle" || pokeAnim.running || shakeAnim.running || extraLively
                                 || crashAnim.running || angerAnim.running || wAngry > 0.01 || wHappy > 0.01 || wShrug > 0.01 || wTall > 0.01 || wSway > 0.01 || wWork > 0.01 || wSpeak > 0.01 || wError > 0.01
                                 || wAsk > 0.01 && wAsk < 0.99)
  function tick(dt) {
    t += dt
    lv = Math.max(level, lv - dt * 2.2)
    // typing has its own phase, so a change of speed never makes the paws jump; it only runs while
    // working, so an idle character doesn't recompute its keys every frame (companion.md §8 CPU budget)
    if (wWork > 0.01) typePhase += dt * typeHz
  }
  // calm: never every frame; 10 fps while lively, and the slow rules below otherwise
  FrameAnimation { running: !c.calm && (c.lively || (c.sleepAnimation && !c.off)); onTriggered: c.tick(frameTime) }
  Timer {
    running: c.calm ? !c.off && (c.lively || (!c.drowsy || c.awaiting) && !c.asleep)
                    : !c.lively && !c.sleepAnimation && !c.off && (!c.drowsy || c.awaiting) && !c.asleep
    // 8 fps for quiet breathing (keeps an awake idle character under ~1 % CPU, companion.md §8), 10 while lively
    interval: c.lively ? 100 : 125
    repeat: true
    onTriggered: c.tick(interval / 1000)
  }
  function osc(hz, phase) { return Math.sin(2 * Math.PI * (t * hz + (phase || 0))) }
  function pulse(hz, phase) { return 0.5 + 0.5 * osc(hz, phase) }
  function mix(a, b, w) { return a + (b - a) * w }

  // ---- one-off moves -----------------------------------------------------------------------
  property real hopA: 0        // in u
  property real squashA: 0     // + = squashed
  property real shakeA: 0      // in u
  property bool happy: false

  function poke() {
    if (off || calm) return
    pokeAnim.restart()
    happyTimer.restart()
  }
  function cheer() { happyTimer.interval = 1100; happyTimer.restart() }

  Timer { id: happyTimer; interval: 1300; onRunningChanged: c.happy = running }

  SequentialAnimation {
    id: pokeAnim
    NumberAnimation { target: c; property: "squashA"; to: 0.55; duration: 90; easing.type: Easing.OutQuad }
    ParallelAnimation {
      NumberAnimation { target: c; property: "squashA"; to: -0.35; duration: 170; easing.type: Easing.OutQuad }
      NumberAnimation { target: c; property: "hopA"; to: 2.6; duration: 220; easing.type: Easing.OutQuad }
    }
    ParallelAnimation {
      NumberAnimation { target: c; property: "squashA"; to: 0; duration: 160 }
      NumberAnimation { target: c; property: "hopA"; to: 0; duration: 230; easing.type: Easing.InQuad }
    }
    NumberAnimation { target: c; property: "squashA"; to: 0.45; duration: 70; easing.type: Easing.OutQuad }
    NumberAnimation { target: c; property: "squashA"; to: 0; duration: 260; easing.type: Easing.OutBack }
  }

  SequentialAnimation {
    id: shakeAnim
    loops: 3
    NumberAnimation { target: c; property: "shakeA"; to: 0.8; duration: 45 }
    NumberAnimation { target: c; property: "shakeA"; to: -0.8; duration: 90 }
    NumberAnimation { target: c; property: "shakeA"; to: 0; duration: 45 }
  }

  // The mishap move: a quick slam, a pause with the head down, then it sits back up. Shown even in calm
  // mode (it is information, not decoration), but then without the bump's shake.
  function crash(kind) {
    if (off || asleep) return
    crashKind = kind || "failed"
    happyTimer.stop()              // a crash right after a cheer must not smile
    crashAnim.restart()
  }
  SequentialAnimation {
    id: crashAnim
    NumberAnimation { target: c; property: "wCrash"; to: 1; duration: 140; easing.type: Easing.InQuad }
    ScriptAction { script: if (!c.calm) shakeAnim.restart() }   // the bump
    PauseAnimation { duration: 1800 }
    NumberAnimation { target: c; property: "wCrash"; to: 0; duration: 550; easing.type: Easing.OutBack }
  }

  // D269: angry on your behalf: Jarvis refused something dangerous, or a security alert is being said. Never at
  // you. A quick puff-up and a stomp, a few seconds of glaring with hands on hips, then it calms down. Shown in
  // calm mode too (it is information), but without the stomp's shake.
  function anger(why) {
    if (off || asleep) return
    angerWhy = why || "blocked"
    happyTimer.stop()              // no smile while angry
    angerAnim.restart()
  }
  SequentialAnimation {
    id: angerAnim
    NumberAnimation { target: c; property: "wAngry"; to: 1; duration: 180; easing.type: Easing.OutBack }
    ScriptAction { script: if (!c.calm) shakeAnim.restart() }   // the stomp
    PauseAnimation { duration: 2600 }
    NumberAnimation { target: c; property: "wAngry"; to: 0; duration: 600; easing.type: Easing.InOutQuad }
  }

  // A little hop when a reply starts, a happy face when a reply or a job ends, a shake on errors.
  property string lastMood: mood
  onMoodChanged: {
    if (mood === "speaking" && lastMood !== "speaking" && !calm) pokeAnim.restart()
    if (lastMood === "speaking" && mood === "idle") cheer()
    if (lastMood === "working" && mood === "idle" && !crashAnim.running) cheer()   // a job done quietly ("Done." earcon)
    if (lastMood === "starting" && mood === "idle") poke()
    if (mood === "error" && !calm) shakeAnim.restart()
    if (mood === "working" && lastMood !== "working") { workStart = t; workFace = "focus" }
    if (mood === "thinking" && lastMood !== "thinking") workFace = "hmm"
    lastMood = mood
  }

  // ---- acting: the face it pulls while it thinks and works ----------------------------------------
  // Every couple of seconds the face changes, so a long job looks like real effort rather than a loop:
  //   focus       narrowed eyes, brows down, steady typing
  //   determined  brows hard down, tongue out, fast typing, little steam puffs
  //   hmm         stops typing, a paw on the chin, one brow up
  //   aha         eyes wide, brows up, a light bulb, a quick burst of typing
  // After ~4 s of work a sweat drop appears (effort). Calm mode keeps the first face (no changes).
  property string workFace: "focus"
  property real workStart: 0
  readonly property bool acting: !off && !calm && (mood === "working" || mood === "thinking")
  Timer {
    running: c.acting
    interval: 2200
    repeat: true
    onTriggered: {
      interval = 1600 + Math.random() * 2200
      // working cycles through all four; thinking only ponders and has ideas
      var faces = c.mood === "working" ? ["focus", "determined", "focus", "hmm", "aha", "determined"] : ["hmm", "hmm", "aha"]
      var next = c.workFace
      while (next === c.workFace) next = faces[Math.floor(Math.random() * faces.length)]
      c.workFace = next
    }
  }
  readonly property bool working: mood === "working"
  property real wHmm: working && workFace === "hmm" && !mouse ? 1 : 0
  property real wAha: (working || mood === "thinking") && workFace === "aha" ? 1 : 0
  property real wDetermined: working && workFace === "determined" ? 1 : 0
  Behavior on wHmm { NumberAnimation { duration: 300 } }
  Behavior on wAha { NumberAnimation { duration: 220; easing.type: Easing.OutBack } }
  Behavior on wDetermined { NumberAnimation { duration: 300 } }
  // 0..1: how hard it has been working (a sweat drop from ~4 s, full by ~8 s)
  readonly property real effort: working ? Math.max(0, Math.min(1, (t - workStart - 4) / 4)) : 0

  // Typing: keys per second follow the face; typing(phase) is 0..1, how far a paw is pressed down.
  readonly property real typeHz: workFace === "determined" ? 8 : workFace === "aha" ? 7 : workFace === "hmm" ? 1.2 : 5
  property real typePhase: 0
  function typing(phase) { return Math.max(0, Math.sin(2 * Math.PI * (typePhase + (phase || 0)))) }

  // The expression every drawing shows (brows, mouth); the most urgent reason wins.
  readonly property string face: off ? "neutral"
                               : wCrash > 0.3 ? "ouch"
                               : wAngry > 0.5 ? "angry"
                               : mood === "error" ? "worried"
                               : happy ? "happy"
                               : stranger || (awaiting && mood === "idle") ? "puzzled"
                               : working || mood === "thinking" ? workFace
                               : mood === "listening" ? "curious"
                               : asleep || drowsy || wDoze > 0.5 ? "sleepy" : "neutral"
  // line, smile, tongue, side, o, frown, wavy, grit (speaking opens the mouth on top of this)
  readonly property string mouthShape: ({ happy: "smile", determined: "tongue", hmm: "side", puzzled: "side", aha: "o",
                                          curious: "o", worried: "frown", ouch: "wavy", angry: "grit" })[face] || "line"
  // Brows, eased: angle in degrees for the left brow (the right one mirrors it); + = inner end down (cross),
  // - = inner end up (worried). lift in units (+ = up); raiseR lifts the right brow only (a raised eyebrow).
  readonly property var browPose: ({ focus: [12, -0.15, 0], determined: [24, -0.3, 0], hmm: [0, 0, 0.45],
                                     aha: [-8, 0.45, 0], worried: [-20, 0.2, 0], ouch: [-24, 0.1, 0],
                                     puzzled: [-6, 0.1, 0.5], curious: [-6, 0.3, 0], happy: [-4, 0.25, 0],
                                     sleepy: [0, -0.2, 0], angry: [32, -0.4, 0] })[face] || [0, 0, 0]
  property real browAngle: browPose[0]
  property real browLift: browPose[1]
  property real browRaiseR: browPose[2]
  property real browShow: face === "neutral" || face === "sleepy" ? 0 : 1
  Behavior on browAngle { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
  Behavior on browLift { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
  Behavior on browRaiseR { NumberAnimation { duration: 200; easing.type: Easing.OutCubic } }
  Behavior on browShow { NumberAnimation { duration: 250 } }

  // ---- blinking and glancing ---------------------------------------------------------------
  property real blink: 0
  SequentialAnimation {
    id: blinkAnim
    NumberAnimation { target: c; property: "blink"; to: 1; duration: 55 }
    PauseAnimation { duration: 40 }
    NumberAnimation { target: c; property: "blink"; to: 0; duration: 90 }
  }
  Timer {
    running: !c.off && c.mood !== "error"
    interval: 3200
    repeat: true
    onTriggered: {
      interval = 2200 + Math.random() * 4200
      if (!c.asleep) {
        blinkAnim.restart()
        if (Math.random() < 0.18) doubleBlink.start()
      }
    }
  }
  Timer { id: doubleBlink; interval: 260; onTriggered: blinkAnim.restart() }

  property real glanceX: 0
  property real glanceY: 0
  Timer {
    running: !c.off && !c.asleep && c.mood === "idle"
    interval: 4000
    repeat: true
    onTriggered: {
      interval = 2500 + Math.random() * 5500
      var r = Math.random()
      if (r < 0.45) { c.glanceX = 0; c.glanceY = 0 }
      else { c.glanceX = (Math.random() * 2 - 1); c.glanceY = (Math.random() * 1.2 - 0.6) }
    }
  }

  // Where the eyes look (-1..1): the pointer when hovered, otherwise by mood. The pointer is clamped:
  // a caller measuring from a box larger than the body (the panel's card) can report past 0..1, and
  // the eyes would leave the face.
  readonly property real lookXTarget: wAngry > 0.5 ? 0                       // angry: glares straight out
                                    : hovered ? Math.max(-1, Math.min(1, (pointerX - 0.5) * 2))
                                    : mood === "thinking" ? (osc(0.22) > 0 ? 0.8 : -0.8)
                                    : mood === "working" ? (workFace === "hmm" ? 0.6 : osc(0.35) * 0.6)
                                    : mood === "listening" ? 0 : glanceX
  readonly property real lookYTarget: wAngry > 0.5 ? 0.1
                                    : hovered ? Math.max(-1, Math.min(1, (pointerY - 0.5) * 2))
                                    : mood === "thinking" ? -0.9
                                    : mood === "working" ? (workFace === "hmm" ? -0.8 : 0.7)
                                    : mood === "listening" ? -0.35 : glanceY
  property real lookX: lookXTarget
  property real lookY: lookYTarget
  Behavior on lookX { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }
  Behavior on lookY { NumberAnimation { duration: 140; easing.type: Easing.OutCubic } }

  // normal, wide, focused, sleepy, closed, happy (^), x (dizzy)
  readonly property string eyeShape: off ? "closed"
                                   : mood === "error" || wCrash > 0.3 ? "x"
                                   : wAngry > 0.5 ? "focused"         // narrowed: a glare
                                   : happy ? "happy"
                                   : wAha > 0.5 ? "wide"
                                   : asleep ? "closed"
                                   : mood === "listening" ? "wide"
                                   : mood === "working" && workFace !== "hmm" ? "focused"
                                   : drowsy && !hovered ? "sleepy"
                                   : "normal"

  readonly property real breath: pulse(asleep ? 0.22 : 0.36)
}
