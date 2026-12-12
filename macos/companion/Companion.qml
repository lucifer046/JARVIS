// The hover bot on a Mac (D306): the same character as Linux's ui/quickshell/shell.qml, in two plain Qt windows
// instead of Wayland layers. Run by companion.py (PySide6); the character files come from ui/quickshell/mascots/
// unchanged. What it shows and does follows shell.qml: keep the two in step by hand (the mood, the bubble's texts,
// the clicks), as the web UI and the site keep their colours in step.
//
//   click        talk (click again to send); while Jarvis thinks, works or speaks: stop
//   right-click  stop
//   drag         move it anywhere (the place is remembered in companion.json, as on Linux)
//
// Two windows, both floating on every desktop and never taking the keyboard:
//   root     the character, as big as the character; takes the clicks and the drag
//   bubble   the speech bubble above (or below) it; clicks go through, except on Yes and No
// Not on a Mac (yet): the Quickshell answer reader beside it (the web reader is used) and the bar panel's
// show/hide/reset commands (companion.enabled switches it on and off).
import QtQuick
import QtQuick.Window
import "../../ui/quickshell/mascots/jarvis"
import "../../ui/quickshell/mascots/panda"
import "../../ui/quickshell/mascots/owl"
import "../../ui/quickshell/mascots/penguin"

