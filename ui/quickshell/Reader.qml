// Reader (D229, trial): the answer reader drawn by Quickshell instead of a Chrome window (the web reader, D214, stays;
// the setting ui.reader picks which one opens). Created by shell.qml next to the hover bot.
//
// A layer surface on the Overlay layer, like the bot: drawn above every window, fullscreen ones too, and it takes the
// pointer without needing focus (F295 can't happen here). It opens when Jarvis sends "reader_show" (a full worked
// answer, "show the answer", Super+Shift+R, `ctl reader`), beside the bot on the side with more room, and moves when
// the bot moves (a binding: no polling, no window rules). A resize never moves it, like the web reader (D217).
//
// The answer comes from Jarvis as blocks of Qt rich text (reader_page: ipc/reader_qt.py) with each formula as an SVG
// picture made for this text's x-height and ink colour. Text blocks are read-only TextEdits (select with the mouse,
// Ctrl+C after a click); each code block is a rounded, padded box of its own with coloured code, and a line too wide
// for it scrolls sideways instead of wrapping (F297: Qt's rich text can't round or pad a block, and wrapped code lost
// its indentation). All of it is inside a Flickable without a scrollbar (the owner, 12-03). ‹ › step through the
// last 20 answers, Copy puts the whole answer (Markdown and LaTeX) on the clipboard, X closes. The bottom-right grip
// resizes it (at least 260 x 180); the size is saved by Jarvis (reader_size, ~/.jarvis/data/reader.json).
import QtQuick
import Quickshell
import Quickshell.Wayland

