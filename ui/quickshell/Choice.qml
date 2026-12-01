// Ported from Auren (MIT License, Copyright (c) 2026 Auren contributors; full text in ui/quickshell/LICENSE-AUREN).
import QtQuick
import qs.Commons
import qs.Ui

// A setting picked from a few choices, as in Omarchy's settings panels: a small-caps title, then the
// choices as buttons that wrap, the chosen one filled. Also a plain row of action buttons (no value).
//   options: [{ value, label, icon?, tip?, enabled?, on? (shown as chosen: a switch that's on) }]
// columns: N makes the buttons wide rectangles, N to a row, each as wide as its share of the row (the panel's
// footer, 2026-12-01: the icon and its name side by side, big enough to tell apart without hovering).
Column {
  id: choice

  property string title: ""
  property var options: []
  property string value: ""
  property int cursorIndex: -1
  property color foreground: Color.foreground
  property string fontFamily: Style.font.family
  property int columns: 0

  signal picked(string value, int index)
  signal hoveredIndex(int index)

  spacing: Style.space(8)
  opacity: enabled ? 1 : 0.5

  PanelSectionHeader {
    visible: choice.title !== ""
    text: (choice.cursorIndex >= 0 ? "› " : "") + choice.title
    foreground: choice.foreground
    fontFamily: choice.fontFamily
  }

  Flow {
    width: parent.width
    spacing: Style.space(6)
    Repeater {
      model: choice.options
      Button {
        required property var modelData
        required property int index
        // columns: an equal share of the row; otherwise as wide as its words
        width: choice.columns > 0 ? Math.floor((choice.width - (choice.columns - 1) * Style.space(6)) / choice.columns)
                                  : implicitWidth
        text: modelData.label || ""
        iconText: modelData.icon || ""
        tooltipText: modelData.tip || ""
        fontSize: Style.font.bodySmall
        iconSize: Style.font.body
        verticalPadding: choice.columns > 0 ? Style.space(10) : Style.spacing.controlPaddingY  // taller: easy to hit
        foreground: choice.foreground
        fontFamily: choice.fontFamily
        bordered: true
        enabled: modelData.enabled !== false
        opacity: enabled ? 1 : 0.5
        selected: modelData.on === true || (choice.value !== "" && String(modelData.value) === choice.value)
        hasCursor: choice.cursorIndex === index
        onClicked: choice.picked(String(modelData.value), index)
        onHovered: function(h) { if (h) choice.hoveredIndex(index) }
      }
    }
  }
}
