import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Listening page (Panel.qml): push-to-talk or hands-free, whether your voice is enrolled
// (only an enrolled voice may act hands-free; enrolling opens a terminal), how long Jarvis keeps
// listening for a follow-up, and the speech engine.
// Rows for the keyboard (Panel.qml pageRows): 0 mode, 1 enrol, 2 follow-up seconds, 3 engine.
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)
  enabled: p.alive
  opacity: enabled ? 1 : 0.5

  Text { text: "LISTENING"; color: p.fg; font.family: p.font; font.pixelSize: Style.font.subtitle; font.bold: true }

  Choice {
    width: parent.width
    title: "HOW YOU TALK TO IT"
    options: p.listenModes
    value: p.jarvis.handsFree ? "hf" : "ptt"
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(0) ? p.cursorCol : -1
    onPicked: function(v) { p.jarvis.send("handsfree", { on: v === "hf" }) }
    onHoveredIndex: function(i) { p.hover(0, i) }
  }
  Text {
    width: parent.width
    text: p.jarvis.handsFree ? "Hands-free is on: the microphone stays open for \"Jarvis\" (the light on the character's ear)."
                             : "Super+Z talks, Super+Z again sends. Say \"hands free\" to switch."
    color: p.dim
    font.family: p.font
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }

  Choice {
    width: parent.width
    title: "YOUR VOICE"
    options: [{ value: "enrol", label: p.jarvis.enrolled ? "Enrol again" : "Enrol my voice", icon: "󰍬",
                tip: "Read six sentences in a terminal (python run.py enrol)" }]
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(1) ? 0 : -1
    onPicked: p.enrol()
    onHoveredIndex: function(i) { p.hover(1, i) }
  }
  Text {
    width: parent.width
    text: p.jarvis.enrolled ? "Enrolled: hands-free commands in a voice that isn't yours are answered but never act."
                            : "Not enrolled: hands-free accepts any voice."
    color: p.dim
    font.family: p.font
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }

  Choice {
    width: parent.width
    title: "FOLLOW-UP WITHOUT \"JARVIS\""
    options: p.followChoices
    value: String(p.conf("handsfree.follow_up_s", 6))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(2) ? p.cursorCol : -1
    onPicked: function(v) { p.set("handsfree.follow_up_s", Number(v)) }
    onHoveredIndex: function(i) { p.hover(2, i) }
  }
  Choice {
    width: parent.width
    title: "SPEECH ENGINE"
    options: p.engines
    value: String(p.conf("stt.engine", "auto"))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(3) ? p.cursorCol : -1
    onPicked: function(v) { p.set("stt.engine", v) }
    onHoveredIndex: function(i) { p.hover(3, i) }
  }
}