PanelWindow {
  id: reader

  // ---------- given by shell.qml ----------
  required property var link                      // JarvisLink: reader_show, reader_page, reader_size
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
  function load(at) {
    // ask Jarvis for answer `at` as Qt rich text, its formulas sized for this text and no wider than the page
    index = Math.max(0, at)
    link.request("reader_page", { index: index, ex: metrics.xHeight, ascent: metrics.ascent, ink: String(ink),
                                  width: textWidth - 4 },
                 function (ok, result) {
      if (!ok || !result) return
      var first = page.count === 0 && result.size
      page = result
      index = result.index || 0
      flick.jump(0)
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
  function show() {
    // a new answer or "show the answer": the newest, beside the bot
    var wasOpen = open
    open = true
    if (!wasOpen) place()
    load(0)
  }
  Connections {
    target: reader.link
    function onReaderShow() { reader.show() }
  }

  function when(seconds) {
    // Unix seconds -> "14:05" today, else "3 Dec 14:05" (like the web reader)
    if (!seconds) return ""
    var date = new Date(seconds * 1000), now = new Date()
    var clock = Qt.formatTime(date, "HH:mm")
    return date.toDateString() === now.toDateString() ? clock : Qt.formatDate(date, "d MMM") + " " + clock
  }

  FontMetrics { id: metrics; font.pixelSize: 15 }   // the answer's text (the TextEdits below use the same size)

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
        Knob { label: "✕"; onClicked: reader.open = false }
      }
    }

    // the answer: real text (select with the mouse), scrolling inside, no scrollbar
    Flickable {
      id: flick
      // a small reader (under 340 px, like the web reader's D216 rule) keeps more room for the text
      anchors { left: parent.left; right: parent.right; top: header.bottom; bottom: parent.bottom
                leftMargin: reader.small ? 13 : 20; rightMargin: reader.small ? 10 : 16; topMargin: 12; bottomMargin: 14 }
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
      readonly property real lowest: Math.max(0, contentHeight - height)
      function scrollTo(y) { target = Math.max(0, Math.min(lowest, y)) }
      function jump(y) { scrollTo(y); contentY = target }                   // a new page starts at once
      onLowestChanged: if (target > lowest) scrollTo(target)                // the reader got taller

      WheelHandler {                       // two fingers on the touchpad
        id: touchWheel
        acceptedDevices: PointerDevice.TouchPad
        target: null
        readonly property real gain: 7     // page px per finger px, the same at any speed (3 was "too slow")
        onWheel: event => {
          flick.scrollTo(flick.target - event.pixelDelta.y * gain)
          event.accepted = true
        }
      }

      WheelHandler {                       // a mouse wheel
        id: mouseWheel
        acceptedDevices: PointerDevice.Mouse
        target: null
        readonly property real step: 120   // px a wheel click (Qt's own was about half: "too slow")
        onWheel: event => {
          flick.scrollTo(flick.target - event.angleDelta.y / 120 * step)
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
          text: reader.link.alive ? "Ask Jarvis to explain something, and the full answer shows here."
                                  : "Jarvis isn't running."
        }

        Repeater {
          model: reader.page.blocks || []
          delegate: Item {
            id: block
            required property var modelData
            readonly property bool isCode: modelData.kind === "code"
            width: answer.width
            height: isCode ? box.height + 16 : prose.implicitHeight   // a code box: 4 px above, 12 below

            // text: Qt rich text with the page's style sheet
            TextEdit {
              id: prose
              visible: !block.isCode
              width: parent.width
              readOnly: true
              selectByMouse: true
              textFormat: TextEdit.RichText
              wrapMode: TextEdit.Wrap
              color: reader.ink
              selectionColor: reader.selection
              selectedTextColor: reader.ink
              font.pixelSize: 15
              text: block.isCode ? "" : reader.rich(reader.css(), block.modelData.html)
            }

            // code (F297): a rounded box with room around the code; lines never wrap, a wide one scrolls sideways
            Rectangle {
              id: box
              readonly property int pad: 12
              visible: block.isCode
              y: 4
              width: parent.width
              height: block.isCode ? codeText.implicitHeight + 2 * pad : 0
              radius: 12
              color: reader.well
              border.color: reader.line
              border.width: 1

              Flickable {
                id: sideways
                anchors { fill: parent; margins: box.pad }
                clip: true
                contentWidth: codeText.implicitWidth
                contentHeight: height
                interactive: false               // the WheelHandler below moves it; a drag selects text
                boundsBehavior: Flickable.StopAtBounds
                readonly property real widest: Math.max(0, contentWidth - width)
                function scrollTo(x) { contentX = Math.max(0, Math.min(widest, x)) }
                onWidestChanged: scrollTo(contentX)   // the reader got wider: never past the end
                Behavior on contentX { NumberAnimation { duration: 90 } }   // smooths the touchpad's steps

                TextEdit {
                  id: codeText
                  readOnly: true
                  selectByMouse: true
                  textFormat: TextEdit.RichText
                  wrapMode: TextEdit.NoWrap
                  color: reader.ink
                  selectionColor: reader.selection
                  selectedTextColor: reader.ink
                  font.family: "monospace"
                  font.pixelSize: 13
                  text: block.isCode ? reader.rich(reader.codeCss(), block.modelData.html) : ""
                }
              }

              // sideways moves scroll the code, and the up-down part of the same move still scrolls the page. Only
              // moves with a sideways part come here (orientation), so plain up-down scrolling is the page's as before
              WheelHandler {
                orientation: Qt.Horizontal
                acceptedDevices: PointerDevice.TouchPad | PointerDevice.Mouse
                target: null
                enabled: sideways.widest > 0
                onWheel: event => {
                  var touch = event.pixelDelta.x !== 0 || event.pixelDelta.y !== 0   // a touchpad gives px
                  var dx = touch ? event.pixelDelta.x * touchWheel.gain : event.angleDelta.x / 120 * mouseWheel.step
                  var dy = touch ? event.pixelDelta.y * touchWheel.gain : event.angleDelta.y / 120 * mouseWheel.step
                  sideways.scrollTo(sideways.contentX - dx)
                  if (dy !== 0) flick.scrollTo(flick.target - dy)
                  event.accepted = true
                }
              }
            }
          }
        }
      }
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
          reader.load(reader.index)   // formulas wider than the new width are scaled to fit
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
