import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Voice page (Panel.qml): how Jarvis sounds and how it hears you (D202 joined the old Listening
// page to it). Pick one of the 10 voices (it says a sample), hear it again, speed, quality; then push-to-talk or
// hands-free, enrolling your voice (a terminal), the follow-up without "Jarvis", the speech engine. The same
// settings as the web UI's Settings page (voice.*, handsfree.*, stt.engine).
// Rows for the keyboard (Panel.qml pageRows): 0 voices, 1 hear it, 2 speed, 3 quality, 4 mode, 5 enrol,
// 6 follow-up, 7 engine.
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)
  enabled: p.alive
  opacity: enabled ? 1 : 0.5

  Choice {
    width: parent.width
    title: "VOICE"
    options: p.voices.map(v => ({ value: v, label: v, tip: (v.charAt(0) === "F" ? "Female" : "Male") + ": click to use it and hear it" }))
    value: p.jarvis.voice
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(0) ? p.cursorCol : -1
    onPicked: function(v) { p.set("voice.name", v); p.jarvis.send("audition", { voice: v }) }
    onHoveredIndex: function(i) { p.hover(0, i) }
  }
  Choice {
    width: parent.width
    options: [{ value: "hear", label: "Hear it", icon: "󰐊", tip: "Say a sample in the current voice" }]
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(1) ? 0 : -1
    onPicked: p.jarvis.send("audition", { voice: p.jarvis.voice })
    onHoveredIndex: function(i) { p.hover(1, i) }
  }
  SliderRow {
    id: speedRow
    width: parent.width
    bar: p.bar
    label: "Speed"
    valueText: speedRow.liveValue.toFixed(2) + "×"
    minimum: p.sliders.speed.min; maximum: p.sliders.speed.max; step: p.sliders.speed.step
    value: Number(p.conf("voice.speed", 1))
    foreground: p.fg; fontFamily: p.font
    hasCursor: p.has(2)
    onReleased: function(v) { p.set("voice.speed", Number(p.round(v, 0.05).toFixed(2))) }
    onHovered: p.hover(2)
  }
  Choice {
    width: parent.width
    title: "QUALITY"
    options: p.qualities
    value: String(p.conf("voice.steps", 8))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(3) ? p.cursorCol : -1
    onPicked: function(v) { if (!p.phonon) p.set("voice.steps", Number(v)) }  // D237: Phonon has no quality
    onHoveredIndex: function(i) { p.hover(3, i) }
  }
  Text {
    width: parent.width
    text: p.jarvis.muted ? "Text only is on (Home page): answers show in the bubble without a voice." : ""
    visible: text !== ""
    color: p.dim
    font.family: p.font
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }

  PanelSeparator { foreground: p.fg }

  Choice {
    width: parent.width
    title: "HOW YOU TALK TO IT"
    options: p.listenModes
    value: p.jarvis.handsFree ? "hf" : "ptt"
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(4) ? p.cursorCol : -1
    onPicked: function(v) { p.jarvis.send("handsfree", { on: v === "hf" }) }
    onHoveredIndex: function(i) { p.hover(4, i) }
  }
  Text {
    width: parent.width
    text: p.jarvis.named(p.jarvis.handsFree ? "Hands-free is on: the microphone stays open for \"Jarvis\" (the light on the character's ear)."
                             : "Super+Z talks, Super+Z again sends. Say \"hands free\" to switch.")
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
    cursorIndex: p.has(5) ? 0 : -1
    onPicked: p.enrol()
    onHoveredIndex: function(i) { p.hover(5, i) }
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
    cursorIndex: p.has(6) ? p.cursorCol : -1
    onPicked: function(v) { p.set("handsfree.follow_up_s", Number(v)) }
    onHoveredIndex: function(i) { p.hover(6, i) }
  }
  Choice {
    width: parent.width
    title: "SPEECH ENGINE"
    options: p.engines
    value: String(p.conf("stt.engine", "auto"))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(7) ? p.cursorCol : -1
    onPicked: function(v) { p.set("stt.engine", v) }
    onHoveredIndex: function(i) { p.hover(7, i) }
  }
}
