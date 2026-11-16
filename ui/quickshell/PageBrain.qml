import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Brain page (Panel.qml): Claude's model, effort and manner, whether a picture of your
// window may go to Claude, the safety level (changed only by you; "Free" asks first), which brains can
// answer right now, and today's numbers.
// Rows for the keyboard (Panel.qml pageRows): 0 model, 1 effort, 2 manner, 3 window pictures, 4 safety.
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)
  enabled: p.alive
  opacity: enabled ? 1 : 0.5

  Text { text: "BRAIN"; color: p.fg; font.family: p.font; font.pixelSize: Style.font.subtitle; font.bold: true }

  Choice {
    width: parent.width
    title: "MODEL"
    options: p.models
    value: String(p.conf("brain.model", "haiku"))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(0) ? p.cursorCol : -1
    onPicked: function(v) { p.set("brain.model", v) }
    onHoveredIndex: function(i) { p.hover(0, i) }
  }
  Choice {
    width: parent.width
    title: "EFFORT"
    options: p.efforts
    value: String(p.conf("brain.effort", "low"))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(1) ? p.cursorCol : -1
    onPicked: function(v) { p.set("brain.effort", v) }
    onHoveredIndex: function(i) { p.hover(1, i) }
  }
  Choice {
    width: parent.width
    title: "MANNER"
    options: p.manners
    value: String(p.conf("brain.persona", "jarvis"))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(2) ? p.cursorCol : -1
    onPicked: function(v) { p.set("brain.persona", v) }
    onHoveredIndex: function(i) { p.hover(2, i) }
  }
  Choice {
    width: parent.width
    title: "PICTURE OF YOUR WINDOW TO CLAUDE"
    options: p.pictures
    value: String(p.conf("privacy.screen_to_cloud", "ask"))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(3) ? p.cursorCol : -1
    onPicked: function(v) { p.set("privacy.screen_to_cloud", v) }
    onHoveredIndex: function(i) { p.hover(3, i) }
  }
  Choice {
    width: parent.width
    title: "SAFETY LEVEL"
    options: p.safeties
    value: p.jarvis.safetyLevel
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(4) ? p.cursorCol : -1
    onPicked: function(v) { p.jarvis.send("level", { level: v }) }
    onHoveredIndex: function(i) { p.hover(4, i) }
  }

  PanelSectionHeader { text: "WHO CAN ANSWER NOW"; foreground: p.fg; fontFamily: p.font }
  Repeater {
    model: p.brains
    Text {
      required property var modelData
      width: page.width
      text: (modelData.ok ? "● " : "○ ") + modelData.label + (modelData.ok ? "" : ": " + modelData.why)
      textFormat: Text.PlainText
      color: modelData.ok ? p.fg : p.dim
      font.family: p.font
      font.pixelSize: Style.font.bodySmall
      elide: Text.ElideRight
    }
  }

  PanelSectionHeader { text: "TODAY"; foreground: p.fg; fontFamily: p.font }
  Text {
    width: parent.width
    text: {
      var t = p.today
      if (!t || t.requests === 0) return "No requests yet today"
      var who = Object.keys(t.brains).sort((a, b) => t.brains[b] - t.brains[a]).map(k => t.brains[k] + " " + k).join(", ")
      return t.requests + (t.requests === 1 ? " request" : " requests") + " · " + t.actions + " actions"
             + (t.first_words_ms ? " · first words in " + (t.first_words_ms / 1000).toFixed(1) + " s" : "") + "\n" + who
    }
    textFormat: Text.PlainText
    color: p.fg
    font.family: p.font
    font.pixelSize: Style.font.bodySmall
    wrapMode: Text.Wrap
  }
}
