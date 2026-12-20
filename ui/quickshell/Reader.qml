// Reader (D229, trial): the answer reader drawn by Quickshell instead of a Chrome window (the web reader, D214, stays;
// the setting ui.reader picks which one opens). Created by shell.qml next to the hover bot.
//
// A layer surface on the Overlay layer, like the bot: drawn above every window, fullscreen ones too, and it takes the
// pointer without needing focus (F295 can't happen here). It opens when Jarvis sends "reader_show" (a full worked
// answer, "show the answer", the reader key, `ctl reader`), beside the bot on the side with more room, and moves when
// the bot moves (a binding: no polling, no window rules). A resize never moves it, like the web reader (D217).
//
// The answer comes from Jarvis as blocks of Qt rich text (reader_page: ipc/reader_qt.py) with each formula as an SVG
// picture made for this text's x-height and ink colour. Text blocks are read-only TextEdits (select with the mouse,
// Ctrl+C after a click); each code block is a rounded, padded box of its own with coloured code, and a line too wide
// for it scrolls sideways instead of wrapping (F297: Qt's rich text can't round or pad a block, and wrapped code lost
// its indentation). All of it is inside a Flickable without a scrollbar (the owner, 12-03). ‹ › step through the
// last 20 answers, Copy puts the whole answer (Markdown and LaTeX) on the clipboard, X closes, and so does the reader
// key (keys.reader, Super+Shift+R or the one you set) pressed while it is open (D236). The bottom-right grip
// resizes it (at least 260 x 180); the size is saved by Jarvis (reader_size, ~/.jarvis/data/reader.json).
//
// Follow-ups (D234), like a chat on Claude's or ChatGPT's site: the box at the bottom (ReaderAsk.qml) asks Jarvis about
// the answer shown (reader_ask), without sending the screen again. Your question appears at once as a bubble under the
// answer, then the reply as it is written (reader_chat events -> reader_live), then the next follow-up below that.
// Finished follow-ups are saved in the answer's own file, so stepping back to an older answer shows its whole thread.
// Its mic (D235, in ReaderAsk.qml) puts spoken words into the box, and can send them by itself when you stop.
// The blocks themselves are drawn by ReaderBlock.qml.
import QtQuick
import Quickshell
import Quickshell.Wayland

