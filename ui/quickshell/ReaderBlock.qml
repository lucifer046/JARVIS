// ReaderBlock: one block of the answer reader's page (Reader.qml), as reader_page and reader_live give them
// (ipc/reader_qt.py):
//   text  Qt rich text with the page's style sheet: read-only, select with the mouse, Ctrl+C after a click
//   code  a rounded, padded box with coloured code; lines never wrap, a wide one scrolls sideways (F297);
//         a Copy button in its corner copies it (F354)
//   ask   a follow-up question (D234): a bubble on the right, like your own messages on Claude's or ChatGPT's site;
//         plain text only, never rich text, since it is what you typed
// Split out of Reader.qml so the saved thread and the reply still being written are drawn by the same code.
import QtQuick

Item {
  id: block

  required property var modelData                 // {kind, html} or {kind: "ask", text}
  required property var view                      // the Reader: colours, style sheets, scrolling numbers
  required property var pager                     // the page's Flickable: up-down moves over a code box go to it
  readonly property bool isCode: modelData.kind === "code"
  readonly property bool isAsk: modelData.kind === "ask"
  // a code box: 4 px above, 12 below; a question: 18 px above (it starts a new part of the chat), 14 below
  height: isCode ? box.height + 16 : isAsk ? bubble.height + 32 : prose.implicitHeight

  // ---------- text ----------
  TextEdit {
    id: prose
    visible: !block.isCode && !block.isAsk
    width: parent.width
    readOnly: true
    selectByMouse: true
    textFormat: TextEdit.RichText
    wrapMode: TextEdit.Wrap
    color: block.view.ink
    selectionColor: block.view.selection
    selectedTextColor: block.view.ink
    font.pixelSize: 15
    text: block.isCode || block.isAsk ? "" : block.view.rich(block.view.css(), block.modelData.html)
  }

  // ---------- a follow-up question (D234) ----------
  Text {                                          // the question's natural width (its longest line), to size the bubble
    id: natural
    visible: false
    textFormat: Text.PlainText
    font.pixelSize: 15
    text: block.isAsk ? block.modelData.text : ""
  }
  Rectangle {
    id: bubble
    readonly property int padX: 14
    readonly property int padY: 9
    visible: block.isAsk
    anchors.right: parent.right
    y: 18
    width: block.isAsk ? Math.min(parent.width * 0.85, natural.implicitWidth + 2 * padX + 2) : 0
    height: block.isAsk ? asked.implicitHeight + 2 * padY : 0
    radius: 16
    color: block.view.bubble
    TextEdit {
      id: asked
      x: bubble.padX
      y: bubble.padY
      width: bubble.width - 2 * bubble.padX
      readOnly: true
      selectByMouse: true
      textFormat: TextEdit.PlainText
      wrapMode: TextEdit.Wrap
      color: block.view.ink
      selectionColor: block.view.selection
      selectedTextColor: block.view.ink
      font.pixelSize: 15
      text: block.isAsk ? block.modelData.text : ""
    }
  }

  // ---------- code (F297) ----------
  Rectangle {
    id: box
    readonly property int pad: 12
    visible: block.isCode
    y: 4
    width: parent.width
    height: block.isCode ? codeText.implicitHeight + 2 * pad : 0
    radius: 12
    color: block.view.well
    border.color: block.view.line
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
        color: block.view.ink
        selectionColor: block.view.selection
        selectedTextColor: block.view.ink
        font.family: "monospace"
        font.pixelSize: 13
        text: block.isCode ? block.view.rich(block.view.codeCss(), block.modelData.html) : ""
      }
    }

    // sideways moves scroll the code, and the up-down part of the same move still scrolls the page. Only moves with a
    // sideways part come here (orientation), so plain up-down scrolling is the page's as before
    WheelHandler {
      orientation: Qt.Horizontal
      acceptedDevices: PointerDevice.TouchPad | PointerDevice.Mouse
      target: null
      enabled: sideways.widest > 0
      onWheel: event => {
        var touch = event.pixelDelta.x !== 0 || event.pixelDelta.y !== 0   // a touchpad gives px
        var dx = touch ? event.pixelDelta.x * block.view.touchGain : event.angleDelta.x / 120 * block.view.wheelStep
        var dy = touch ? event.pixelDelta.y * block.view.touchGain : event.angleDelta.y / 120 * block.view.wheelStep
        sideways.scrollTo(sideways.contentX - dx)
        if (dy !== 0) block.pager.wheel(dy)
        event.accepted = true
      }
    }

    // F354: a Copy button in the top-right corner; it copies this box's code (selected, copied, then unselected)
    Rectangle {
      id: copyButton
      property bool copied: false
      anchors { top: parent.top; right: parent.right; margins: 6 }
      width: copyLabel.implicitWidth + 16
      height: 22
      radius: 6
      color: copyArea.containsMouse ? block.view.bar : block.view.well
      border.color: block.view.line
      border.width: 1
      opacity: copyArea.containsMouse ? 1 : 0.8
      Text {
        id: copyLabel
        anchors.centerIn: parent
        text: copyButton.copied ? "Copied" : "Copy"
        color: copyArea.containsMouse ? block.view.ink : block.view.ink2
        font.pixelSize: 11
      }
      MouseArea {
        id: copyArea
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: {
          codeText.selectAll()
          codeText.copy()
          codeText.deselect()
          copyButton.copied = true
          copiedTimer.restart()
        }
      }
      Timer { id: copiedTimer; interval: 1500; onTriggered: copyButton.copied = false }
    }
  }
}