// The root is the drawing's window (a Window inside an Item would only show with that Item's own window)
Window {
  id: root

  required property QtObject host      // companion.py's Host: the place, the shortcut names, the Mac's window settings
  required property QtObject events    // a Wire that only receives Jarvis's events
  required property QtObject commands  // a Wire for commands

  // ---------- Jarvis's state (the part of JarvisLink.qml the character and the bubble use) ----------
  QtObject {
    id: jarvis
    property string status: "off"
    property int rev: -1
    property string reason: ""
    property string partial: ""
    property string heard: ""
    property string caption: ""
    property real level: 0
    property bool muted: false
    property bool standby: false
    property bool handsFree: false
    property double followUntil: 0
    property int followSeconds: 0
    property bool strangerVoice: false
    property bool dictating: false
    property string answering: ""
    property string doing: ""
    property bool mouse: false
    property string name: "Jarvis"
    property var prefs: ({})
    property var questions: []
    readonly property var question: questions.length ? questions[questions.length - 1] : null
    property int nextId: 1

    signal mishap(string kind)
    signal angry(string why)

    function send(cmd, args) {
      root.commands.write(JSON.stringify({v: 1, id: "mac-" + (nextId++), origin: "overlay", cmd: cmd,
                                          args: args || {}}) + "\n")
    }
    function answer(yes) { if (question) send("answer", {token: question.token, yes: yes}) }

    // one event from Jarvis -> the properties above (the same meanings as JarvisLink.qml's handle())
    function handle(line) {
      var e
      try { e = JSON.parse(line) } catch (error) { return }
      if (e.event === undefined) return                  // the reply to "subscribe"
      if (e.event === "snapshot") {
        rev = e.rev; status = e.state; reason = e.reason || ""; muted = !!e.muted; standby = !!e.standby
        handsFree = !!e.hands_free; dictating = !!e.dictating; answering = e.answering || ""
        prefs = e.companion || ({}); name = e.assistant_name || "Jarvis"
        partial = ""; level = 0; doing = ""
        questions = (e.questions || []).map(q => ({token: q.token, question: q.question}))
      } else if (e.event === "state") {
        if (e.rev <= rev) return                         // older than what is shown
        rev = e.rev; status = e.state; reason = e.reason || ""
        if (status === "listening") { partial = ""; heard = ""; caption = "" }
        if (status === "idle") { level = 0; doing = ""; answering = "" }
      } else if (e.event === "partial") { partial = e.text
      } else if (e.event === "heard") { heard = e.text || "(nothing heard)"; partial = ""
      } else if (e.event === "turn") { if (heard === "") heard = e.text
      } else if (e.event === "caption") { caption = e.part > 0 ? caption + " " + e.text : e.text
      } else if (e.event === "level") { level = e.value
      } else if (e.event === "setting") {
        if (e.key === "muted") muted = !!e.value
        else if (e.key === "standby") standby = !!e.value
        else if (e.key === "hands_free") { handsFree = !!e.value; if (!handsFree) followUntil = 0 }
        else if (e.key === "dictating") dictating = !!e.value
        else if (e.key === "assistant.name") name = e.value || "Jarvis"
        else if (String(e.key).indexOf("companion.") === 0) {
          var p = Object.assign({}, prefs); p[e.key.slice(10)] = e.value; prefs = p   // a new object: bindings update
        }
      } else if (e.event === "doing") { doing = e.text || ""; mouse = /^(mouse\.|screen\.click)/.test(e.kind || "")
      } else if (e.event === "brain") { answering = e.name || ""
      } else if (e.event === "follow_up") {
        followSeconds = e.seconds; followUntil = e.seconds > 0 ? Date.now() + e.seconds * 1000 : 0
      } else if (e.event === "speaker") { strangerVoice = true; strangerTimer.restart()
      } else if (e.event === "mishap") { mishap(e.kind || "failed")
      } else if (e.event === "angry") { angry(e.why || "blocked")
      } else if (e.event === "confirm") { questions = questions.concat([{token: e.token, question: e.question}])
      } else if (e.event === "confirm_done") { questions = questions.filter(q => q.token !== e.token)
      }
    }
  }
  Connections { target: root.events; function onLine(line) { jarvis.handle(line) } }
  Connections {
    target: root.events
    function onConnectedChanged() {
      if (root.events.connected) root.events.write(JSON.stringify({v: 1, id: "mac-events", origin: "overlay",
                                                                   cmd: "subscribe"}) + "\n")
      else { jarvis.status = "off"; jarvis.rev = -1; jarvis.level = 0 }
    }
  }
  Timer {   // connect, and reconnect every 2 s while Jarvis isn't running
    interval: 2000; repeat: true; running: true; triggeredOnStart: true
    onTriggered: { root.events.open(); root.commands.open() }
  }
  Timer { id: strangerTimer; interval: 6000; onTriggered: jarvis.strangerVoice = false }

  // ---------- settings and mood (as in shell.qml) ----------
  readonly property var prefs: Object.assign({ character: "jarvis", bubble: true, sleep_animation: false,
                                               idle_opacity: 0.45, fade_after_s: 12, sleep_after_s: 240,
                                               calm: false, size: "medium", show_in_shares: false }, jarvis.prefs)
  readonly property bool off: jarvis.status === "off" || jarvis.status === "stopping"
  readonly property string mood: off ? "off" : jarvis.status === "confirm" ? "idle" : jarvis.status
  readonly property bool awaiting: jarvis.question !== null && jarvis.status !== "listening"
  readonly property bool busy: mood !== "idle" && mood !== "off"

  property double nowMs: Date.now()
  Timer { interval: 100; repeat: true; running: jarvis.followUntil > 0; onTriggered: root.nowMs = Date.now() }
  readonly property real follow: jarvis.followUntil > 0 && jarvis.followSeconds > 0
                                 ? Math.max(0, Math.min(1, (jarvis.followUntil - nowMs) / (jarvis.followSeconds * 1000))) : 0

  Connections {   // mishaps and anger (D111, D269)
    target: jarvis
    function onMishap(kind) { if (root.mascot.crash) root.mascot.crash(kind) }
    function onAngry(why) { if (root.mascot.anger) root.mascot.anger(why) }
  }
  Timer { interval: 45000; running: root.mood === "thinking" || root.mood === "working"
          onTriggered: if (root.mascot.crash) root.mascot.crash("stuck") }

  property real quietSince: Date.now() / 1000
  property real now: Date.now() / 1000
  Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = Date.now() / 1000 }
  onMoodChanged: quietSince = Date.now() / 1000
  onAwaitingChanged: quietSince = Date.now() / 1000
  onHoveredChanged: quietSince = Date.now() / 1000
  property bool hovered: false
  property bool dragging: false
  readonly property bool quiet: !busy && !awaiting && !hovered && !dragging && follow === 0
  readonly property bool drowsy: quiet && now - quietSince > prefs.fade_after_s
  readonly property bool asleep: (quiet && now - quietSince > prefs.sleep_after_s) || off

  // ---------- the character ----------
  readonly property real u: ({ small: 3, medium: 4, large: 6 })[prefs.size] || 4
  readonly property string kind: ["jarvis", "panda", "owl", "penguin"].indexOf(prefs.character) >= 0 ? prefs.character : "jarvis"
  readonly property Item mascot: loader.item || placeholder
  Item { id: placeholder; property real u: 4; property real padX: 4; property real padTop: 6; implicitWidth: 96
         implicitHeight: 76; property Item hitbox: placeholder; property real bubbleAnchorY: 0
         property string mood: "idle"; function poke() {} function crash(kind) {} function anger(why) {} }
  Component { id: jarvisComponent; Jarvis {} }
  Component { id: pandaComponent; Panda {} }
  Component { id: owlComponent; Owl {} }
  Component { id: penguinComponent; Penguin {} }

  function bindMascot(m) {   // MascotBase's inputs, bound as shell.qml binds them
    m.u = Qt.binding(() => root.u)
    m.mood = Qt.binding(() => root.mood === "off" ? "idle"
                              : root.kind !== "jarvis" && jarvis.dictating && root.mood === "idle" ? "working" : root.mood)
    m.off = Qt.binding(() => root.off)
    m.level = Qt.binding(() => jarvis.level)
    m.drowsy = Qt.binding(() => root.drowsy)
    m.asleep = Qt.binding(() => root.asleep)
    m.sleepAnimation = Qt.binding(() => !!root.prefs.sleep_animation)
    m.calm = Qt.binding(() => !!root.prefs.calm)
    m.mouse = Qt.binding(() => jarvis.mouse)
    m.awaiting = Qt.binding(() => root.awaiting)
    m.hovered = Qt.binding(() => root.hovered)
    m.pointerX = Qt.binding(() => touch.mouseX / Math.max(1, touch.width))
    m.pointerY = Qt.binding(() => touch.mouseY / Math.max(1, touch.height))
    m.handsFree = Qt.binding(() => jarvis.handsFree)
    m.follow = Qt.binding(() => root.follow)
    m.stranger = Qt.binding(() => jarvis.strangerVoice)
    m.dictating = Qt.binding(() => jarvis.dictating)
    m.standby = Qt.binding(() => jarvis.standby)
    m.deep = Qt.binding(() => jarvis.answering === "sonnet")
    m.textOnly = Qt.binding(() => jarvis.muted)
  }

  // left click: talk / send, or stop what is running; off or starting: a poke
  function clicked() {
    if (off || mood === "starting" || mood === "error") mascot.poke()
    else if (mood === "speaking" || mood === "thinking" || mood === "working") jarvis.send("cancel")
    else jarvis.send("talk", { action: "toggle" })
  }

  // ---------- window 1, the root: the drawing ----------
  // first place: the remembered one, or the bottom-right corner of the main screen (set once, not bound: a drag
  // or a new size must never put it back)
  Component.onCompleted: {
    x = root.host.saved.x >= 0 ? root.host.saved.x : Screen.desktopAvailableWidth - width - 24
    y = root.host.saved.y >= 0 ? root.host.saved.y : Screen.desktopAvailableHeight - height - 24
  }
  width: Math.ceil(root.mascot.implicitWidth)
  height: Math.ceil(root.mascot.implicitHeight)
  visible: !(root.host && root.host.saved.hidden)  // host is gone only while Qt shuts down
  color: "transparent"
  flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
  title: "Jarvis hover bot"
  onVisibleChanged: if (visible && root.host) root.host.prepare(root, !!root.prefs.show_in_shares)

  Item {
    anchors.fill: parent
    opacity: root.off ? 0.4 : root.drowsy ? root.prefs.idle_opacity : 1
    Behavior on opacity { NumberAnimation { duration: root.prefs.calm ? 0 : 700; easing.type: Easing.InOutQuad } }
    layer.enabled: opacity < 0.999      // fade as one picture
    Loader {
      id: loader
      sourceComponent: root.kind === "panda" ? pandaComponent : root.kind === "owl" ? owlComponent
                     : root.kind === "penguin" ? penguinComponent : jarvisComponent
      onLoaded: root.bindMascot(item)
    }
  }

  // a press and a small move = a drag, moved by macOS itself (smooth, and the window can't be lost)
  MouseArea {
    id: touch
    x: root.mascot.hitbox.x + root.mascot.padX * root.mascot.u
    y: root.mascot.hitbox.y + root.mascot.padTop * root.mascot.u
    width: root.mascot.hitbox.width
    height: root.mascot.hitbox.height
    hoverEnabled: true
    acceptedButtons: Qt.LeftButton | Qt.RightButton
    cursorShape: root.dragging ? Qt.ClosedHandCursor : Qt.PointingHandCursor
    property point pressedAt: Qt.point(0, 0)
    onEntered: root.hovered = true
    onExited: root.hovered = false
    onPressed: (mouse) => { pressedAt = Qt.point(mouse.x, mouse.y); root.dragging = false }
    onPositionChanged: (mouse) => {
      if (!pressed || root.dragging || !(mouse.buttons & Qt.LeftButton)) return
      var dx = mouse.x - pressedAt.x, dy = mouse.y - pressedAt.y
      if (dx * dx + dy * dy > 25) { root.dragging = true; root.startSystemMove() }
    }
    onReleased: (mouse) => {
      if (root.dragging) return
      if (mouse.button === Qt.LeftButton) root.clicked()
      else if (mouse.button === Qt.RightButton) jarvis.send("cancel")   // right-click = stop
    }
  }
  // the system move ends without a release here: the place is kept once the window stops moving
  onXChanged: placeTimer.restart()
  onYChanged: placeTimer.restart()
  Timer { id: placeTimer; interval: 600
          onTriggered: { root.dragging = false; root.host.keep(root.x, root.y, !root.visible) } }

  // ---------- the bubble's text (as in shell.qml, with this Mac's shortcut names) ----------
  property string lastCaption: ""
  property real captionUntil: 0
  Connections {
    target: jarvis
    function onStatusChanged() {
      if (jarvis.status === "idle" && jarvis.caption) { root.lastCaption = jarvis.caption; root.captionUntil = Date.now() / 1000 + 4 }
    }
  }
  readonly property string bubbleText: {
    if (!prefs.bubble || dragging) return ""
    if (off) return hovered ? jarvis.name + " isn't running" : ""
    if (jarvis.strangerVoice) return "Voice not recognised: I won't change anything"
    if (awaiting) return jarvis.question.question
    switch (mood) {
      case "starting": return "Waking up…"
      case "listening": return jarvis.partial || (jarvis.dictating ? "Dictating…" : "Listening…")
      case "thinking": return jarvis.answering === "sonnet" ? "Thinking it through…" : (jarvis.heard || "Thinking…")
      case "working": return jarvis.doing ? jarvis.doing.charAt(0).toUpperCase() + jarvis.doing.slice(1) : "Working…"
      case "speaking": return jarvis.caption
      case "error": return jarvis.reason ? "Something went wrong: " + jarvis.reason : "Something went wrong"
    }
    if (follow > 0) return "Listening for a follow-up… " + Math.ceil(follow * jarvis.followSeconds) + " s"
    if (jarvis.dictating) return "Dictating"
    if (now < captionUntil) return lastCaption
    if (hovered) return "Click to talk · drag to move"
    return ""
  }
  readonly property string bubbleHint: awaiting ? (host.yesKey ? "Or " + host.yesKey + " for yes" : "")
                                     : mood === "listening" ? (host.talkKey ? "Press " + host.talkKey + " again to send" : "Click again to send")
                                     : mood === "thinking" || mood === "working" ? "Click to stop"
                                     : jarvis.dictating && mood === "idle" ? "Say \"stop dictation\" to end" : ""
  readonly property bool bubbleMuted: mood === "thinking" || mood === "working" || mood === "starting"
                                     || (mood === "listening" && !jarvis.partial) || (hovered && !busy && !awaiting)
  readonly property string bubbleBody: bubbleText.length > 220 ? "…" + bubbleText.slice(-220) : bubbleText

  // ---------- window 2: the bubble ----------
  readonly property color bg: "#0b0f14"
  readonly property color fg: "#d6e2ea"
  readonly property color accent: "#4fd1ff"

  Window {
    id: bubble
    readonly property real centre: root.x + root.width / 2
    readonly property bool above: root.y + root.mascot.bubbleAnchorY - height > 8
    visible: root.visible && root.bubbleText !== ""
    x: Math.max(6, Math.min(Screen.desktopAvailableWidth - width - 6, centre - width / 2))
    y: above ? root.y + root.mascot.bubbleAnchorY - height : root.y + root.height - root.mascot.u
    width: card.width
    height: card.height + tail.height
    color: "transparent"
    // clicks go through it, except while Yes and No are shown
    flags: Qt.Tool | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
           | (root.awaiting ? 0 : Qt.WindowTransparentForInput)
    title: "Jarvis hover bot bubble"
    onVisibleChanged: if (visible && root.host) root.host.prepare(bubble, !!root.prefs.show_in_shares)

    Rectangle {
      id: card
      y: bubble.above ? 0 : tail.height
      width: Math.max(root.awaiting ? 140 : 0, Math.min(300, Math.max(measure.implicitWidth, hintMeasure.implicitWidth) + 24))
      height: column.implicitHeight + 16
      radius: 10
      color: Qt.rgba(root.bg.r, root.bg.g, root.bg.b, 0.97)
      border.color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.8)
      border.width: 1
      readonly property color textColor: root.bubbleMuted ? Qt.rgba(root.fg.r, root.fg.g, root.fg.b, 0.7) : root.fg
      Text { id: measure; visible: false; text: root.bubbleBody; textFormat: Text.PlainText; font: body.font }
      Text { id: hintMeasure; visible: false; text: root.bubbleHint; textFormat: Text.PlainText; font: hint.font }

      Column {
        id: column
        x: 12; y: 8; width: card.width - 24; spacing: 2
        Text {
          id: body
          width: parent.width; text: root.bubbleBody
          textFormat: Text.PlainText          // speech is never markup
          color: card.textColor; font.family: "Menlo"; font.pixelSize: 13; font.italic: root.bubbleMuted
          wrapMode: Text.Wrap; maximumLineCount: 6
        }
        Text {
          id: hint
          visible: text !== ""; width: parent.width; text: root.bubbleHint; textFormat: Text.PlainText
          color: Qt.rgba(root.fg.r, root.fg.g, root.fg.b, 0.6); font.family: "Menlo"; font.pixelSize: 11
          wrapMode: Text.Wrap
        }
        Item {   // Yes and No while Jarvis waits (the same as saying it)
          width: parent.width; height: root.awaiting ? 32 : 0; visible: root.awaiting
          Row {
            y: 8; spacing: 8
            Repeater {
              model: [{ label: "Yes", yes: true }, { label: "No", yes: false }]
              Rectangle {
                required property var modelData
                width: 56; height: 24; radius: 6
                color: modelData.yes ? root.accent : "transparent"
                border.color: root.accent; border.width: 1
                Text {
                  anchors.centerIn: parent; text: parent.modelData.label; textFormat: Text.PlainText
                  color: parent.modelData.yes ? root.bg : root.fg; font.family: "Menlo"; font.pixelSize: 12
                  font.bold: true
                }
                MouseArea { anchors.fill: parent; cursorShape: Qt.PointingHandCursor
                            onClicked: jarvis.answer(parent.modelData.yes) }
              }
            }
          }
        }
      }
    }
    Rectangle {   // the little tail pointing at the character
      id: tail
      width: 10; height: 10; rotation: 45; z: -1
      color: card.color; border.color: card.border.color; border.width: 1
      x: Math.max(12, Math.min(card.width - 22, bubble.centre - bubble.x - 5))
      y: bubble.above ? card.height - 5 : 5
    }
  }

  // companion.show_in_shares changes live: both windows follow (Linux: the no-screen-share rule)
  onPrefsChanged: {
    if (root.visible) host.prepare(root, !!prefs.show_in_shares)
    if (bubble.visible) host.prepare(bubble, !!prefs.show_in_shares)
  }
}
