// The Jarvis desktop companion (v1.18, D102): a small character floating over the desktop that shows
// what Jarvis is doing, with a speech bubble. Ported from Auren's mascot/shell.qml (MIT, see
// LICENSE-AUREN); it reads jarvis.sock through JarvisLink instead of Auren's state files.
//
//   qs -p ui/quickshell          (the Jarvis daemon starts this itself when companion.enabled = true)
//
//   drag         move it anywhere, any corner (the place is remembered)
//   click        talk (click again to send); while Jarvis thinks, works or speaks: stop
//   right-click  stop (the owner's choice; Auren poked)
//   hover        wakes it up and shows a hint
//
// Which character shows is companion.character (jarvis, panda, owl or penguin); it switches live, like
// every [companion] setting, and so does companion.size (small, medium or large: set in the web UI's
// Settings or the bar panel; D167 replaced the scroll-wheel resize).
// The place is kept in $JARVIS_COMPANION_PLACE (~/.jarvis/data/companion.json,
// set by the daemon). It fades after a quiet while and sleeps after a longer one.
//
// Four surfaces (click-through except the character, the Yes/No buttons and the reader):
//   jarvis-overlay  the drawing: small and moved with the character. Small on purpose: Hyprland's
//                   no-screen-share rule blacks out a whole surface, and the screen reader
//                   (hands/screen.py) skips words inside this box.
//   jarvis-input    full-screen and transparent; only the character's box takes clicks. Dragging
//                   uses it, because a surface that moves under the pointer gives jumpy coordinates.
//   jarvis-bubble   the speech bubble.
//   jarvis-reader   the answer reader (Reader.qml, D229 trial), beside the character, shown on "reader_show".
// Remote control for the bar panel:  qs -p ui/quickshell ipc call companion show|hide|toggle|poke|reset
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland
// Quickshell only serves QML files its scanner found through imports: import every character folder
import "mascots/jarvis"
import "mascots/panda"
import "mascots/owl"
import "mascots/penguin"

