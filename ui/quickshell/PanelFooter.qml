import QtQuick
import Quickshell
import qs.Commons
import qs.Ui

// The bar panel's footer (D202; moved out of Panel.qml with D244, which pushed it past the size limit): wide named
// buttons 4 to a row, then a line of keys like a terminal program's bottom line. The buttons: on / off (the systemd
// user service "jarvis"), restart, the web UI, the log, History, Memory, Settings, and the update button (D244):
// "Check for update" asks GitHub now; once an update is ready (seen by that check, by the panel opening, or by
// Jarvis's own check every 6 hours) it is lit and reads "Install update". Installing goes through the safety gate,
// so Jarvis asks first at "task" and "ask"; the panel shows Home, where the question's Yes / No are.
// Rows for the keyboard: the footer is the last row of every page (Panel.qml `rows`).
Column {
  id: footer
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(10)

  // 2026-12-01: wide rectangles with the icon and its name (the owner couldn't tell small icon squares apart
  // without hovering each one)
  readonly property var actions: [
    { label: p.jarvisOn ? "Turn off" : "Turn on", icon: "󰐥", tip: p.jarvis.named(p.jarvisOn ? "Turn Jarvis off" : "Turn Jarvis on"),
      on: p.jarvisOn, enabled: !p.switching, run: () => p.turnOn(!p.jarvisOn) },
    { label: "Restart", icon: "󰜉", tip: p.jarvis.named("Restart Jarvis"), enabled: p.jarvisOn && !p.switching, run: () => p.restart() },
    { label: "Web UI", icon: "󰖟", tip: "Open the full web UI", enabled: p.alive, run: () => p.openUi("") },
    { label: "Log", icon: "󰦪", tip: p.jarvis.named("Jarvis's log"), run: openLog },
    { label: "History", icon: "󰋚", tip: "Everything you asked", enabled: p.alive, run: () => p.openUi("history") },
    { label: "Memory", icon: "󰧑", tip: p.jarvis.named("What Jarvis remembers"), enabled: p.alive, run: () => p.openUi("memory") },
    { label: "Settings", icon: "󰒓", tip: "All settings, in the web UI", enabled: p.alive, run: () => p.openUi("settings") },
    { label: p.jarvis.updateLabel, icon: "󰚰", tip: p.jarvis.updateTip, on: p.jarvis.updateReady,
      enabled: p.alive && !p.jarvis.updateChecking, run: updateButton }
  ]

  function openLog() {
    Quickshell.execDetached(["omarchy-launch-or-focus-tui", "less +G " + p.jarvisHome + "/logs/jarvis.log"])
    p.close()
  }
  // D244: check GitHub now; once an update is ready, install it and show Home, where the gate's question is
  function updateButton() {
    if (p.jarvis.updateReady) { p.jarvis.installUpdate(); p.showPage(0) }
    else p.jarvis.checkUpdate(true)
  }

  PanelSeparator { foreground: p.fg }
  Choice {
    width: parent.width
    columns: 4
    options: p.asOptions(footer.actions)
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(p.footerRow) ? p.cursorCol : -1
    onPicked: function(v, i) { p.runAction(footer.actions, i) }
    onHoveredIndex: function(i) { p.hover(p.footerRow, i) }
  }
  Text {
    width: parent.width
    text: "hjkl move · ⏎ select · t talk · f focus · " + (p.awaiting ? "y/n answer · " : "") + "s stop · "
          + (p.heldCount > 0 ? "m held · " : "") + "1-" + p.pages.length + " pages · esc"
    color: p.dim
    font.family: p.font
    font.pixelSize: Style.font.caption
    elide: Text.ElideRight
  }
}
