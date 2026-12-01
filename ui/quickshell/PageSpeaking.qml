import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Speaking up page (D202): whether Jarvis speaks up by itself, each kind it may bring up (the
// v1.35 and v1.36 kinds in the same groups as the phone's Settings → Speaking up; a lit button is on) and the
// daily study goal behind the study push (D200). The kinds can't be changed while Speaking up is off.
// Rows for the keyboard (Panel.qml pageRows): 0 on / off, one row per group, then the study goal.
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)
  enabled: p.alive
  opacity: enabled ? 1 : 0.5
  readonly property bool on: p.conf("routines.proactive", false) === true

  Choice {
    width: parent.width
    title: "SPEAK UP BY ITSELF"
    options: [{ value: "on", label: "On", icon: "󰍡", tip: "At most one thing every 15 minutes; held during calls" },
              { value: "off", label: "Off", icon: "󰍢", tip: "Only when you ask" }]
    value: page.on ? "on" : "off"
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(0) ? p.cursorCol : -1
    onPicked: function(v) { p.set("routines.proactive", v === "on") }
    onHoveredIndex: function(i) { p.hover(0, i) }
  }

  Repeater {
    model: p.speakingGroups
    Choice {
      required property var modelData
      required property int index
      width: page.width
      title: modelData.title
      enabled: page.on
      options: modelData.kinds.map(k => ({ value: k.kind, label: k.label, tip: k.tip || "", on: p.kindOn(k.kind) }))
      foreground: p.fg; fontFamily: p.font
      cursorIndex: p.has(index + 1) ? p.cursorCol : -1
      onPicked: function(v) { p.toggleKind(v) }
      onHoveredIndex: function(i) { p.hover(index + 1, i) }
    }
  }

  Choice {
    width: parent.width
    title: "STUDY GOAL A DAY"
    options: p.goalPresets.map(m => ({ value: String(m), label: m === 0 ? "None" : p.hm(m * 60),
                                       tip: m === 0 ? "No goal, no study push" : "Pushed when you fall behind" }))
    value: String(p.conf("worktime.study_goal_minutes", 120))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(p.speakingGroups.length + 1) ? p.cursorCol : -1
    onPicked: function(v) { p.set("worktime.study_goal_minutes", Number(v)) }
    onHoveredIndex: function(i) { p.hover(p.speakingGroups.length + 1, i) }
  }
  Text {
    width: parent.width
    text: "Done by " + p.conf("worktime.study_by", "22:00") + ", a push every " + p.conf("worktime.study_push_minutes", 30)
          + " minutes while you are behind. Times, meal hours and the rest: Settings → Day in the web UI."
    color: p.dim
    font.family: p.font
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }
}
