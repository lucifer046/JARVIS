import QtQuick
import qs.Commons
import qs.Ui

// The Home page's Today block (D202): today's work against the limit and study against the goal (with a tick
// where you should be by now), the focus session, what Jarvis held for you, the next deadline and the coding
// agents. Laid out as aligned "label  value" rows in the bar's font, like a status screen. Everything comes from
// the panel's `glance` (the daemon's `panel` command, asked every 10 s while the panel is open); missing parts
// are left out. Rows for the keyboard (Panel.qml pageRows): `focusRow` (start / stop focus) and, while something
// is held, `heldRow` (say it now).
Column {
  id: card
  property var p                         // the panel (Panel.qml)
  property int focusRow: 1
  property int heldRow: 2
  readonly property var t: p.glance || ({})
  readonly property var d: t.day || ({})
  readonly property var goal: t.study || null
  readonly property real labelWidth: Style.space(52)
  spacing: Style.space(7)

  PanelSectionHeader { text: "TODAY"; foreground: p.fg; fontFamily: p.font }

  // ---- one bar: label · track (fill, optional tick) · numbers on the right
  component Meter: Item {
    id: meter
    property string label: ""
    property real value: 0               // seconds done
    property real total: 0               // seconds of the limit or the goal (0 = no bar)
    property real tick: -1               // seconds where you should be by now (-1 = none)
    property string numbers: ""          // on the right ("right" is an Item's anchor line: taken)
    property color fill: p.fg
    width: card.width
    implicitHeight: Math.max(name.implicitHeight, numbersText.implicitHeight)
    Text { id: name; text: meter.label; width: card.labelWidth; color: p.dim; font.family: p.font
           font.pixelSize: Style.font.caption; anchors.verticalCenter: parent.verticalCenter }
    Rectangle {
      id: track
      anchors.left: name.right
      anchors.right: numbersText.left
      anchors.rightMargin: Style.space(10)
      anchors.verticalCenter: parent.verticalCenter
      height: Style.space(6)
      radius: height / 2
      color: Qt.rgba(p.fg.r, p.fg.g, p.fg.b, 0.12)
      visible: meter.total > 0
      Rectangle {
        width: parent.width * Math.min(1, meter.value / Math.max(1, meter.total))
        height: parent.height
        radius: parent.radius
        color: meter.fill
        Behavior on width { enabled: !p.reducedMotion; NumberAnimation { duration: 400; easing.type: Easing.OutCubic } }
      }
      Rectangle {   // where you should be by now
        visible: meter.tick >= 0 && meter.total > 0
        x: parent.width * Math.min(1, meter.tick / Math.max(1, meter.total)) - width / 2
        width: Style.space(2)
        height: parent.height + Style.space(6)
        anchors.verticalCenter: parent.verticalCenter
        color: Color.accent
      }
    }
    Text { id: numbersText; anchors.right: parent.right; anchors.verticalCenter: parent.verticalCenter
           text: meter.numbers; color: p.fg; font.family: p.font; font.pixelSize: Style.font.caption }
  }

  // ---- one plain row: label · text · an optional button on the right
  component Line: Item {
    id: line
    property string label: ""
    property string value: ""
    property color valueColor: p.fg
    property bool strong: false          // important now (focus running, something held): bold, not a colour
    property string action: ""           // the button's words ("" = none)
    property string actionIcon: ""
    property string actionTip: ""
    property bool cursor: false
    signal acted()
    signal hoveredIn()
    width: card.width
    implicitHeight: Math.max(lineText.implicitHeight, lineButton.visible ? lineButton.implicitHeight : 0)
    Text { id: lineName; text: line.label; width: card.labelWidth; color: p.dim; font.family: p.font
           font.pixelSize: Style.font.caption; anchors.verticalCenter: parent.verticalCenter }
    Text {
      id: lineText
      anchors.left: lineName.right
      anchors.right: lineButton.visible ? lineButton.left : parent.right
      anchors.rightMargin: Style.space(8)
      anchors.verticalCenter: parent.verticalCenter
      text: line.value
      textFormat: Text.PlainText         // a deadline is your own words, an agent's folder a name: never markup
      color: line.valueColor
      font.family: p.font
      font.pixelSize: Style.font.caption
      font.bold: line.strong
      elide: Text.ElideRight
    }
    Button {
      id: lineButton
      visible: line.action !== ""
      anchors.right: parent.right
      anchors.verticalCenter: parent.verticalCenter
      text: line.action
      iconText: line.actionIcon
      tooltipText: line.actionTip
      fontSize: Style.font.caption
      iconSize: Style.font.bodySmall
      verticalPadding: Style.space(3)
      foreground: p.fg
      fontFamily: p.font
      bordered: true
      hasCursor: line.cursor
      onClicked: line.acted()
      onHovered: function(h) { if (h) line.hoveredIn() }
    }
  }

  Meter {
    label: "work"
    value: d.work_s || 0
    total: d.on ? (d.limit_s || 0) : 0
    fill: d.reached ? Color.accent : p.fg
    numbers: !d.enabled ? p.hm(d.work_s || 0) + " · no limit" : !d.on ? p.hm(d.work_s || 0) + " · off today"
           : d.reached ? p.hm(d.work_s) + " · time is up" : p.hm(d.work_s || 0) + " / " + p.hm(d.limit_s || 0)
  }
  Meter {
    label: "study"
    value: d.study_s || 0
    total: goal ? goal.goal_s : 0
    tick: goal ? goal.expected_s : -1
    numbers: !goal ? p.hm(d.study_s || 0) + " · no goal"
           : (d.study_s || 0) >= goal.goal_s ? p.hm(d.study_s) + " · goal met"
           : p.hm(d.study_s || 0) + " / " + p.hm(goal.goal_s) + (goal.behind_s >= 900 ? "  behind " + p.hm(goal.behind_s) : "")
  }
  Line {
    label: "focus"
    value: p.focusLeft > 0 ? p.hm(p.focusLeft) + " left · until " + Qt.formatTime(new Date(t.focus_until * 1000), "HH:mm") : "—"
    valueColor: p.focusLeft > 0 ? p.fg : p.dim
    strong: p.focusLeft > 0
    action: p.focusLeft > 0 ? "Stop" : "Focus " + p.focusMinutes + "m"
    actionIcon: p.focusLeft > 0 ? "󰓛" : "󰔛"
    actionTip: p.focusLeft > 0 ? "End the focus session (f)" : "Start a focus session: do-not-disturb on, the rest held (f)"
    cursor: p.has(card.focusRow)
    enabled: p.alive
    onActed: p.toggleFocus()
    onHoveredIn: p.hover(card.focusRow)
  }
  Line {
    visible: (t.held || 0) > 0
    label: "held"
    value: t.held === 1 ? "1 thing waiting for you" : (t.held || 0) + " things waiting for you"
    strong: true
    action: "Say them"
    actionIcon: "󰔊"
    actionTip: "Say now what was held during a call or while you were away (m)"
    cursor: p.has(card.heldRow)
    onActed: p.sayHeld()
    onHoveredIn: p.hover(card.heldRow)
  }
  Line {
    visible: !!t.next
    label: "next"
    value: t.next ? t.next.text + " · " + Qt.formatDate(new Date(t.next.at * 1000), "ddd d MMM") : ""
  }

  // ---- the coding agents: a dot, the name, what it is doing
  Column {
    width: parent.width
    spacing: Style.space(5)
    visible: (t.agents || []).length > 0
    PanelSectionHeader { text: "AGENTS"; foreground: p.fg; fontFamily: p.font }
    Repeater {
      model: t.agents || []
      Item {
        id: agentRow
        required property var modelData
        width: card.width
        implicitHeight: agentName.implicitHeight
        readonly property bool waiting: modelData.status === "blocked"
        readonly property bool working: modelData.status === "working"
        Rectangle {
          id: dot
          width: Style.space(7); height: width; radius: width / 2
          anchors.verticalCenter: parent.verticalCenter
          color: agentRow.waiting ? Color.accent : agentRow.working ? p.fg : "transparent"
          border.width: 1
          border.color: agentRow.waiting ? Color.accent : p.fg
          opacity: agentRow.working || agentRow.waiting ? 1 : 0.5
          // a waiting agent pulses gently (never with reduced motion); an animation has no `parent`: agentRow
          SequentialAnimation on opacity {
            running: agentRow.waiting && !p.reducedMotion && p.opened
            loops: Animation.Infinite
            NumberAnimation { to: 0.35; duration: 700 }
            NumberAnimation { to: 1; duration: 700 }
          }
        }
        Text {
          id: agentName
          anchors.left: dot.right
          anchors.leftMargin: Style.space(8)
          anchors.right: agentState.left
          anchors.rightMargin: Style.space(8)
          text: modelData.label
          textFormat: Text.PlainText
          color: p.fg
          font.family: p.font
          font.pixelSize: Style.font.caption
          elide: Text.ElideRight
        }
        Text {
          id: agentState
          anchors.right: parent.right
          text: agentRow.waiting ? (modelData.trust ? "trust its folder?" : "waiting for you")
                : agentRow.working ? "working" : modelData.status
          color: agentRow.waiting ? p.fg : p.dim
          font.family: p.font
          font.pixelSize: Style.font.caption
          font.bold: agentRow.waiting      // the accent marks state (the dot); words stay readable in any theme
        }
      }
    }
  }
}
