// The phone video's stage (usertests/videos, on the sandbox desktop): Jarvis's dark grid on the left with the title and a caption for each moment, and a phone
// bezel with a status bar drawn around the app's window (its rule puts it at 960,70, 392 x 790 logical, with no
// border, rounding or shadow: Hyprland's teal border used to show along the screen's edge). The phone is centred
// top to bottom on the 1600 x 900 logical screen: 790 + 30 (status bar) + 2 x 13 (bezel) leaves 27 above and below.
// The caption comes from $PHONE_CAPTION (the recorder writes it); the bezel is click-through.
import QtQuick
import Quickshell
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
  readonly property int px: 960; readonly property int py: 70; readonly property int pw: 392; readonly property int ph: 790

  PanelWindow {
    WlrLayershell.layer: WlrLayer.Background
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    color: "#05070a"
    Canvas {
      anchors.fill: parent
      onPaint: {
        var c = getContext("2d")
        var g = c.createRadialGradient(width * 0.7, height * 0.45, 0, width * 0.7, height * 0.45, width * 0.55)
        g.addColorStop(0, "#0d2a33"); g.addColorStop(0.6, "#071219"); g.addColorStop(1, "#05070a")
        c.fillStyle = g; c.fillRect(0, 0, width, height)
        c.strokeStyle = "rgba(111, 227, 255, 0.05)"
        for (var x = 0; x < width; x += 48) { c.beginPath(); c.moveTo(x + 0.5, 0); c.lineTo(x + 0.5, height); c.stroke() }
        for (var y = 0; y < height; y += 48) { c.beginPath(); c.moveTo(0, y + 0.5); c.lineTo(width, y + 0.5); c.stroke() }
      }
    }
    Column {
      x: 150; y: 300; spacing: 22; width: 620
      Row {
        spacing: 16
        Image { source: "file://" + Quickshell.env("DEMO_ICON"); width: 54; height: 54; sourceSize: Qt.size(108, 108); smooth: true }
        Text { anchors.verticalCenter: parent.verticalCenter; text: "JARVIS  ·  PHONE"; color: "#ffffff"
               font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 26; font.letterSpacing: 6 }
      }
      Text { text: "Your PC, in your pocket."; color: "#d8e3ea"; font.family: "Noto Sans"; font.pixelSize: 42; font.weight: Font.DemiBold }
      Rectangle { width: 64; height: 2; color: "#6fe3ff" }
      Text {
        id: caption; width: 560; wrapMode: Text.WordWrap; color: "#9fb4c2"; font.family: "Noto Sans"; font.pixelSize: 24
        text: captionFile.text().trim()
        Behavior on text { SequentialAnimation {
          NumberAnimation { target: caption; property: "opacity"; to: 0; duration: 180 }
          PropertyAction {}
          NumberAnimation { target: caption; property: "opacity"; to: 1; duration: 320 } } }
      }
    }
    FileView { id: captionFile; path: Quickshell.env("PHONE_CAPTION"); watchChanges: true; onFileChanged: reload() }
  }

  // ---------- the bezel and the status bar, over the app's window ----------
  PanelWindow {
    WlrLayershell.layer: WlrLayer.Overlay
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    color: "transparent"
    mask: Region {}
    Canvas {
      anchors.fill: parent
      onPaint: {
        var c = getContext("2d"), b = 13, bar = 30, r = 46
        var x = px - b, y = py - bar - b, w = pw + 2 * b, h = ph + bar + 2 * b
        function round(x0, y0, w0, h0, r0) {
          c.moveTo(x0 + r0, y0); c.arcTo(x0 + w0, y0, x0 + w0, y0 + h0, r0); c.arcTo(x0 + w0, y0 + h0, x0, y0 + h0, r0)
          c.arcTo(x0, y0 + h0, x0, y0, r0); c.arcTo(x0, y0, x0 + w0, y0, r0); c.closePath()
        }
        // the body: everything inside the outer outline but outside the screen (even-odd), so square app corners hide
        c.beginPath(); round(x, y, w, h, r); round(px, py - bar, pw, ph + bar, r - b)
        c.fillRule = Qt.OddEvenFill; c.fillStyle = "#101418"; c.fill(); c.fillRule = Qt.WindingFill
        c.lineWidth = 2; c.strokeStyle = "#2a3540"; c.beginPath(); round(x, y, w, h, r); c.stroke()
        // the status bar strip above the app, in the app's own top colour (page-glow in mobile/lib/theme.dart), so
        // it reads as one screen instead of a black band; and the camera hole
        c.save(); c.beginPath(); c.rect(px, py - bar, pw, bar); c.clip()
        c.beginPath(); round(px, py - bar, pw, ph + bar, r - b); c.fillStyle = "#161616"; c.fill(); c.restore()
        c.beginPath(); c.arc(px + pw / 2, py - bar / 2, 5, 0, Math.PI * 2); c.fillStyle = "#050505"; c.fill()
      }
    }
    Text { x: px + 26; y: py - 24; text: "21:40"; color: "#ffffff"; font.family: "Noto Sans"; font.pixelSize: 14; font.weight: Font.DemiBold }
    Text { x: px + pw - 92; y: py - 25; text: "󰤨  󰂀 84%"; color: "#ffffff"; font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 13 }
  }
}
