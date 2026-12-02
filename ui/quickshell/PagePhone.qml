import QtQuick
import qs.Commons
import qs.Ui

// The bar panel's Phone page (Panel.qml, 2026-12-01; the owner asked for the web UI's Devices page here): phone
// access on or off, pairing a phone by QR code, and the paired phones. The same commands as the web UI's
// Settings → Devices (jarvis/ipc/devices.py), so it behaves the same way:
//   Pair a phone: a QR, valid 2 minutes and once. The phone scans it and sends its code; both screens then show
//   the same 6 digits, and Confirm lets the phone in (Refuse shuts it out). The QR is drawn from the daemon's
//   rows of 0/1, dark squares on white with a quiet border, so every phone camera reads it in any theme.
//   Remove shuts one paired phone out at once.
// Rows for the keyboard (Panel.qml asks for `rows`): access, pair (or stop), [confirm / refuse], [remove …].
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)
  enabled: p.alive
  opacity: enabled ? 1 : 0.5

  // ---------- what the PC says (devices), and the pairing in progress ----------
  property var info: ({ enabled: false, devices: [], addresses: {}, firewall: "", tailscale: "" })
  property var qr: null             // { qr: ["0101…"], expires_in } while a QR is shown
  property int secondsLeft: 0       // seconds the QR is still valid ("left" is taken: every Item has it)
  property string error: ""
  readonly property var asking: p.jarvis.pairing   // a phone sent its code: confirm or refuse

  function load() {
    p.jarvis.request("devices", {}, function(ok, result) {
      if (ok) { info = result; error = "" } else error = String(result)
    })
  }
  function setAccess(on) {
    if (on === info.enabled) return
    p.jarvis.request("phone_access", { on: on }, function(ok, result) { if (!ok) error = String(result); load() })
  }
  function pair() {
    p.jarvis.pairing = null
    p.jarvis.request("phone_pair", {}, function(ok, result) {
      if (!ok) { error = String(result); return }
      qr = result; secondsLeft = result.expires_in; error = ""; ticker.start()
    })
  }
  function stopPairing() { ticker.stop(); qr = null }
  function decide(yes) {            // the 6 digits matched (yes) or not
    var phone = asking
    if (!phone) return
    p.jarvis.request(yes ? "device_confirm" : "device_revoke", { id: phone.device_id }, function(ok, result) {
      if (!ok) error = String(result)
      p.jarvis.pairing = null; stopPairing(); load()
    })
  }
  function remove(device) {
    p.jarvis.request("device_revoke", { id: device.id }, function(ok, result) { if (!ok) error = String(result); load() })
  }
  function seen(device) {           // "connected now", "seen 14:05", "seen 27 Nov", "never connected"
    if (device.connected) return "connected now"
    if (!device.last_seen) return device.confirmed ? "never connected" : "waiting for your confirm"
    var d = new Date(device.last_seen * 1000)
    return "seen " + (d.toDateString() === new Date().toDateString() ? Qt.formatTime(d, "hh:mm") : Qt.formatDate(d, "d MMM"))
  }

  Timer { id: ticker; interval: 1000; repeat: true; onTriggered: { page.secondsLeft -= 1; if (page.secondsLeft <= 0) page.stopPairing() } }
  onVisibleChanged: if (visible) load()
  Component.onCompleted: if (visible) load()
  Connections {                     // a phone paired or was removed elsewhere (web UI, voice): read the list again
    target: p.jarvis
    function onPairingChanged() { page.load() }
  }

  // ---------- keyboard rows ----------
  readonly property var rows: [{ n: 2, act: c => setAccess(c === 1) }, { n: 1, act: () => qr ? stopPairing() : pair() }]
    .concat(asking ? [{ n: 2, act: c => decide(c === 0) }] : [])
    .concat(info.devices.length ? [{ n: info.devices.length, act: c => remove(info.devices[c]) }] : [])
  readonly property int askRow: 2
  readonly property int removeRow: asking ? 3 : 2

  // ---------- the page ----------
  Choice {
    width: parent.width
    title: "PHONE ACCESS"
    options: [{ value: "off", label: "Off", icon: "󰅖" }, { value: "on", label: "On", icon: "󰄜" }]
    value: info.enabled ? "on" : "off"
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(0) ? p.cursorCol : -1
    onPicked: function(v) { page.setAccess(v === "on") }
    onHoveredIndex: function(i) { p.hover(0, i) }
  }
  Text {           // where phones reach this PC, or why they can't
    width: parent.width
    visible: info.enabled
    text: [info.addresses.lan ? "Wi-Fi " + info.addresses.lan : "", info.addresses.tailscale ? "Tailscale " + info.addresses.tailscale : "",
           info.firewall, info.tailscale].filter(t => t).join("\n")
    textFormat: Text.PlainText
    color: p.dim; font.family: p.font; font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }

  Choice {
    width: parent.width
    title: "PAIR A PHONE"
    options: [qr ? { value: "stop", label: "Stop pairing", icon: "󰅖" } : { value: "pair", label: "Pair a phone", icon: "󰐲",
                                                                         tip: "Shows a QR code for the Jarvis app" }]
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(1) ? p.cursorCol : -1
    onPicked: function(v) { v === "stop" ? page.stopPairing() : page.pair() }
    onHoveredIndex: function(i) { p.hover(1, i) }
  }
  Row {            // the QR, and what to do with it
    visible: qr !== null && !asking
    spacing: Style.space(14)
    Rectangle {    // white card with a quiet border of 4 squares, so the camera finds the code
      readonly property int modules: qr ? qr.qr.length + 8 : 0
      readonly property real cell: modules ? Math.floor(196 / modules) : 0
      width: modules * cell; height: width
      color: "#ffffff"; radius: 6
      Canvas {
        id: qrCanvas
        anchors.fill: parent
        onPaint: {
          var ctx = getContext("2d"), rows = page.qr ? page.qr.qr : [], cell = parent.cell
          ctx.reset()
          ctx.fillStyle = "#000000"
          for (var y = 0; y < rows.length; y++)
            for (var x = 0; x < rows[y].length; x++)
              if (rows[y][x] === "1") ctx.fillRect((x + 4) * cell, (y + 4) * cell, cell, cell)
        }
      }
    }
    Text {
      width: page.width - 230
      anchors.verticalCenter: parent.verticalCenter
      text: "Open the Jarvis app on your phone and scan this.\n\nValid for " + Math.floor(page.secondsLeft / 60) + ":"
            + String(page.secondsLeft % 60).padStart(2, "0") + ", once."
      textFormat: Text.PlainText
      color: p.fg; font.family: p.font; font.pixelSize: Style.font.bodySmall
      wrapMode: Text.Wrap
    }
  }
  onQrChanged: qrCanvas.requestPaint()

  Column {         // the phone sent its code: the same 6 digits on both screens?
    width: parent.width
    spacing: Style.space(6)
    visible: asking !== null
    Text {
      width: parent.width
      text: asking ? (asking.name || "A phone") + (asking.model ? " (" + asking.model + ")" : "") + " wants to pair.\nDoes the phone show "
                     + asking.check + "?" : ""
      textFormat: Text.PlainText
      color: p.fg; font.family: p.font; font.pixelSize: Style.font.body
      wrapMode: Text.Wrap
    }
    Choice {
      width: parent.width
      options: [{ value: "yes", label: "Confirm", icon: "󰄬" }, { value: "no", label: "Refuse", icon: "󰅖" }]
      foreground: p.fg; fontFamily: p.font
      cursorIndex: p.has(page.askRow) ? p.cursorCol : -1
      onPicked: function(v) { page.decide(v === "yes") }
      onHoveredIndex: function(i) { p.hover(page.askRow, i) }
    }
  }

  PanelSectionHeader { text: "PAIRED PHONES"; foreground: p.fg; fontFamily: p.font }
  Repeater {       // one line per phone: name, model, when it was last here
    model: info.devices
    Text {
      required property var modelData
      width: page.width
      text: (modelData.connected ? "● " : "○ ") + modelData.name + (modelData.model ? " · " + modelData.model : "")
            + " · " + page.seen(modelData)
      textFormat: Text.PlainText
      color: modelData.connected ? p.fg : p.dim; font.family: p.font; font.pixelSize: Style.font.bodySmall
      elide: Text.ElideRight
    }
  }
  Text {
    visible: !info.devices.length
    text: "No phone paired yet."
    color: p.dim; font.family: p.font; font.pixelSize: Style.font.bodySmall
  }
  Choice {         // Remove: one button per phone, in the same order as the lines above
    width: parent.width
    visible: info.devices.length > 0
    options: info.devices.map(d => ({ value: d.id, label: "Remove " + d.name, icon: "󰆴", tip: "Shut this phone out now" }))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(page.removeRow) ? p.cursorCol : -1
    onPicked: function(v, i) { page.remove(page.info.devices[i]) }
    onHoveredIndex: function(i) { p.hover(page.removeRow, i) }
  }
  Text {
    width: parent.width
    visible: error !== ""
    text: error
    textFormat: Text.PlainText
    color: p.fg; font.family: p.font; font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }
}