ShellRoot {
  id: root

  JarvisLink { id: jarvis }

  // ---------- settings and place ----------
  // the [companion] settings, with the defaults of jarvis/core/config.py until the daemon answers
  readonly property var prefs: Object.assign({ character: "jarvis", bubble: true, sleep_animation: false,
                                               idle_opacity: 0.45, fade_after_s: 12, sleep_after_s: 240,
                                               calm: false, size: "medium" }, jarvis.prefs)
  readonly property string placePath: Quickshell.env("JARVIS_COMPANION_PLACE")
                                      || Quickshell.env("HOME") + "/.jarvis/data/companion.json"
  FileView {
    id: placeFile
    path: root.placePath
    printErrors: false
    atomicWrites: true
    onAdapterUpdated: if (root.placeReady) Qt.callLater(placeFile.writeAdapter)
    onLoaded: { root.placeReady = true; Qt.callLater(root.restorePosition) }
    onLoadFailed: { root.placeReady = true; Qt.callLater(root.restorePosition) }
    JsonAdapter {
      id: place
      property real x: -1          // -1 = not placed yet: the bottom-right corner
      property real y: -1
      property bool hidden: false
    }
  }

  // ---------- Jarvis's state -> the character's mood ----------
  readonly property bool off: jarvis.status === "off" || jarvis.status === "stopping"
  readonly property string mood: off ? "off" : jarvis.status === "confirm" ? "idle" : jarvis.status
  readonly property bool awaiting: jarvis.question !== null && jarvis.status !== "listening"
  readonly property bool active: mood !== "idle" && mood !== "off"

  // the follow-up window, 1 .. 0, ticking only while it is open
  property double nowMs: Date.now()
  Timer { interval: 100; repeat: true; running: jarvis.followUntil > 0; onTriggered: root.nowMs = Date.now() }
  readonly property real follow: jarvis.followUntil > 0 && jarvis.followSeconds > 0
                                 ? Math.max(0, Math.min(1, (jarvis.followUntil - nowMs) / (jarvis.followSeconds * 1000))) : 0

  // ---------- mishaps: the character crashes its head onto the keyboard (D111) ----------
  // Jarvis sends "mishap" when nothing was understood, something was refused or something failed.
  // "stuck": thinking or working for 45 s straight, which looks like a freeze.
  Connections {
    target: jarvis
    function onMishapCountChanged() { if (root.mascot.crash) root.mascot.crash(jarvis.mishapKind) }
    // D269: angry on your behalf for a few seconds (a dangerous command blocked, a security alert)
    function onAngryCountChanged() { if (root.mascot.anger) root.mascot.anger(jarvis.angryWhy) }
  }
  Timer {
    interval: 45000
    running: root.mood === "thinking" || root.mood === "working"
    onTriggered: if (root.mascot.crash) root.mascot.crash("stuck")
  }

  // ---------- idle: fade, then sleep ----------
  property real quietSince: Date.now() / 1000
  property real now: Date.now() / 1000
  Timer { interval: 1000; running: true; repeat: true; onTriggered: root.now = Date.now() / 1000 }
  onMoodChanged: quietSince = Date.now() / 1000
  onAwaitingChanged: quietSince = Date.now() / 1000
  onHoveredChanged: quietSince = Date.now() / 1000     // touching it wakes it up for a while
  onDraggingChanged: quietSince = Date.now() / 1000
  readonly property bool quiet: !active && !awaiting && !hovered && !dragging && follow === 0
  readonly property bool drowsy: quiet && now - quietSince > prefs.fade_after_s
  readonly property bool asleep: (quiet && now - quietSince > prefs.sleep_after_s) || off

  // ---------- where it is ----------
  property bool hovered: false
  readonly property bool dragging: area.dragging
  // u = screen pixels per pixel-art unit; the characters are 16 x 13 units. companion.size picks it
  // (D167, bug F148): 6 was the old fixed size, far too big on a scaled screen (2.25x: 1280 x 800 logical),
  // so medium is 4 and 6 stays as large. Anything unknown counts as medium.
  readonly property real u: ({ small: 3, medium: 4, large: 6 })[prefs.size] || 4
  property real posX: 0
  property real posY: 0
  property bool placeReady: false
  property bool componentReady: false
  property bool positionReady: false
  readonly property real viewportWidth: input.screen ? input.screen.width : 0
  readonly property real viewportHeight: input.screen ? input.screen.height : 0

  function clampPos() {
    if (!positionReady) return
    posX = Math.max(0, Math.min(Math.max(0, viewportWidth - mascot.implicitWidth), posX))
    posY = Math.max(0, Math.min(Math.max(0, viewportHeight - mascot.implicitHeight), posY))
  }
  function savePos() {
    if (!positionReady) return
    place.x = Math.round(posX)
    place.y = Math.round(posY)
  }
  // the first placement: the remembered place, or the bottom-right corner (the owner's choice)
  function restorePosition() {
    if (positionReady || !componentReady || !placeReady || !loader.item || viewportWidth <= 0 || viewportHeight <= 0) return
    posX = isFinite(place.x) && place.x >= 0 ? place.x : viewportWidth - mascot.implicitWidth - 24
    posY = isFinite(place.y) && place.y >= 0 ? place.y : viewportHeight - mascot.implicitHeight - 24
    positionReady = true
    clampPos()
    savePos()
  }
  function geometryChanged() {
    area.cancelDrag()
    if (viewportWidth <= 0 || viewportHeight <= 0) return
    if (!positionReady) { restorePosition(); return }
    clampPos()
    savePos()
  }
  Component.onCompleted: { componentReady = true; Qt.callLater(root.restorePosition) }
  onViewportWidthChanged: Qt.callLater(root.geometryChanged)
  onViewportHeightChanged: Qt.callLater(root.geometryChanged)
  onUChanged: Qt.callLater(root.geometryChanged)
  onKindChanged: Qt.callLater(root.geometryChanged)

  // ---------- the character ----------
  // an old saved choice (auren, veyra, orb: archived, D111) or anything unknown falls back to Jarvis
  readonly property string kind: ["jarvis", "panda", "owl", "penguin"].indexOf(prefs.character) >= 0 ? prefs.character : "jarvis"
  readonly property Item mascot: loader.item || placeholder
  Item { id: placeholder; property real u: 6; property real padX: 4; property real padTop: 6; implicitWidth: 144; implicitHeight: 108
         property Item hitbox: placeholder; property real bubbleAnchorY: 0; property string mood: "idle"
         function poke() {} function crash(kind) {} function anger(why) {} }
  Component { id: jarvisComponent; Jarvis {} }
  Component { id: pandaComponent; Panda {} }
  Component { id: owlComponent; Owl {} }
  Component { id: penguinComponent; Penguin {} }

  // Every input of the character (MascotBase's contract) bound to Jarvis's state. The animals have no
  // writing pose: while you dictate they type it on their keyboard (shown as working).
  function bindMascot(m) {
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
    m.pointerX = Qt.binding(() => area.mouseX / area.width)
    m.pointerY = Qt.binding(() => area.mouseY / area.height)
    m.handsFree = Qt.binding(() => jarvis.handsFree)
    m.follow = Qt.binding(() => root.follow)
    m.stranger = Qt.binding(() => jarvis.strangerVoice)
    m.dictating = Qt.binding(() => jarvis.dictating)
    m.standby = Qt.binding(() => jarvis.standby)
    m.deep = Qt.binding(() => jarvis.answering === "sonnet")
    m.textOnly = Qt.binding(() => jarvis.muted)
    Qt.callLater(root.restorePosition)
    Qt.callLater(root.geometryChanged)
  }
  Connections {
    target: root.mascot
    function onImplicitWidthChanged() { Qt.callLater(root.geometryChanged) }
    function onImplicitHeightChanged() { Qt.callLater(root.geometryChanged) }
  }

  // ---------- surface 1: the drawing (small, moves with the character, never takes input) ----------
  PanelWindow {
    id: drawing
    visible: root.positionReady && !place.hidden
    screen: input.screen
    color: "transparent"
    WlrLayershell.namespace: "jarvis-overlay"      // hands/screen.py OWN_LAYER; the no-screen-share rule
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    exclusionMode: ExclusionMode.Ignore
    anchors { left: true; top: true }
    margins { left: Math.round(root.posX); top: Math.round(root.posY) }
    implicitWidth: Math.ceil(root.mascot.implicitWidth)
    implicitHeight: Math.ceil(root.mascot.implicitHeight)
    mask: Region {}                                 // all clicks go through (input is surface 2)

    Item {
      anchors.fill: parent
      opacity: root.off ? 0.4 : root.drowsy ? root.prefs.idle_opacity : 1
      Behavior on opacity { NumberAnimation { duration: root.prefs.calm ? 0 : 700; easing.type: Easing.InOutQuad } }
      layer.enabled: opacity < 0.999      // fade as one picture, so overlapping parts don't show through
      Loader {
        id: loader
        sourceComponent: root.kind === "panda" ? pandaComponent : root.kind === "owl" ? owlComponent
                       : root.kind === "penguin" ? penguinComponent : jarvisComponent
        onLoaded: root.bindMascot(item)
      }
    }
  }

  // ---------- surface 2: input (full-screen, transparent; only the character's box takes clicks) ----------
  PanelWindow {
    id: input
    visible: true          // always: it gives the screen size; the mask is empty while hidden
    color: "transparent"
    WlrLayershell.namespace: "jarvis-input"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    exclusionMode: ExclusionMode.Ignore
    anchors { left: true; top: true; right: true; bottom: true }
    // the character's box only, or the whole screen while a button is held (a drag can go anywhere)
    mask: Region {
      x: area.held ? 0 : Math.floor(area.x)
      y: area.held ? 0 : Math.floor(area.y)
      width: area.held ? input.width : (root.positionReady && !place.hidden ? Math.ceil(area.width) : 0)
      height: area.held ? input.height : (root.positionReady && !place.hidden ? Math.ceil(area.height) : 0)
    }

    MascotDragArea {
      id: area
      x: root.posX + mascot.hitbox.x + mascot.padX * mascot.u
      y: root.posY + mascot.hitbox.y + mascot.padTop * mascot.u
      width: mascot.hitbox.width
      height: mascot.hitbox.height
      coordinateSpace: input.contentItem
      targetX: root.posX
      targetY: root.posY
      maximumX: root.viewportWidth - mascot.implicitWidth
      maximumY: root.viewportHeight - mascot.implicitHeight
      onEntered: root.hovered = true
      onExited: root.hovered = false
      onMoved: (x, y) => { root.posX = x; root.posY = y }
      onDropped: root.savePos()
      onTapped: (button) => {
        if (button === Qt.LeftButton) root.clicked()
        else if (button === Qt.RightButton) jarvis.send("cancel")   // right-click = stop (owner's choice)
      }
    }
  }

  // Left click: talk / send, or stop what is running. Off: a poke (the daemon starts and stops this window).
  function clicked() {
    if (off || mood === "starting" || mood === "error") mascot.poke()
    else if (mood === "speaking" || mood === "thinking" || mood === "working") jarvis.send("cancel")
    else jarvis.send("talk", { action: "toggle" })
  }

  // ---------- the speech bubble: what it says ----------
  property string lastCaption: ""
  property real captionUntil: 0
  Connections {
    target: jarvis
    function onStatusChanged() {     // keep the last answer up for a moment after Jarvis stops talking
      if (jarvis.status === "idle" && jarvis.caption) { root.lastCaption = jarvis.caption; root.captionUntil = Date.now() / 1000 + 4 }
    }
  }
  Timer { id: hoverHint; property bool shown: false; interval: 700; running: root.hovered
          onRunningChanged: if (running) shown = false; onTriggered: shown = true }

  // the main text (plain text: it comes from speech) and a short hint line under it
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
    if (hovered && hoverHint.shown) return "Click to talk · drag to move"
    return ""
  }
  readonly property string bubbleHint: awaiting ? "Or Super+Y for yes"
                                     : mood === "listening" ? "Press Super+Z again to send"
                                     : mood === "thinking" || mood === "working" ? "Click to stop"
                                     : jarvis.dictating && mood === "idle" ? "Say \"stop dictation\" to end" : ""
  readonly property bool bubbleMuted: mood === "thinking" || mood === "working" || mood === "starting"
                                     || (mood === "listening" && !jarvis.partial) || (hovered && !active && !awaiting)
  // long text keeps its newest words in view (a bubble shows at most ~5 lines)
  readonly property string bubbleBody: bubbleText.length > 220 ? "…" + bubbleText.slice(-220) : bubbleText

  // ---------- surface 3: the bubble ----------
  property color bg: "#0b0f14"
  property color fg: "#d6e2ea"
  property color accent: "#4fd1ff"
  FileView {     // the Omarchy theme's colours, following theme changes
    path: Quickshell.env("HOME") + "/.local/state/omarchy/current/theme/colors.toml"
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    onLoaded: {
      var lines = text().split("\n")
      for (var i = 0; i < lines.length; i++) {
        var m = lines[i].match(/^\s*(background|foreground|accent)\s*=\s*"(#[0-9a-fA-F]{6})"/)
        if (m) root[m[1] === "background" ? "bg" : m[1] === "foreground" ? "fg" : "accent"] = m[2]
      }
    }
  }

  PanelWindow {
    id: bubbleWin
    visible: drawing.visible && root.bubbleText !== "" && input.screen !== null
    screen: input.screen
    color: "transparent"
    WlrLayershell.namespace: "jarvis-bubble"
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.keyboardFocus: WlrKeyboardFocus.None
    exclusionMode: ExclusionMode.Ignore
    mask: Region { item: answerRow }       // clicks go through, except on Yes and No

    // above the character when there is room, otherwise below it; never off the screen sideways
    readonly property real mascotCenter: root.posX + mascot.implicitWidth / 2
    readonly property bool above: root.posY + mascot.bubbleAnchorY - implicitHeight > 8
    anchors { left: true; top: true }
    margins {
      left: Math.max(6, Math.min((screen ? screen.width : 1920) - implicitWidth - 6, mascotCenter - implicitWidth / 2))
      top: above ? root.posY + mascot.bubbleAnchorY - implicitHeight : root.posY + mascot.implicitHeight - mascot.u
    }
    implicitWidth: card.width
    implicitHeight: card.height + tail.height

    Rectangle {
      id: card
      y: bubbleWin.above ? 0 : tail.height
      width: Math.max(root.awaiting ? 140 : 0, Math.min(300, Math.max(measure.implicitWidth, hintMeasure.implicitWidth) + 24))
      height: column.implicitHeight + 16
      radius: 10
      color: Qt.rgba(root.bg.r, root.bg.g, root.bg.b, 0.97)
      border.color: Qt.rgba(root.accent.r, root.accent.g, root.accent.b, 0.8)
      border.width: 1
      readonly property color textColor: root.bubbleMuted ? Qt.rgba(root.fg.r, root.fg.g, root.fg.b, 0.7) : root.fg

      // unwrapped copies of the texts: their natural width, capped at the wrap width
      Text { id: measure; visible: false; text: root.bubbleBody; textFormat: Text.PlainText; font: body.font }
      Text { id: hintMeasure; visible: false; text: root.bubbleHint; textFormat: Text.PlainText; font: hint.font }

      Column {
        id: column
        x: 12
        y: 8
        width: card.width - 24
        spacing: 2
        Text {
          id: body
          width: parent.width
          text: root.bubbleBody
          textFormat: Text.PlainText          // speech is never markup
          color: card.textColor
          font.family: "monospace"
          font.pixelSize: 13
          font.italic: root.bubbleMuted
          wrapMode: Text.Wrap
          maximumLineCount: 6
        }
        Text {
          id: hint
          visible: text !== ""
          width: parent.width
          text: root.bubbleHint
          textFormat: Text.PlainText
          color: Qt.rgba(root.fg.r, root.fg.g, root.fg.b, 0.6)
          font.family: "monospace"
          font.pixelSize: 11
          wrapMode: Text.Wrap
        }
        // Yes and No while Jarvis waits (same as saying it, Super+Y or `ctl yes`)
        Item {
          width: parent.width
          height: root.awaiting ? answerRow.height + 8 : 0
          visible: root.awaiting
          Row {
            id: answerRow
            y: 8
            spacing: 8
            width: root.awaiting ? implicitWidth : 0
            height: root.awaiting ? 24 : 0
            Repeater {
              model: [{ label: "Yes", yes: true }, { label: "No", yes: false }]
              Rectangle {
                required property var modelData
                width: 56
                height: 24
                radius: 6
                color: modelData.yes ? root.accent : "transparent"
                border.color: root.accent
                border.width: 1
                Text {
                  anchors.centerIn: parent
                  text: parent.modelData.label
                  textFormat: Text.PlainText
                  color: parent.modelData.yes ? root.bg : root.fg
                  font.family: "monospace"
                  font.pixelSize: 12
                  font.bold: true
                }
                MouseArea {
                  anchors.fill: parent
                  cursorShape: Qt.PointingHandCursor
                  onClicked: jarvis.answer(parent.modelData.yes)
                }
              }
            }
          }
        }
      }
    }

    Rectangle {   // the little tail pointing at the character
      id: tail
      width: 10
      height: 10
      rotation: 45
      color: card.color
      border.color: card.border.color
      border.width: 1
      x: Math.max(12, Math.min(card.width - 22, bubbleWin.mascotCenter - bubbleWin.margins.left - 5))
      y: bubbleWin.above ? card.height - 5 : 5
      z: -1
    }
  }

  // ---------- surface 4: the answer reader (D229, trial; ui.reader = quickshell) ----------
  // Reader.qml shows itself on "reader_show" and sits beside the character, moving when it moves
  Reader {
    link: jarvis
    screen: input.screen
    botX: root.posX
    botY: root.posY
    botW: root.mascot.implicitWidth
    botH: root.mascot.implicitHeight
    botShown: root.positionReady && !place.hidden
  }

  // ---------- remote control (the bar panel) ----------
  IpcHandler {
    target: "companion"
    function show(): string { place.hidden = false; return "shown" }
    function hide(): string { place.hidden = true; return "hidden" }
    function toggle(): string { place.hidden = !place.hidden; return place.hidden ? "hidden" : "shown" }
    function poke(): string { mascot.poke(); return "poked" }
    function reset(): string {   // back to the bottom-right corner (the size is companion.size)
      area.cancelDrag()
      if (!input.screen) return "no screen"
      root.posX = input.screen.width - mascot.implicitWidth - 24
      root.posY = input.screen.height - mascot.implicitHeight - 24
      root.savePos()
      return "reset"
    }
    function state(): string {
      return JSON.stringify({ hidden: place.hidden, size: root.prefs.size, x: root.posX, y: root.posY, mood: mascot.mood,
                              character: root.kind, drowsy: root.drowsy, asleep: root.asleep })
    }
  }
}
