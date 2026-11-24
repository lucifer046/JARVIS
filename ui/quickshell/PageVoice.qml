import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Voice page (Panel.qml): pick one of the 10 voices (it says a sample), hear the current
// one again, and speed. The same settings as the web UI's Settings page (voice.*). The quality choice went with
// Supertonic (D178: Phonon has one quality).
// Rows for the keyboard (Panel.qml pageRows): 0 voices, 1 hear it, 2 speed slider.
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)
  enabled: p.alive
  opacity: enabled ? 1 : 0.5

  Text { text: "VOICE"; color: p.fg; font.family: p.font; font.pixelSize: Style.font.subtitle; font.bold: true }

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
  Text {
    width: parent.width
    text: p.jarvis.muted ? "Text only is on (Home page): answers show in the bubble without a voice." : ""
    visible: text !== ""
    color: p.dim
    font.family: p.font
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }
}
