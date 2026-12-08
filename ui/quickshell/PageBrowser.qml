import QtQuick
import Quickshell
import qs.Commons
import qs.Ui

// The bar panel's Browser page (D246; the owner: "in the bar UI there should be a browser setup section"): the same
// checklist as the web UI's Browser setup (D245), from the same commands, so it behaves the same way:
//   Status       Chrome installed; browser control (the open-browser-use program) installed and linked to Chrome
//   Profiles     each Chrome profile; one without Open Browser Use has "Add": a window of that profile opens on the
//                extension's store page (the gate's browser.setup), where you click Add to Chrome yourself
//   Default      the profile Jarvis uses when you name none (browser.profile)
//   WhatsApp     connected or not; open WhatsApp Web (to sign in) or chrome://extensions in WhatsApp's profile,
//                show the extension's folder to drag onto that page (its path copied too, for Load unpacked;
//                F331), the web UI's Settings for the community. Opening the extensions page first lets Chrome
//                talk to Jarvis when it can't yet (browser.whatsapp_host, what setup.py --whatsapp did)
// Rows for the keyboard (Panel.qml asks for `rows`): profiles, [default], WhatsApp, refresh / web UI.
Column {
  id: page
  property var p                    // the panel (Panel.qml)
  spacing: Style.space(12)
  enabled: p.alive
  opacity: enabled ? 1 : 0.5

  // ---------- what the PC says (the `browser` and `whatsapp` commands) ----------
  property var info: ({ profiles: [], setup: {}, default: "" })
  property bool whatsappOn: false
  property string note: ""          // what Jarvis answered to the last button, or why it failed
  readonly property var chrome: (info.profiles || []).filter(x => x.browser === "Chrome")
  readonly property var withExtension: chrome.filter(x => x.obu)
  // WhatsApp's profile: the one called Profile 1 when there is one (setup.py --whatsapp), else the first
  readonly property var whatsappProfile: chrome.find(x => x.folder === "Profile 1") || chrome[0] || null
  readonly property bool ready: !!(info.setup.chrome && info.setup.program && info.setup.linked) && withExtension.length > 0

  function load() {
    p.jarvis.request("browser", {}, function(ok, result) { if (ok) info = result; else note = String(result) })
    p.jarvis.request("whatsapp", {}, function(ok, result) { whatsappOn = ok && !!result.connected })
  }
  function open(profile, which) {   // through the safety gate, like saying it (at "ask" Jarvis asks first)
    note = "Asking " + p.jarvis.name + "…"
    p.jarvis.request("do", { kind: "browser.setup", args: { profile: profile, page: which } },
                     function(ok, result) { note = ok ? String(result.message || "") : String(result) })
  }
  function pickProfile(x) {         // a profile: add the extension, or (already there) make it the default
    if (!x.obu) open(x.folder, "store")
  }
  function setDefault(x) {
    p.set("browser.profile", x.folder)
    Qt.callLater(load)
  }
  function whatsappAction(i) {      // the WhatsApp row: sign in, extensions page, the folder, the community
    if (i === 0 && whatsappProfile) open(whatsappProfile.folder, "whatsapp")
    if (i === 1 && whatsappProfile) {
      if (!info.setup.whatsapp_host)  // F331: the host first, through the gate, so no terminal is needed
        p.jarvis.request("do", { kind: "browser.whatsapp_host", args: {} }, function(ok, result) { Qt.callLater(load) })
      open(whatsappProfile.folder, "extensions")
    }
    if (i === 2 && whatsappProfile) {  // F331: the folder to drag in; the copied path is for Load unpacked + Ctrl+L
      Quickshell.clipboardText = info.setup.whatsapp_folder || ""
      open(whatsappProfile.folder, "folder")
    }
    if (i === 3) p.openUi("settings")
  }
  function line(good, text) { return (good ? "󰄬  " : "󰅖  ") + text }

  onVisibleChanged: if (visible) load()
  Component.onCompleted: if (visible) load()

  // ---------- keyboard rows ----------
  readonly property var rows: [{ n: Math.max(1, chrome.length), act: c => { if (chrome[c]) pickProfile(chrome[c]) } }]
    .concat(withExtension.length ? [{ n: withExtension.length, act: c => setDefault(withExtension[c]) }] : [])
    .concat([{ n: 4, act: c => whatsappAction(c) }, { n: 2, act: c => c === 0 ? load() : p.openUi("browser") }])
  readonly property int defaultRow: 1
  readonly property int whatsappRow: withExtension.length ? 2 : 1
  readonly property int toolsRow: whatsappRow + 1

  // ---------- the page ----------
  PanelSectionHeader { text: "BROWSER SETUP  ·  " + (ready ? "READY" : "NOT FINISHED"); foreground: p.fg; fontFamily: p.font }
  Text {           // the two things python setup.py does; plain text (nothing here is ever read as markup)
    width: parent.width
    text: [line(info.setup.chrome, "Google Chrome installed" + (info.setup.chrome ? "" : ": yay -S google-chrome")),
           line(info.setup.program && info.setup.linked, "Browser control installed and linked to Chrome"
                + (info.setup.program && info.setup.linked ? "" : ": run python setup.py"))].join("\n")
    textFormat: Text.PlainText
    color: p.fg; font.family: p.font; font.pixelSize: Style.font.bodySmall
    lineHeight: 1.3
    wrapMode: Text.Wrap
  }

  Choice {
    width: parent.width
    title: "OPEN BROWSER USE IN EACH PROFILE"
    options: chrome.map(x => ({ value: x.folder, label: x.obu ? x.name : "Add to " + x.name, icon: x.obu ? "󰄬" : "󰐕",
                                on: x.obu && x.connected,
                                tip: x.obu ? (x.connected ? "Added and connected" : "Added; connects while a window of it is open")
                                           : "Opens the extension's page in this profile: click Add to Chrome there" }))
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(0) ? p.cursorCol : -1
    onPicked: function(v, i) { page.pickProfile(page.chrome[i]) }
    onHoveredIndex: function(i) { p.hover(0, i) }
  }

  Choice {
    width: parent.width
    visible: withExtension.length > 0
    title: "PROFILE WHEN YOU NAME NONE"
    options: withExtension.map(x => ({ value: x.name, label: x.name }))
    value: info.default || ""
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(defaultRow) ? p.cursorCol : -1
    onPicked: function(v, i) { page.setDefault(page.withExtension[i]) }
    onHoveredIndex: function(i) { p.hover(page.defaultRow, i) }
  }

  Choice {
    width: parent.width
    title: "WHATSAPP  ·  " + (whatsappOn ? "CONNECTED" : "NOT CONNECTED")
    columns: 2                      // four buttons as an even 2 x 2 grid (a row of three and one alone looked broken)
    options: [{ value: "web", label: "WhatsApp Web", icon: "󰖣", enabled: !!whatsappProfile,
                tip: "Opens WhatsApp Web in " + (whatsappProfile ? whatsappProfile.name : "Chrome") + ": sign in with the QR code" },
              { value: "ext", label: "Extensions page", icon: "󰏗", enabled: !!whatsappProfile,
                tip: "Opens chrome://extensions in " + (whatsappProfile ? whatsappProfile.name : "Chrome")
                     + ": turn on Developer mode" },
              { value: "folder", label: "Show folder", icon: "󰉋", enabled: !!whatsappProfile,
                tip: "Drag it onto the extensions page (its path is copied too): " + (info.setup.whatsapp_folder || "") },
              { value: "settings", label: "Community", icon: "󰒓", tip: "Pick your community in the web UI's Settings → WhatsApp" }]
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(whatsappRow) ? p.cursorCol : -1
    onPicked: function(v, i) { page.whatsappAction(i) }
    onHoveredIndex: function(i) { p.hover(page.whatsappRow, i) }
  }
  Text {
    width: parent.width
    visible: !whatsappOn
    text: "Sign in to WhatsApp Web, open the extensions page (Developer mode on), then drag the folder onto it."
    textFormat: Text.PlainText
    color: p.dim; font.family: p.font; font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }

  Choice {
    width: parent.width
    options: [{ value: "refresh", label: "Check again", icon: "󰑐" },
              { value: "web", label: "Open in web UI", icon: "󰖟", tip: "The web UI's Browser page" }]
    foreground: p.fg; fontFamily: p.font
    cursorIndex: p.has(toolsRow) ? p.cursorCol : -1
    onPicked: function(v) { v === "refresh" ? page.load() : p.openUi("browser") }
    onHoveredIndex: function(i) { p.hover(page.toolsRow, i) }
  }
  Text {
    width: parent.width
    visible: note !== ""
    text: note
    textFormat: Text.PlainText
    color: p.dim; font.family: p.font; font.pixelSize: Style.font.caption
    wrapMode: Text.Wrap
  }
}