PanelWindow {
  id: reader

  // ---------- given by shell.qml ----------
  required property var link                      // JarvisLink: reader_show/chat, reader_page/size/ask/live/stop
  property real botX: 0
  property real botY: 0
  property real botW: 0
  property real botH: 0
  property bool botShown: false                   // false: the bot is hidden, so open on the right
  property real viewportWidth: screen ? screen.width : 1280
  property real viewportHeight: screen ? screen.height : 800

  // ---------- the look: the web reader's dark colours (theme.css, dark) ----------
  readonly property color ink: "#e8ecef"
  readonly property color ink2: "#9aa5ad"
  readonly property color sheet: "#111315"
  readonly property color bar: "#1a1d20"
  readonly property color well: "#060708"
  readonly property color line: Qt.rgba(170 / 255, 215 / 255, 1, 0.12)
  readonly property color accent: "#4fd8ff"
  readonly property color knob: "#d9e0e4"
  readonly property color knobInk: "#0e1215"
  readonly property color selection: Qt.rgba(79 / 255, 216 / 255, 1, 0.35)   // selected text: the accent, see-through
  readonly property color bubble: "#262b30"       // your follow-up questions (D234): a step lighter than the header
  readonly property color warn: "#ff9b8a"         // "Couldn't answer: …"
  readonly property int gap: 12                   // from the bot (reader.py GAP)
  readonly property int edge: 12                  // from the screen's edges (MARGIN)
  readonly property int top: 48                   // clears the bar (TOP)
  readonly property int smallestW: 260
  readonly property int smallestH: 180

  // ---------- state ----------
  property bool open: false
  property var page: ({ count: 0, index: 0 })     // the shown answer: {count, index, at, request, text, html}
  property int index: 0                           // 0 = the newest
  property real wantW: 420                        // the size you picked (reader.json; 420 x 560 at first)
  property real wantH: 560
  property real placeX: 0                         // where it is: set on opening and when the bot moves
  property real placeY: 0
  property bool resizing: false
  readonly property bool small: implicitWidth < 340
  property bool copied: false
  // scrolling (see the Flickable): page px per touchpad finger px, at any speed (3 was "too slow"), and px a wheel
  // click (Qt's own was about half: "too slow")
  readonly property real touchGain: 7
  readonly property real wheelStep: 120

  visible: open
  color: "transparent"
  WlrLayershell.namespace: "jarvis-reader"
  WlrLayershell.layer: WlrLayer.Overlay
  WlrLayershell.keyboardFocus: WlrKeyboardFocus.OnDemand   // a click gives it the keys (Ctrl+C); opening never does
  exclusionMode: ExclusionMode.Ignore
  anchors { left: true; top: true }
  margins { left: Math.round(placeX); top: Math.round(placeY) }
  // kept on the screen: never wider or taller than the room from its corner
  implicitWidth: Math.round(Math.max(smallestW, Math.min(wantW, viewportWidth - placeX - edge)))
  implicitHeight: Math.round(Math.max(smallestH, Math.min(wantH, viewportHeight - placeY - edge)))

  // ---------- where it goes (the same rule as reader.py placement) ----------
  // beside the bot on the side with more room, its top level with the bot's, kept on the screen; without the bot,
  // on the right under the bar
  function place() {
    var w = Math.min(wantW, viewportWidth - 2 * edge), h = Math.min(wantH, viewportHeight - top - edge)
    var x, y
    if (!botShown) {
      x = viewportWidth - w - edge; y = top
    } else {
      x = botX + botW / 2 > viewportWidth / 2 ? botX - gap - w : botX + botW + gap   // towards the middle
      y = botY
    }
    placeX = Math.max(edge, Math.min(x, viewportWidth - w - edge))
    placeY = Math.max(top, Math.min(y, viewportHeight - h - edge))
  }
  // only a move of the bot moves it (D217): a resize never makes it jump
  onBotXChanged: if (open && !resizing) place()
  onBotYChanged: if (open && !resizing) place()
  onBotShownChanged: if (open) place()
  onViewportWidthChanged: if (open) place()
  onViewportHeightChanged: if (open) place()

  // ---------- the answer ----------
  // what the page is drawn for: the text's x-height and ascent (formulas), ink colour, width and character width (F299)
  function measures() {
    return { ex: metrics.xHeight, ascent: metrics.ascent, ink: String(ink), width: textWidth - 4, char: charWidth }
  }
  function load(at, keep, then, was) {
    // ask Jarvis for answer `at` as Qt rich text, its formulas sized for this text and no wider than the page; the
    // text's character width (charWidth) lets it measure a table's words, to keep a table that fits a table (F299).
    // keep: stay where the page is scrolled (a resize, a follow-up just saved, the reader opened again), else start
    // at the top. was: the answer's file it should still be (reopening, F468); when it isn't, newer answers came
    // meanwhile and the newest shows from the top. then(): after
    var args = measures()
    index = Math.max(0, at)
    args.index = index
    link.request("reader_page", args, function (ok, result) {
      if (!ok || !result) return
      var moved = !!was && result.name !== was
      if (moved && result.index !== 0) { load(0); return }   // the answer you were on moved down the list
      var first = page.count === 0 && result.size
      page = result
      index = result.index || 0
      // the page keeps its scroll by itself: the Flickable's place is never reset while the reader is closed
      if (!keep || moved) flick.jump(0)
      if (then) then()
      if (first && (result.size[0] !== wantW || result.size[1] !== wantH)) {
        // the size you picked last time: take it, and ask again for that width (tables, formulas)
        wantW = result.size[0]; wantH = result.size[1]; place()
        load(index)
      }
    })
  }
  // the answer's width from the reader's own size, less the page's margins (see the Flickable). F298: a just-opened
  // reader asked for its page before it was laid out, so the width it sent could be below 0, and every table of three
  // columns or more then came stacked, one block per row, in a reader with room for it
  readonly property real textWidth: implicitWidth - (small ? 23 : 36)
  function show(toggle) {
    // open beside the bot. F468: it used to start at the top of the newest answer every time, so closing and opening
    // it again lost your place. Now the reader key (toggle) opens it just as you left it: the same answer, scrolled
    // where it was. A new answer or "show the answer" shows the newest: where you left it when that is the one you
    // were reading, else from the top. Already open: the newest, from the top
    var wasOpen = open
    open = true
    if (!wasOpen) place()
    if (wasOpen || !page.name) load(0)
    else if (toggle) load(index, true, null, page.name)
    else load(0, index === 0, null, page.name)
    pullLive()                                    // a follow-up may be running, or have ended while it was closed
  }
  function hide() {                               // X, or the reader key pressed again (D236)
    composer.cancelMic()                          // an open mic closes too; a reply being written still finishes and
    open = false                                  // is saved, and shows when the reader opens again
  }
  Connections {
    target: reader.link
    // the reader key toggles (D236): pressed again while the reader is open, it closes, like Super+Z's second press.
    // A new answer or "show the answer" (toggle false) only ever opens
    function onReaderShow(toggle) { if (toggle && reader.open) reader.hide(); else reader.show(toggle) }
    function onReaderChat() { if (reader.open) reader.pullLive() }
  }

  // ---------- follow-ups (D234) ----------
  // live: the follow-up being answered, as reader_live gives it: {phase: thinking|writing|done|stopped|failed,
  // name: its answer's file, question, error, blocks: the reply so far}. Shown only under the answer it belongs to
  property var live: ({ phase: "" })
  readonly property bool busy: live.phase === "thinking" || live.phase === "writing"
  readonly property bool liveHere: live.phase !== "" && live.name === page.name
  property bool pulling: false                    // one reader_live at a time; events meanwhile ask once more after
  property bool pullAgain: false

  function sendFollowUp() {
    // your question shows at once (a bubble and "Thinking…"); Jarvis answers it as a turn of its own (reader_ask)
    var text = composer.text.trim()
    if (text === "" || busy || !page.name) return
    composer.text = ""
    var name = page.name
    live = { phase: "thinking", name: name, question: text, error: "", blocks: [] }
    flick.stick = true                            // follow the reply down as it is written
    flick.scrollTo(flick.lowest)
    link.request("reader_ask", { name: name, text: text }, function (ok, result) {
      if (!ok) took({ phase: "failed", name: name, question: text, error: String(result), blocks: [] })
    })
  }
  function stopFollowUp() {
    // stop it; and ask where it is, so a reader left "busy" (Jarvis restarted meanwhile) is never stuck
    link.send("reader_stop", {})
    pullLive()
  }

  function pullLive() {
    // the reply so far, rendered for this page (formulas, tables, code boxes like the answer's)
    if (pulling) { pullAgain = true; return }
    pulling = true
    link.request("reader_live", measures(), function (ok, result) {
      pulling = false
      if (ok && result) took(result)
      if (pullAgain) { pullAgain = false; pullLive() }
    })
  }
  function took(result) {
    if (result.phase === "done" || result.phase === "stopped") {
      // saved in the answer's file now: show the thread again where it is scrolled, then drop the live copy (in that
      // order, so the reply never vanishes for a moment). Nothing live here (one that ended before the reader
      // opened): the page just loaded has it already
      if (live.phase === "") return
      if (result.name === page.name && open) load(index, true, function () { reader.live = ({ phase: "" }) })
      else live = ({ phase: "" })
      return
    }
    if (result.phase === "failed" && composer.text === "") composer.text = result.question   // to try again
    live = result
  }

  function when(seconds) {
    // Unix seconds -> "14:05" today, else "3 Dec 14:05" (like the web reader)
    if (!seconds) return ""
    var date = new Date(seconds * 1000), now = new Date()
    var clock = Qt.formatTime(date, "HH:mm")
    return date.toDateString() === now.toDateString() ? clock : Qt.formatDate(date, "d MMM") + " " + clock
  }

  FontMetrics { id: metrics; font.pixelSize: 15 }   // the answer's text (the TextEdits below use the same size)
  // px a character of ordinary text, spaces included (7.0 in Adwaita Sans 15 px). Not averageCharacterWidth: that is
  // the font's own figure, weighted towards capitals (9.6 here), and it stacked tables that fit (F299)
  readonly property string sample: "the clipped count of each word in a reference"
  readonly property real charWidth: metrics.advanceWidth(sample) / sample.length

  // one round header button: a light knob with a glyph, like the web reader's
  component Knob: Rectangle {
    id: knobItem
    property string label: ""
    signal clicked()
    width: 30
    height: 30
    radius: 15
    color: knobMouse.pressed ? Qt.darker(reader.knob, 1.15) : reader.knob
    opacity: enabled ? 1 : 0.35
    Text {
      anchors.centerIn: parent
      text: knobItem.label
      color: reader.knobInk
      font.pixelSize: 15
      font.weight: Font.DemiBold
    }
    MouseArea {
      id: knobMouse
      anchors.fill: parent
      cursorShape: Qt.PointingHandCursor
      onClicked: knobItem.clicked()
    }
  }   // the text's x-height sizes the formulas (MathJax "ex")

  Timer { id: copiedTimer; interval: 1500; onTriggered: reader.copied = false }

  // ---------- the card ----------
  Rectangle {
    anchors.fill: parent
    radius: 22
    color: reader.sheet
    border.color: reader.line
    border.width: 1

    // the header: the question, its time, ‹ n / 20 ›, Copy, X
    Rectangle {
      id: header
      anchors { left: parent.left; right: parent.right; top: parent.top; margins: 8 }
      height: 46
      radius: 18
      color: reader.bar

      Column {
        anchors { left: parent.left; leftMargin: 14; right: keys.left; rightMargin: 8; verticalCenter: parent.verticalCenter }
        Text {
          width: parent.width
          text: reader.page.request || "Answers"
          color: reader.ink
          font.pixelSize: 13
          font.weight: Font.DemiBold
          elide: Text.ElideRight
        }
        Text {
          text: reader.when(reader.page.at)
          color: reader.ink2
          font.pixelSize: 11
          visible: text !== ""
        }
      }

      Row {
        id: keys
        anchors { right: parent.right; rightMargin: 7; verticalCenter: parent.verticalCenter }
        spacing: 5
        Knob { label: "‹"; enabled: reader.index < reader.page.count - 1; onClicked: reader.load(reader.index + 1) }
        Text {
          anchors.verticalCenter: parent.verticalCenter
          visible: reader.page.count > 1 && !reader.small       // a small reader keeps the room for the title
          text: (reader.index + 1) + " / " + reader.page.count
          color: reader.ink2
          font.pixelSize: 11
        }
        Knob { label: "›"; enabled: reader.index > 0; onClicked: reader.load(reader.index - 1) }
        Knob {
          label: reader.copied ? "✓" : "⧉"
          enabled: !!reader.page.text
          onClicked: { Quickshell.clipboardText = reader.page.text || ""; reader.copied = true; copiedTimer.restart() }
        }
        Knob { label: "✕"; onClicked: reader.hide() }
      }
    }

    // the answer: real text (select with the mouse), scrolling inside, no scrollbar
    Flickable {
      id: flick
      // a small reader (under 340 px, like the web reader's D216 rule) keeps more room for the text
      anchors { left: parent.left; right: parent.right; top: header.bottom
                bottom: composer.visible ? composer.top : parent.bottom
                leftMargin: reader.small ? 13 : 20; rightMargin: reader.small ? 10 : 16; topMargin: 12
                bottomMargin: composer.visible ? 8 : 14 }
      clip: true
      contentWidth: width
      contentHeight: answer.implicitHeight + 24
      boundsBehavior: Flickable.StopAtBounds
      flickableDirection: Flickable.VerticalFlick
      interactive: false                  // the scrolling below moves it; a mouse drag selects text instead

      // ---------- smooth, natural scrolling (the owner, 12-03: "smooth, just like web UIs", then F296: "natural, not
      // accelerated") ----
      // Qt's Flickable jumps once per wheel click. Here every input moves a target and each frame the page eases
      // towards it (FrameAnimation, in step with the screen): a wheel click goes `step` px; touchpad fingers move it
      // `gain` times as far as they moved (the touchpad is set slow, Hyprland scroll_factor 0.16). The page moves only
      // while the fingers move and stops with them: no glide after a swipe, so a fast swipe goes no further than a
      // slow one of the same length (F296: the glide made it feel accelerated).
      property real target: 0              // where the page is heading (contentY)
      // D234: stay at the bottom while a follow-up's reply grows; set when you send one, let go when you scroll up
      property bool stick: false
      readonly property real lowest: Math.max(0, contentHeight - height)
      function scrollTo(y) { target = Math.max(0, Math.min(lowest, y)) }
      function jump(y) { stick = false; scrollTo(y); contentY = target }    // a new page starts at once
      function wheel(dy) { scrollTo(target - dy); stick = target >= lowest - 2 }   // every wheel and touchpad move
      onLowestChanged: if (stick || target > lowest) scrollTo(stick ? lowest : target)   // grew, or got shorter

      WheelHandler {                       // two fingers on the touchpad: touchGain times as far as they move
        acceptedDevices: PointerDevice.TouchPad
        target: null
        onWheel: event => {
          flick.wheel(event.pixelDelta.y * reader.touchGain)
          event.accepted = true
        }
      }

      WheelHandler {                       // a mouse wheel: wheelStep px a click
        acceptedDevices: PointerDevice.Mouse
        target: null
        onWheel: event => {
          flick.wheel(event.angleDelta.y / 120 * reader.wheelStep)
          event.accepted = true
        }
      }

      FrameAnimation {                     // every frame while the page is behind its target: ease towards it
        running: Math.abs(flick.contentY - flick.target) > 0.3
        onTriggered: {
          var dt = Math.min(frameTime, 0.05)   // a late frame never makes it jump
          // 63 % of the way every 45 ms: smooths the touchpad's whole-pixel steps, never behind for long
          flick.contentY += (flick.target - flick.contentY) * (1 - Math.exp(-dt / 0.045))
          if (Math.abs(flick.target - flick.contentY) < 0.3) flick.contentY = flick.target
        }
      }

      // the answer: its text and code blocks one under another, in reader_page's order
      Column {
        id: answer
        width: flick.width

        Text {                             // nothing to show yet
          visible: !(reader.page.blocks && reader.page.blocks.length)
          width: parent.width
          wrapMode: Text.Wrap
          color: reader.ink
          font.pixelSize: 15
          text: reader.link.named(reader.link.alive ? "Ask Jarvis to explain something, and the full answer shows here."
                                                     : "Jarvis isn't running.")
        }

        Repeater {
          model: reader.page.blocks || []
          delegate: ReaderBlock { view: reader; pager: flick; width: answer.width }
        }

        // the follow-up being answered (D234): your question at once, then the reply as it is written
        Repeater {
          model: reader.liveHere ? [{ kind: "ask", text: reader.live.question }].concat(reader.live.blocks || []) : []
          delegate: ReaderBlock { view: reader; pager: flick; width: answer.width }
        }
        Text {                             // waiting for the first words: a slow, soft pulse
          id: thinking
          visible: reader.liveHere && reader.busy && !(reader.live.blocks && reader.live.blocks.length)
          text: "Thinking…"
          color: reader.ink2
          font.pixelSize: 14
          SequentialAnimation on opacity {
            running: thinking.visible
            loops: Animation.Infinite
            NumberAnimation { to: 0.35; duration: 700; easing.type: Easing.InOutSine }
            NumberAnimation { to: 1; duration: 700; easing.type: Easing.InOutSine }
          }
        }
        Text {                             // it failed: said plainly (the question is back in the box to try again)
          visible: reader.liveHere && reader.live.phase === "failed"
          width: parent.width
          wrapMode: Text.Wrap
          text: "Couldn't answer: " + (reader.live.error || "unknown") + "."
          color: reader.warn
          font.pixelSize: 14
        }
        Item { width: 1; height: 8 }       // a little room under the last line
      }
    }

    // the follow-up box (D234), once there is an answer to ask about
    ReaderAsk {
      id: composer
      view: reader
      visible: reader.page.count > 0
      anchors { left: parent.left; right: parent.right; bottom: parent.bottom; margins: 10 }
    }

    // the grip: drag to resize, top-left kept; the size is saved when you let go
    Item {
      id: grip
      anchors { right: parent.right; bottom: parent.bottom }
      width: 24
      height: 24
      Canvas {
        anchors.centerIn: parent
        width: 14
        height: 14
        opacity: gripArea.containsMouse || reader.resizing ? 1 : 0.5
        onPaint: {
          var c = getContext("2d")
          c.strokeStyle = String(reader.ink2); c.lineWidth = 1.5; c.lineCap = "round"
          c.beginPath(); c.moveTo(13, 1); c.lineTo(1, 13); c.moveTo(13, 6); c.lineTo(6, 13); c.moveTo(13, 10); c.lineTo(10, 13)
          c.stroke()
        }
      }
      MouseArea {
        id: gripArea
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.SizeFDiagCursor
        property point from
        property real fromW
        property real fromH
        // window coordinates: the top-left doesn't move while resizing, so they stay true as the window grows
        onPressed: mouse => {
          from = mapToItem(null, mouse.x, mouse.y); fromW = reader.width; fromH = reader.height; reader.resizing = true
        }
        onPositionChanged: mouse => {
          if (!pressed) return
          var p = mapToItem(null, mouse.x, mouse.y)
          reader.wantW = Math.max(reader.smallestW, Math.min(fromW + p.x - from.x, reader.viewportWidth - reader.placeX - reader.edge))
          reader.wantH = Math.max(reader.smallestH, Math.min(fromH + p.y - from.y, reader.viewportHeight - reader.placeY - reader.edge))
        }
        onReleased: {
          reader.resizing = false
          reader.link.send("reader_size", { w: Math.round(reader.wantW), h: Math.round(reader.wantH) })
          reader.load(reader.index, true)   // formulas wider than the new width are scaled to fit; stays in place
        }
      }
    }
  }

  // Qt's rich-text style sheet: calm and readable, like the web reader's answer (headings, lists, tables, code)
  function css() {
    // headings arrive as <p class="h2"> …: Qt ignores a style sheet's size on <h1>-<h6> (reader_qt.to_html)
    return "p.h1 { font-size: 20px; font-weight: 700; margin-top: 18px; margin-bottom: 6px; }" +
           "p.h2 { font-size: 17px; font-weight: 650; margin-top: 18px; margin-bottom: 6px; }" +
           "p.h3 { font-size: 15.5px; font-weight: 650; margin-top: 14px; margin-bottom: 4px; }" +
           "p.h4, p.h5, p.h6 { font-size: 15px; font-weight: 650; margin-top: 12px; margin-bottom: 4px; }" +
           // a table too wide for the reader comes as one block per row (reader_qt._table, F298): the row's first cell
           // as a bold title, then each other cell beside its column's name, the names small and grey
           "p.rowtitle { font-weight: 650; margin-top: 12px; margin-bottom: 2px; }" +
           "table.pairs { margin-bottom: 0px; }" +                       // the rows stay close, the titles part them
           "td.label { font-size: 12.5px; color: " + ink2 + "; vertical-align: top; }" +
           // every line at least 26 px (a px line-height is a least height in Qt): a simple formula's picture is
           // ~25 px tall (reader_qt.fit), so lines with and without one are spaced alike, like the web's 1.65
           "p { margin-top: 0px; margin-bottom: 9px; line-height: 26px; }" +
           "ul, ol { -qt-list-indent: 1; margin-left: -18px; }" +          // Qt's own indent is 40 px: too wide here
           "li { margin-bottom: 3px; line-height: 26px; }" +
           "strong { font-weight: 650; }" +
           "code { font-family: monospace; font-size: 13px; background-color: " + well + "; }" +
           // only a code block inside a list or a quote is still here (the others are boxes of their own, F297)
           "pre { font-family: monospace; font-size: 13px; background-color: " + well + "; white-space: pre-wrap; " +
           "margin-top: 4px; margin-bottom: 12px; padding: 10px; }" + codeColours() +
           // a real table: Qt draws its lines on every side of every cell (border="1"), so they are faint; the
           // column names small and grey, like the web reader's table head
           "table { border-collapse: collapse; border-color: #262c31; margin-bottom: 12px; }" +
           "th { color: " + ink2 + "; font-size: 12.5px; font-weight: 600; text-align: left; }" +
           "td { vertical-align: top; }" +
           "blockquote { margin-left: 10px; color: " + ink2 + "; }" +
           "a { color: " + accent + "; }"
  }

  // ---------- code (F297) ----------
  // a code box's style sheet: no margins (the box gives the room), lines kept as written (never wrapped)
  function codeCss() {
    return "pre { font-family: monospace; font-size: 13px; margin: 0px; white-space: pre; line-height: 19px; }" +
           codeColours()
  }
  // the code's colours, one per class reader_qt.highlight gives (KINDS); soft, so the dark page stays calm
  function codeColours() {
    return "span.k { color: #c3a6ff; }" +                         // keywords: def, return, import …
           "span.s { color: #a8d98a; }" +                         // strings
           "span.n { color: #ffb86b; }" +                         // numbers
           "span.c { color: #6f7d87; font-style: italic; }" +     // comments
           "span.f { color: " + accent + "; }" +                  // the names of functions and classes
           "span.b { color: #7fd6c2; }" +                         // built-ins: print, len, True …
           "span.d { color: #f5c66b; }"                           // decorators: @property …
  }
  // a block's HTML with a style sheet, as one Qt rich-text document
  function rich(style, body) {
    return "<html><head><style>" + style + "</style></head><body>" + body + "</body></html>"
  }
}
