import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Open page (Panel.qml): the full web UI as a Chrome app window at
// http://jarvis.localhost:<port>, logged in (D101), or straight on its History, Memory or Settings page.
// Rows for the keyboard (Panel.qml pageRows): 0 the four buttons.
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)

  Text { text: "OPEN"; color: p.fg; font.family: p.font; font.pixelSize: Style.font.subtitle; font.bold: true }

  Choice {
    width: parent.width
    title: "THE FULL WEB UI"
    options: p.asOptions(p.openActions)
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(0) ? p.cursorCol : -1
    onPicked: function(v, i) { p.runAction(p.openActions, i) }
    onHoveredIndex: function(i) { p.hover(0, i) }
  }
  Text {
    width: parent.width
    text: p.alive ? "Opens in its own Chrome window (no tabs), already logged in. Also: Super+Shift+J, or \"Jarvis\" in the app launcher."
                  : "Jarvis is off: start it with python run.py, then open the web UI."
    color: p.dim
    font.family: p.font
    font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }
}
