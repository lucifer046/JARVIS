// The sandbox desktop's stage for the website's videos (usertests/videos): Quickshell on the nested Hyprland.
//   wallpaper  a dark grid with a soft cyan glow and Jarvis's reactor; or, with $DEMO_BACKDROP set, that picture
//              dimmed (the hover bot's video floats the character over the deck)
//   bar        a thin top bar in Omarchy's style: workspaces 1-5, the clock, the reactor, network and battery
//              (made for the video, nothing here is yours; $DEMO_BAR=0 hides it)
//   curtain    the end: $DEMO_CURTAIN holds 0 (clear), 1 (fade to black) or 2 (black with Jarvis's name)
import QtQuick
import Quickshell
import Quickshell.Hyprland
import Quickshell.Io
import Quickshell.Wayland

ShellRoot {
  // ---------- wallpaper ----------
  PanelWindow {
    WlrLayershell.layer: WlrLayer.Background
    WlrLayershell.namespace: "demo-wallpaper"
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    color: "#05070a"
    Canvas {
      anchors.fill: parent
      onPaint: {
        var c = getContext("2d")
        var g = c.createRadialGradient(width * 0.68, height * 0.32, 0, width * 0.68, height * 0.32, width * 0.6)
        g.addColorStop(0, "#0d2a33"); g.addColorStop(0.55, "#071219"); g.addColorStop(1, "#05070a")
        c.fillStyle = g; c.fillRect(0, 0, width, height)
        c.strokeStyle = "rgba(111, 227, 255, 0.05)"; c.lineWidth = 1
        for (var x = 0; x < width; x += 56) { c.beginPath(); c.moveTo(x + 0.5, 0); c.lineTo(x + 0.5, height); c.stroke() }
        for (var y = 0; y < height; y += 56) { c.beginPath(); c.moveTo(0, y + 0.5); c.lineTo(width, y + 0.5); c.stroke() }
      }
    }
    Image { source: "file://" + Quickshell.env("DEMO_ICON"); width: 220; height: 220; opacity: 0.16; smooth: true
            sourceSize: Qt.size(440, 440); x: parent.width * 0.68 - 110; y: parent.height * 0.32 - 110 }
    // the hover bot's backdrop: a frame of the deck, dimmed so the character is the subject
    Image { anchors.fill: parent; visible: !!Quickshell.env("DEMO_BACKDROP"); fillMode: Image.PreserveAspectCrop
            source: Quickshell.env("DEMO_BACKDROP") ? "file://" + Quickshell.env("DEMO_BACKDROP") : ""; smooth: true }
    Rectangle { anchors.fill: parent; visible: !!Quickshell.env("DEMO_BACKDROP"); color: "#05070a"; opacity: 0.62 }
  }

  // ---------- bar ----------
  PanelWindow {
    visible: Quickshell.env("DEMO_BAR") !== "0"
    anchors { top: true; left: true; right: true }
    implicitHeight: 30
    color: "#0b0f14"
    Rectangle { anchors.bottom: parent.bottom; width: parent.width; height: 1; color: "#1b2733" }
    Row {
      anchors.left: parent.left; anchors.leftMargin: 14; anchors.verticalCenter: parent.verticalCenter; spacing: 6
      Repeater {
        model: 5
        Text {
          required property int index
          readonly property bool on: Hyprland.focusedWorkspace && Hyprland.focusedWorkspace.id === index + 1
          text: on ? "◆" : String(index + 1)
          width: 18; horizontalAlignment: Text.AlignHCenter
          color: on ? "#6fe3ff" : "#7d8a96"
          font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 13; font.bold: on
        }
      }
    }
    Text {
      id: clock
      anchors.centerIn: parent
      color: "#d8e3ea"; font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 13
      text: Qt.formatDateTime(new Date(), "dddd HH:mm")
      Timer { interval: 1000; running: true; repeat: true; onTriggered: clock.text = Qt.formatDateTime(new Date(), "dddd HH:mm") }
    }
    Row {
      anchors.right: parent.right; anchors.rightMargin: 14; anchors.verticalCenter: parent.verticalCenter; spacing: 14
      Image { source: "file://" + Quickshell.env("DEMO_ICON"); width: 18; height: 18; sourceSize: Qt.size(36, 36); smooth: true }
      Text { text: "󰤨"; color: "#d8e3ea"; font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 14 }  // wifi
      Text { text: "󰂀 84%"; color: "#d8e3ea"; font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 13 } // battery
    }
  }

  // ---------- the end of the video: everything fades out, then the name ----------
  PanelWindow {
    WlrLayershell.layer: WlrLayer.Overlay
    WlrLayershell.namespace: "demo-curtain"
    // mapped only when the fade starts, so it is the newest overlay and covers the bot's bubble too
    visible: Number(curtainFile.text() || "0") > 0
    anchors { top: true; bottom: true; left: true; right: true }
    exclusionMode: ExclusionMode.Ignore
    color: "transparent"
    mask: Region {}
    Rectangle {
      id: curtain
      anchors.fill: parent; color: "#000000"
      opacity: 0
      // fade in after mapping (a fresh window starts at 0, then animates to black)
      Timer { running: Number(curtainFile.text() || "0") > 0; interval: 50; onTriggered: curtain.opacity = 1 }
      Behavior on opacity { NumberAnimation { duration: 1400; easing.type: Easing.InOutQuad } }
      Column {
        anchors.centerIn: parent; spacing: 18
        opacity: curtain.opacity > 0.95 && Number(curtainFile.text() || "0") > 1 ? 1 : 0
        Behavior on opacity { NumberAnimation { duration: 900 } }
        Image { anchors.horizontalCenter: parent.horizontalCenter; source: "file://" + Quickshell.env("DEMO_ICON")
                width: 120; height: 120; sourceSize: Qt.size(240, 240); smooth: true }
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "JARVIS"; color: "#ffffff"
               font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 40; font.letterSpacing: 12 }
        Text { anchors.horizontalCenter: parent.horizontalCenter; text: "Talk to your Linux PC."; color: "#9fb4c2"
               font.family: "JetBrainsMono Nerd Font"; font.pixelSize: 18 }
      }
    }
    // the recorder writes 0 (clear), 1 (black) or 2 (black with the name) into $DEMO_CURTAIN
    FileView { id: curtainFile; path: Quickshell.env("DEMO_CURTAIN"); watchChanges: true; onFileChanged: reload() }
  }
}
