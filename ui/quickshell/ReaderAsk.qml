// ReaderAsk (D234, D235): the follow-up box at the bottom of the answer reader (Reader.qml), like the message box on
// Claude's or ChatGPT's site. Type a question about the answer above; Enter sends it, Shift+Enter starts a new line,
// Esc clears the box (and, when it is empty, lets go of the keys). The box grows to four lines, then scrolls. While
// Jarvis is answering, the round button stops it instead of sending.
//
// The mic (D235): tap it and speak; your words appear in the box as you talk (Jarvis's live "partial" captions, after
// anything you had typed). It stops when you tap it again or pause for a moment (ipc reader_listen; the speech engines
// are Super+Z's). Then the words wait in the box for you to check and press Enter, or, with "send when I stop
// talking" on (ui.reader_voice_send; right-click the mic to switch it), they are sent at once. Esc while listening
// drops them.
// The reader takes the keyboard only when you click in it (WlrKeyboardFocus.OnDemand), so opening it never does.
import QtQuick

Item {
  id: ask

  required property var view                      // the Reader: colours, link, busy, page, sendFollowUp(), …
  property alias text: field.text
  readonly property int most: 80                  // the box grows to 4 lines of 20 px, then scrolls
  readonly property color red: "#ff6b6b"          // the mic while it listens
  property bool listening: false
  property bool voiceSend: false                  // ui.reader_voice_send, as Jarvis last said it
  property string typed: ""                       // what was in the box when the mic opened: the words go after it
  property string note: ""                        // a short line above the box ("I didn't catch that" …)
  height: box.height

  // ---------- the mic (D235) ----------
  function joined(words) { return typed === "" ? words : words === "" ? typed : typed + " " + words }
  function toggleMic() {
    if (listening) { view.link.send("reader_listen", { op: "stop" }); return }
    if (view.busy || !view.page.name) return     // one thing at a time: the open mic would stop the reply
    typed = field.text.trim()
    view.link.request("reader_listen", { op: "start" }, function (ok, result) {
      if (!ok) { say(String(result)); return }
      voiceSend = !!result.send
      listening = true
    })
  }
  function cancelMic() { if (listening) view.link.send("reader_listen", { op: "cancel" }) }   // also on closing
  function toggleSend() {                         // right-click: send by itself when you stop, or wait for Enter
    voiceSend = !voiceSend
    view.link.set("ui.reader_voice_send", voiceSend)
    say(voiceSend ? "Spoken questions send when you stop" : "Spoken questions wait for Enter")
  }
  function say(line) { note = line; noteTimer.restart() }
  Timer { id: noteTimer; interval: 2500; onTriggered: ask.note = "" }

  Connections {
    target: ask.view.link
    function onPartialChanged() {                 // the live words, while the reader's mic is the one open
      if (ask.listening && ask.view.link.partial !== "") ask.text = ask.joined(ask.view.link.partial)
    }
    function onReaderListen(e) {
      if (e.phase === "listening") { ask.voiceSend = !!e.send; ask.listening = true; return }
      if (!ask.listening) return                  // the end of a mic this box didn't open
      ask.listening = false
      if (e.phase === "done") {
        ask.text = ask.joined(e.text)
        field.cursorPosition = field.length
        field.forceActiveFocus()
        if (e.send) ask.view.sendFollowUp()
      } else {
        ask.text = ask.typed                      // cancelled or failed: back to what you had typed
        if (e.phase === "failed") ask.say(e.error.charAt(0).toUpperCase() + e.error.slice(1) + ".")
      }
    }
  }

  Text {                                          // the note, just above the box on the right
    anchors { right: parent.right; rightMargin: 12; bottom: box.top; bottomMargin: 4 }
    visible: ask.note !== ""
    text: ask.note
    color: ask.view.ink2
    font.pixelSize: 12
  }

  Rectangle {
    id: box
    width: parent.width
    height: Math.max(40, Math.min(field.contentHeight, ask.most) + 20)
    radius: 20
    color: ask.view.bar
    border.width: 1
    // the accent while typing, red while the mic listens
    border.color: ask.listening ? Qt.rgba(1, 107 / 255, 107 / 255, 0.6)
                : field.activeFocus ? Qt.rgba(79 / 255, 216 / 255, 1, 0.45) : ask.view.line

    MouseArea {                                   // a click anywhere in the box puts the cursor in it
      anchors.fill: parent
      cursorShape: Qt.IBeamCursor
      onClicked: field.forceActiveFocus()
    }

    // the typed question, scrolling inside the box once it is taller than four lines
    Flickable {
      id: scroller
      anchors { left: parent.left; right: mic.left; top: parent.top; bottom: parent.bottom
                leftMargin: 16; rightMargin: 6; topMargin: 10; bottomMargin: 10 }
      clip: true
      contentWidth: width
      contentHeight: field.contentHeight
      interactive: false                          // a drag selects text; the wheel below scrolls
      boundsBehavior: Flickable.StopAtBounds
      function keep(r) {                          // the cursor always in sight while typing
        if (r.y < contentY) contentY = r.y
        else if (r.y + r.height > contentY + height) contentY = r.y + r.height - height
      }

      TextEdit {
        id: field
        width: scroller.width
        wrapMode: TextEdit.Wrap
        textFormat: TextEdit.PlainText             // what you type is never read as rich text
        readOnly: ask.listening                    // the mic is writing here
        selectByMouse: true
        color: ask.view.ink
        selectionColor: ask.view.selection
        selectedTextColor: ask.view.ink
        font.pixelSize: 14
        onCursorRectangleChanged: scroller.keep(cursorRectangle)
        onContentHeightChanged: if (ask.listening) scroller.contentY = Math.max(0, contentHeight - scroller.height)
        Keys.onPressed: event => {
          if (event.key === Qt.Key_Escape && ask.listening) {
            ask.cancelMic()                         // drop what was said
            event.accepted = true
          } else if ((event.key === Qt.Key_Return || event.key === Qt.Key_Enter)
                     && !(event.modifiers & Qt.ShiftModifier)) {
            if (!ask.listening) ask.view.sendFollowUp()   // Enter sends (nothing while Jarvis is still answering)
            event.accepted = true
          } else if (event.key === Qt.Key_Escape) {
            if (field.text !== "") field.text = ""
            else field.focus = false
            event.accepted = true
          }
        }
      }

      WheelHandler {                              // a long question scrolls inside the box, not the page
        target: null
        enabled: field.contentHeight > scroller.height
        onWheel: event => {
          var dy = event.pixelDelta.y !== 0 ? event.pixelDelta.y * 2 : event.angleDelta.y / 120 * 40
          scroller.contentY = Math.max(0, Math.min(field.contentHeight - scroller.height, scroller.contentY - dy))
          event.accepted = true
        }
      }
    }

    Text {                                        // the hint, while the box is empty
      anchors { left: scroller.left; top: scroller.top }
      visible: field.text === "" && field.preeditText === ""
      text: ask.listening ? (ask.voiceSend ? "Listening… it sends when you stop" : "Listening… tap the mic when done")
                          : ask.view.busy ? ask.view.link.named("Jarvis is answering…") : "Ask a follow-up…"
      color: ask.listening ? ask.red : ask.view.ink2
      font.pixelSize: 14
    }

    // the mic: tap to speak, tap again to stop; red and breathing while it listens; right-click: send by itself or not
    Rectangle {
      id: mic
      anchors { right: button.left; rightMargin: 4; bottom: parent.bottom; bottomMargin: 5 }
      width: 30
      height: 30
      radius: 15
      color: ask.listening ? ask.red : micArea.containsMouse ? Qt.rgba(1, 1, 1, 0.1) : "transparent"
      opacity: ask.view.busy && !ask.listening ? 0.35 : 1
      SequentialAnimation on scale {             // a slow breath while listening, so an open mic is never missed
        running: ask.listening
        loops: Animation.Infinite
        NumberAnimation { to: 1.1; duration: 650; easing.type: Easing.InOutSine }
        NumberAnimation { to: 1.0; duration: 650; easing.type: Easing.InOutSine }
        onRunningChanged: if (!running) mic.scale = 1
      }
      Canvas {                                    // a microphone: the capsule, its holder and the stand
        id: glyph
        anchors.centerIn: parent
        width: 14
        height: 18
        property color ink: ask.listening ? ask.view.knobInk : ask.view.ink2
        onInkChanged: requestPaint()
        onPaint: {
          var c = getContext("2d")
          c.reset()
          c.strokeStyle = String(ink); c.fillStyle = String(ink); c.lineWidth = 1.6; c.lineCap = "round"
          c.beginPath(); c.roundedRect(4, 0.8, 6, 10, 3, 3); c.fill()                 // the capsule
          c.beginPath(); c.arc(7, 7.5, 5.2, 0.15 * Math.PI, 0.85 * Math.PI); c.stroke()   // the holder
          c.beginPath(); c.moveTo(7, 12.8); c.lineTo(7, 16.5); c.stroke()               // the stand
        }
      }
      MouseArea {
        id: micArea
        anchors.fill: parent
        hoverEnabled: true
        acceptedButtons: Qt.LeftButton | Qt.RightButton
        cursorShape: Qt.PointingHandCursor
        onClicked: mouse => mouse.button === Qt.RightButton ? ask.toggleSend() : ask.toggleMic()
      }
    }

    // send (an arrow, bright when there is something to send) or, while Jarvis answers, stop (a square)
    Rectangle {
      id: button
      readonly property bool ready: field.text.trim() !== "" && !ask.listening
      anchors { right: parent.right; rightMargin: 5; bottom: parent.bottom; bottomMargin: 5 }
      width: 30
      height: 30
      radius: 15
      color: ask.view.busy ? ask.view.knob : ready ? ask.view.accent : Qt.rgba(1, 1, 1, 0.1)
      Text {
        anchors.centerIn: parent
        text: ask.view.busy ? "■" : "↑"
        color: ask.view.busy || button.ready ? ask.view.knobInk : ask.view.ink2
        font.pixelSize: ask.view.busy ? 11 : 16
        font.weight: Font.Bold
      }
      MouseArea {
        anchors.fill: parent
        cursorShape: Qt.PointingHandCursor
        onClicked: ask.view.busy ? ask.view.stopFollowUp() : ask.listening ? null : ask.view.sendFollowUp()
      }
    }
  }
}
