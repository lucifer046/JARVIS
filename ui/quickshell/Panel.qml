// Ported from Auren (MIT License, Copyright (c) 2026 Auren contributors; full text in ui/quickshell/LICENSE-AUREN).
import QtQuick
import Quickshell
import Quickshell.Io
import qs.Commons
import qs.Ui

// Jarvis in the Omarchy bar (v1.18, D102): the character in pixels, and a quick-settings panel laid out
// like Omarchy's settings panels. Runs inside the Omarchy shell as the plugin "jarvis.assistant"
// (~/.config/omarchy/plugins/jarvis.assistant -> ui/quickshell, by python setup.py --desktop).
//
//   bar icon     bar colour when idle; the character's colour, bobbing, while Jarvis listens/thinks/works/
//                speaks; dim when off; a dot while a question waits
//   click        the panel: a header (status, RAM Jarvis uses, Close), the pages on the left, the page on the right:
//                  Home       the live character (click it to talk), Yes/No, last exchange, quick switches
//                             (On turns Jarvis itself on or off: the systemd user service "jarvis")
//                  Character  Jarvis / Panda / Owl / Penguin, bubble, sleep animation, calm, show in
//                             screen shares, fade, size
//                  Voice      the 10 voices (click = sample), speed, quality
//                  Listening  push-to-talk / hands-free, voice enrolment, follow-up seconds, speech engine
//                  Brain      model, effort, manner, window pictures, safety level, who can answer, today
//                  Open       the full web UI (a Chrome app window), History, Memory, Settings
//   right-click  open the full web UI (the owner's choice)
//   omarchy-shell jarvis.assistant toggle      opens or closes the panel (for a key)
//
// Keys (Auren's): arrows or hjkl. Up/down on the pages changes page; right (or Enter) goes into the
// page, left from its first column comes back. In a page, up/down moves between rows, left/right between
// buttons or along a slider; Enter acts, Esc closes, Tab goes to the next bar panel.
//
// Everything goes through jarvis.sock (JarvisLink): the same commands as the web UI and `ctl`, so there is
// no logic of its own here. Only on/off and restart go to systemd (`systemctl --user … jarvis`). The character's place belongs to the overlay: changed through its IPC.
Panel {
  id: root
  moduleName: "jarvis.assistant"
  ipcTarget: "jarvis.assistant"

  JarvisLink { id: link }
  readonly property var jarvis: link      // the pages read Jarvis's state as p.jarvis

  readonly property color fg: bar ? bar.foreground : Color.foreground
  readonly property color dim: Qt.darker(fg, 1.55)
  readonly property string font: bar ? bar.fontFamily : Style.font.family

  // ---------- where things are ----------
  // the plugin folder is a link to ui/quickshell; the overlay's IPC needs the real path (resolved once)
  readonly property string pluginDir: Quickshell.env("JARVIS_PLUGIN_DIR")
                                      || Quickshell.env("HOME") + "/.config/omarchy/plugins/jarvis.assistant"
  property string realDir: ""
  readonly property string jarvisHome: Quickshell.env("JARVIS_HOME") || Quickshell.env("HOME") + "/.jarvis"   // core/paths.py
  Process {
    running: true
    command: ["readlink", "-f", root.pluginDir]
    stdout: StdioCollector { onStreamFinished: root.realDir = String(text || "").trim() }
  }
  readonly property string projectDir: realDir ? realDir.replace(/\/ui\/quickshell$/, "") : ""
  function characterFile(k) {
    return "file://" + pluginDir + "/mascots/" + k + "/" + k.charAt(0).toUpperCase() + k.slice(1) + ".qml"
  }

  // ---------- the characters ----------
  // voice: the voice it speaks with when "voice follows character" is on (owner's choices, D111)
  readonly property var characters: [
    { kind: "jarvis", name: "Jarvis", tip: "arc bot", voice: "M1", hello: "Jarvis here. At your service." },
    { kind: "panda", name: "Panda", tip: "cuddly", voice: "F1", hello: "Hi, I'm Panda." },
    { kind: "owl", name: "Owl", tip: "wise", voice: "M3", hello: "Hoo! Owl here, ready to help." },
    { kind: "penguin", name: "Penguin", tip: "chilly", voice: "F3", hello: "Penguin reporting for duty!" }
  ]
  readonly property var prefs: Object.assign({ character: "jarvis", bubble: true, sleep_animation: false, idle_opacity: 0.45,
                                               voice_follows: true, calm: false, show_in_shares: false, size: "medium" }, jarvis.prefs)
  readonly property string kind: characters.some(c => c.kind === prefs.character) ? prefs.character : "jarvis"
  readonly property var character: characters.find(c => c.kind === kind)

  // ---------- Jarvis's state ----------
  readonly property bool alive: jarvis.alive && jarvis.status !== "off"
  // the systemd service (python setup.py --service): "active" while it runs or is still starting
  property bool serviceActive: false
  property bool switching: false          // a start/stop was just asked: the buttons wait for it
  Process {
    id: service
    command: ["systemctl", "--user", "is-active", "jarvis"]
    stdout: StdioCollector { onStreamFinished: root.serviceActive = String(text || "").trim() === "active" }
  }
  function refreshService() { service.running = false; service.running = true }
  Timer { interval: 3000; running: root.opened; repeat: true; triggeredOnStart: true; onTriggered: root.refreshService() }
  Timer { id: afterSwitch; interval: 1500; onTriggered: { root.switching = false; root.refreshService() } }
  readonly property bool jarvisOn: alive || serviceActive
  readonly property string mood: !alive ? "off" : jarvis.status === "confirm" ? "idle" : jarvis.status
  readonly property bool awaiting: jarvis.question !== null && jarvis.status !== "listening"
  readonly property bool busy: mood === "thinking" || mood === "working" || mood === "speaking"
  readonly property string statusText: {
    if (!alive) return serviceActive ? "Starting…" : "Off"
    if (awaiting) return "Waiting for your yes or no"
    switch (mood) {
      case "starting": return "Waking up…"
      case "listening": return jarvis.dictating ? "Dictating…" : "Listening…"
      case "thinking": return jarvis.answering === "sonnet" ? "Thinking it through…" : "Thinking…"
      case "working": return jarvis.doing || "Working…"
      case "speaking": return "Speaking"
      case "error": return "Error: " + jarvis.reason
    }
    return (jarvis.standby ? "Standing by" : jarvis.handsFree ? "Ready · hands-free" : "Ready")
           + (jarvis.cameraOn ? " · camera on" : "")   // v1.27: the gesture camera is never on unseen
  }
  readonly property string hintText: !alive ? (serviceActive ? "Loading the voice" : "Click Jarvis or Turn on to start")
                                   : mood === "listening" ? "Super+Z again to send"
                                   : busy ? "Click Jarvis to stop" : "Super+Z to talk" + (jarvis.handsFree ? " · or say \"Jarvis\"" : "")

  // settings, brains and today's numbers: asked when the panel opens and after any setting changes
  property var cfg: ({})        // all settings (`settings` is taken by the Panel base)
  property var voices: []
  property var brains: []
  property var today: null
  property int ramMb: 0         // memory Jarvis uses (daemon + overlay + helpers), 0 = not known yet
  function refreshRam() { jarvis.request("ram", {}, function(ok, r) { root.ramMb = ok ? r.mb : 0 }) }
  // asked every 3 s while the panel is open (one cheap /proc pass in the daemon)
  Timer { interval: 3000; running: root.opened && root.alive; repeat: true; triggeredOnStart: true
          onTriggered: root.refreshRam() }
  function refresh() {
    jarvis.request("settings", {}, function(ok, r) { if (ok) { root.cfg = r.settings; root.voices = r.voices } })
    jarvis.request("brains", {}, function(ok, r) { if (ok) root.brains = r })
    jarvis.request("today", {}, function(ok, r) { if (ok) root.today = r })
  }
  function conf(key, fallback) {    // conf("voice.speed", 1): one setting (`setting()` is the Panel base's)
    var parts = key.split(".")
    var section = root.cfg[parts[0]]
    return section && section[parts[1]] !== undefined ? section[parts[1]] : fallback
  }
  onOpenedChanged: if (opened) { refresh(); showPage(page) }
  Connections {
    target: jarvis
    function onSettingChanged(key) { if (root.opened) root.refresh() }
    function onAliveChanged() { if (root.opened && jarvis.alive) root.refresh() }
  }

  // ---------- actions (each one a jarvis.sock command, or the overlay's IPC) ----------
  function set(key, value) { jarvis.set(key, value) }
  function overlay(args) {
    if (realDir) Quickshell.execDetached(["qs", "-p", realDir, "ipc", "call", "companion"].concat(args))
  }
  function talk() {
    if (!jarvisOn) turnOn(true)
    else if (busy) jarvis.send("cancel")
    else if (alive) jarvis.send("talk", { action: "toggle" })
  }
  // On / off: the systemd service when Jarvis runs as one; a Jarvis started by hand (python run.py) is
  // asked to shut down over jarvis.sock instead (systemd doesn't know about it)
  function turnOn(yes) {
    if (switching) return
    switching = true
    if (yes) Quickshell.execDetached(["systemctl", "--user", "start", "jarvis"])
    else if (serviceActive) Quickshell.execDetached(["systemctl", "--user", "stop", "jarvis"])
    else jarvis.send("shutdown")
    afterSwitch.restart()
  }
  function restart() {
    if (switching) return
    switching = true
    if (serviceActive) Quickshell.execDetached(["systemctl", "--user", "restart", "jarvis"])
    else { jarvis.send("shutdown"); Quickshell.execDetached(["systemctl", "--user", "start", "jarvis"]) }
    afterSwitch.restart()
  }
  function answer(yes) { jarvis.answer(yes) }
  function openUi(page) { jarvis.send("open_ui", page ? { page: page } : {}); root.close() }
  function pickCharacter(k) {
    var c = characters.find(x => x.kind === k)
    if (!c) return
    if (k !== kind) set("companion.character", k)
    // voice follows character: switch to its voice and say hello (not while Jarvis is busy or muted)
    if (prefs.voice_follows && c.voice && alive && mood === "idle" && !jarvis.muted) {
      if (c.voice !== jarvis.voice) set("voice.name", c.voice)
      jarvis.send("say", { text: c.hello })
    }
  }
  function togglePref(name) { set("companion." + name, !prefs[name]) }
  function enrol() {   // python run.py enrol in a terminal (it asks you to read six sentences)
    if (projectDir) Quickshell.execDetached(["xdg-terminal-exec", projectDir + "/.venv/bin/python", projectDir + "/run.py", "enrol"])
    root.close()
  }
  function openLog() {
    Quickshell.execDetached(["omarchy-launch-or-focus-tui", "less +G " + root.jarvisHome + "/logs/jarvis.log"])
    root.close()
  }
  function round(v, step) { return Math.round(v / step) * step }
  readonly property var sliders: ({
    speed: { key: "voice.speed", min: 0.8, max: 1.4, step: 0.05, value: () => Number(root.conf("voice.speed", 1)) },
    opacity: { key: "companion.idle_opacity", min: 0.15, max: 1.0, step: 0.05, value: () => Number(root.prefs.idle_opacity) }
  })
  function nudge(name, dx) {          // keyboard: one step left or right
    var s = sliders[name]
    var v = Math.max(s.min, Math.min(s.max, round(s.value() + dx * s.step, s.step)))
    set(s.key, Number(v.toFixed(2)))
  }

  // the overlay's place (written by the overlay; read here for Show/Hide)
  FileView {
    path: root.jarvisHome + "/data/companion.json"
    watchChanges: true
    printErrors: false
    onFileChanged: reload()
    JsonAdapter { id: placeData; property bool hidden: false }
  }
  readonly property QtObject place: placeData

  // ---------- the choices (rows of buttons: { value, label, icon?, tip?, run?, on?, enabled? }) ----------
  readonly property var quickActions: [
    { label: "On", icon: "󰐥", tip: "Jarvis on or off (the voice, the character, everything)", on: jarvisOn, enabled: !switching,
      run: () => turnOn(!jarvisOn) },
    { label: "Hands-free", icon: "󰍬", tip: "Listen for \"Jarvis\" (the mic stays open)", on: jarvis.handsFree, enabled: alive,
      run: () => jarvis.send("handsfree", { on: !jarvis.handsFree }) },
    { label: "Gestures", icon: "󰄀", tip: "Hand gestures: the camera moves the pointer (its light shows when it is on)",
      on: jarvis.cameraOn, enabled: alive, run: () => jarvis.send("switch", { name: "gestures", on: !jarvis.cameraOn }) },
    { label: "Text only", icon: jarvis.muted ? "󰖁" : "󰕾", tip: "Answers in the bubble only, no voice", on: jarvis.muted, enabled: alive,
      run: () => jarvis.send("switch", { name: "text_only", on: !jarvis.muted }) },
    { label: "Standby", icon: "󰒲", tip: "Answers when asked, never speaks on its own", on: jarvis.standby, enabled: alive,
      run: () => jarvis.send("switch", { name: "standby", on: !jarvis.standby }) },
    { label: "Fresh", icon: "󰑓", tip: "A fresh conversation: Claude forgets the last exchanges", enabled: alive,
      run: () => jarvis.send("fresh") },
    { label: "Stop", icon: "󰓛", tip: "Stop listening, thinking or talking", enabled: alive, run: () => jarvis.send("cancel") }
  ]
  readonly property var characterActions: [
    { label: place.hidden ? "Show" : "Hide", icon: "󰈈", tip: "Show or hide the character", run: () => overlay(["toggle"]) },
    { label: "Reset place", icon: "󰦛", tip: "Back to the bottom-right corner", run: () => overlay(["reset"]) },
    { label: "Poke", icon: "󰏩", tip: "Say hi", run: () => overlay(["poke"]) }
  ]
  // companion.size (D167): the same three sizes as the web UI's Settings
  readonly property var sizes: [{ value: "small", label: "Small" }, { value: "medium", label: "Medium", tip: "The default" },
                                { value: "large", label: "Large" }]
  readonly property var qualities: [
    { value: "2", label: "Fast", tip: "2 steps: least CPU" }, { value: "4", label: "Balanced", tip: "4 steps (the default)" },
    { value: "8", label: "Best", tip: "8 steps: smoother, more CPU" }
  ]
  readonly property var listenModes: [
    { value: "ptt", label: "Push-to-talk", icon: "󰌌", tip: "Super+Z to talk, again to send" },
    { value: "hf", label: "Hands-free", icon: "󰍬", tip: "Say \"Jarvis\" or \"Hey Jarvis\"; the mic stays open" }
  ]
  readonly property var followChoices: [
    { value: "0", label: "Off" }, { value: "4", label: "4 s" }, { value: "6", label: "6 s" }, { value: "10", label: "10 s" }
  ]
  readonly property var engines: [
    { value: "auto", label: "Auto", tip: "Cloud, local if the cloud fails" }, { value: "cloud", label: "Cloud" },
    { value: "local", label: "Local", tip: "Never leaves this computer" }
  ]
  readonly property var models: [{ value: "haiku", label: "Haiku", tip: "Fast (the default)" },
                                 { value: "sonnet", label: "Sonnet", tip: "Smarter, slower" }]
  readonly property var efforts: [{ value: "low", label: "Low" }, { value: "medium", label: "Medium" }, { value: "high", label: "High" }]
  readonly property var manners: [{ value: "jarvis", label: "Jarvis", tip: "Polite butler manner" },
                                  { value: "plain", label: "Plain", tip: "Plain and short" }]
  readonly property var pictures: [{ value: "ask", label: "Ask", tip: "A yes/no question each time" },
                                   { value: "always", label: "Always" }, { value: "never", label: "Never" }]
  readonly property var safeties: [
    { value: "ask", label: "Ask first", icon: "󰒃", tip: "Asks before every change" },
    { value: "task", label: "Once per task", icon: "󰒓", tip: "A yes covers the rest of that task (the default)" },
    { value: "free", label: "Free", icon: "󰒙", tip: "Only risky actions ask (it asks you before switching to this)" }
  ]
  readonly property var openActions: [
    { label: "Open full web UI", icon: "󰖟", tip: "In a Chrome window at jarvis.localhost", enabled: alive, run: () => openUi("") },
    { label: "History", icon: "󰋚", enabled: alive, run: () => openUi("history") },
    { label: "Memory", icon: "󰧑", enabled: alive, run: () => openUi("memory") },
    { label: "Settings", icon: "󰒓", enabled: alive, run: () => openUi("settings") }
  ]
  readonly property var footerActions: [
    { label: jarvisOn ? "Turn off" : "Turn on", icon: "󰐥", tip: "Start or stop Jarvis", enabled: !switching, run: () => turnOn(!jarvisOn) },
    { label: "Restart", icon: "󰜉", tip: "Restart Jarvis", enabled: jarvisOn && !switching, run: restart },
    { label: "Web UI", icon: "󰖟", tip: "Open the full web UI", enabled: alive, run: () => openUi("") },
    { label: "Log", icon: "󰦪", tip: "Open Jarvis's log", run: openLog }
  ]
  function asOptions(list) {
    return list.map((a, i) => ({ value: String(i), label: a.label, icon: a.icon, tip: a.tip || "", enabled: a.enabled, on: a.on }))
  }
  function runAction(list, i) { var a = list[i]; if (a && a.enabled !== false) a.run() }

  // ---------- pages and the keyboard cursor ----------
  readonly property var pages: [
    { label: "Home", icon: "󰋜" }, { label: "Character", icon: "󰚩" }, { label: "Voice", icon: "󰗋" },
    { label: "Listening", icon: "󰍬" }, { label: "Brain", icon: "󰧑" }, { label: "Open", icon: "󰖟" }
  ]
  property int page: 0
  function showPage(p) {
    page = Math.max(0, Math.min(pages.length - 1, p))
    pagesBox.contentY = 0
    keyCatcher.forceActiveFocus()
  }
  // Each page is rows of controls: { n: how many across, act(col), adjust(dx) for sliders }. The pages draw
  // the same rows in the same order (Page*.qml); the footer is the last row of every page.
  readonly property var pageRows: {
    if (page === 1) return [
      { n: characters.length, act: c => pickCharacter(characters[c].kind) },
      { n: 1, act: () => togglePref("bubble") }, { n: 1, act: () => togglePref("sleep_animation") },
      { n: 1, act: () => togglePref("voice_follows") }, { n: 1, act: () => togglePref("calm") },
      { n: 1, act: () => togglePref("show_in_shares") },
      { n: 1, adjust: dx => nudge("opacity", dx) }, { n: sizes.length, act: c => set("companion.size", sizes[c].value) },
      { n: characterActions.length, act: c => runAction(characterActions, c) }]
    if (page === 2) return [
      { n: voices.length, act: c => { set("voice.name", voices[c]); jarvis.send("audition", { voice: voices[c] }) } },
      { n: 1, act: () => jarvis.send("audition", { voice: jarvis.voice }) },
      { n: 1, adjust: dx => nudge("speed", dx) },
      { n: qualities.length, act: c => set("voice.steps", Number(qualities[c].value)) }]
    if (page === 3) return [
      { n: 2, act: c => jarvis.send("handsfree", { on: c === 1 }) },
      { n: 1, act: () => enrol() },
      { n: followChoices.length, act: c => set("handsfree.follow_up_s", Number(followChoices[c].value)) },
      { n: engines.length, act: c => set("stt.engine", engines[c].value) }]
    if (page === 4) return [
      { n: models.length, act: c => set("brain.model", models[c].value) },
      { n: efforts.length, act: c => set("brain.effort", efforts[c].value) },
      { n: manners.length, act: c => set("brain.persona", manners[c].value) },
      { n: pictures.length, act: c => set("privacy.screen_to_cloud", pictures[c].value) },
      { n: safeties.length, act: c => jarvis.send("level", { level: safeties[c].value }) }]
    if (page === 5) return [{ n: openActions.length, act: c => runAction(openActions, c) }]
    return [{ n: 1, act: () => talk() }]
      .concat(awaiting ? [{ n: 2, act: c => answer(c === 0) }] : [])
      .concat([{ n: quickActions.length, act: c => runAction(quickActions, c) }])
  }
  readonly property var rows: pageRows.concat([{ n: footerActions.length, act: c => runAction(footerActions, c) }])
  readonly property int footerRow: rows.length - 1
  onRowsChanged: {
    cursorRow = Math.min(cursorRow, rows.length - 1)
    cursorCol = Math.min(cursorCol, rows[cursorRow].n - 1)
  }
  property bool cursorActive: false
  property bool inNav: true
  property int cursorRow: 0
  property int cursorCol: 0
  function has(row, col) { return cursorActive && !inNav && cursorRow === row && (col === undefined || cursorCol === col) }
  function enterPage() { inNav = false; cursorRow = 0; cursorCol = 0 }
  function moveCursor(dx, dy) {
    if (!cursorActive) { cursorActive = true; inNav = true; return }
    if (inNav) {
      if (dy !== 0) showPage(page + dy)
      else if (dx > 0) enterPage()
      return
    }
    if (dy !== 0) {
      cursorRow = Math.max(0, Math.min(rows.length - 1, cursorRow + dy))
      cursorCol = Math.min(cursorCol, rows[cursorRow].n - 1)
      // on a short screen, scroll along with the cursor (the first row at the top, the last at the bottom)
      if (cursorRow < pageRows.length && pageRows.length > 1)
        pagesBox.contentY = Math.max(0, pagesBox.contentHeight - pagesBox.height) * cursorRow / (pageRows.length - 1)
      return
    }
    var r = rows[cursorRow]
    if (r.adjust) { r.adjust(dx); return }
    if (dx < 0 && cursorCol === 0) { inNav = true; return }
    cursorCol = Math.max(0, Math.min(r.n - 1, cursorCol + dx))
  }
  function activate() {
    if (!cursorActive) return
    if (inNav) { enterPage(); return }
    var r = rows[cursorRow]
    if (r.act) r.act(cursorCol)
  }
  function hover(row, col) { cursorActive = true; inNav = false; cursorRow = row; cursorCol = col || 0 }

  // ---------- the bar icon ----------
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    tooltipText: root.opened ? "" : "Jarvis: " + root.statusText
    iconComponent: Component {
      MiniMascot {
        kind: root.kind
        mood: root.awaiting ? "awaiting" : root.mood
        asking: root.awaiting
        foreground: button.foreground
      }
    }
    onPressed: function(b) {
      if (b === Qt.RightButton) jarvis.send("open_ui")     // right-click = the full web UI (owner's choice)
      else root.toggle()
    }
  }

  // ---------- the panel ----------
  KeyboardPanel {
    id: panel
    anchorItem: button
    owner: root
    bar: root.bar
    open: root.opened
    focusTarget: keyCatcher
    contentWidth: panel.fittedContentWidth(Style.space(600))
    contentHeight: panel.fittedContentHeight(body.implicitHeight)

    PanelKeyCatcher {
      id: keyCatcher
      anchors.fill: parent
      onMoveRequested: function(dx, dy) { root.moveCursor(dx, dy) }
      onActivateRequested: root.activate()
      onCloseRequested: root.close()
      onTabRequested: function(direction) { root.switchPanel(direction) }

      Item {
        id: body
        anchors.fill: parent
        implicitHeight: header.implicitHeight + Style.space(16) + Math.max(nav.implicitHeight, pagesBox.tallest)
                        + Style.space(16) + footer.implicitHeight

        // ---- header: name, status, Close
        Column {
          id: header
          width: parent.width
          spacing: Style.space(12)
          Item {
            width: parent.width
            implicitHeight: Math.max(heading.implicitHeight, closeButton.implicitHeight)
            Column {
              id: heading
              anchors.left: parent.left
              anchors.right: closeButton.left
              anchors.rightMargin: Style.space(12)
              spacing: Style.space(3)
              Row {
                spacing: Style.space(8)
                Text { id: title; text: "Jarvis"; color: root.fg; font.family: root.font; font.pixelSize: Style.font.title; font.bold: true }
                Text {  // RAM in use: MB below 1 GB, GB with one decimal above
                  visible: root.alive && root.ramMb > 0
                  anchors.baseline: title.baseline
                  text: (root.ramMb < 1024 ? root.ramMb + " MB" : (root.ramMb / 1024).toFixed(1) + " GB") + " RAM"
                  color: root.fg
                  opacity: 0.7
                  font.family: root.font
                  font.pixelSize: Style.font.caption
                }
              }
              Text {
                width: parent.width
                text: root.statusText + " · " + root.hintText
                textFormat: Text.PlainText
                color: root.fg
                opacity: 0.7
                font.family: root.font
                font.pixelSize: Style.font.caption
                elide: Text.ElideRight
              }
            }
            Button {
              id: closeButton
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              text: "Close"
              foreground: root.fg
              fontFamily: root.font
              fontSize: Style.font.bodySmall
              onClicked: root.close()
            }
          }
          PanelSeparator { foreground: root.fg }
        }

        // ---- the page list
        Column {
          id: nav
          anchors.top: header.bottom
          anchors.topMargin: Style.space(16)
          width: Style.space(126)
          spacing: Style.space(6)
          Repeater {
            model: root.pages
            Button {
              required property var modelData
              required property int index
              width: nav.width
              leftAlign: true
              text: modelData.label
              iconText: modelData.icon
              iconSize: Style.font.body
              selected: root.page === index
              hasCursor: root.cursorActive && root.inNav && root.page === index
              bordered: true
              foreground: root.fg
              fontFamily: root.font
              fontSize: Style.font.bodySmall
              onClicked: { root.showPage(index); root.inNav = true; root.cursorRow = 0; root.cursorCol = 0 }
            }
          }
        }

        // ---- the page (all six exist so the panel keeps the height of the tallest; one is visible)
        Flickable {
          id: pagesBox
          anchors.top: header.bottom
          anchors.topMargin: Style.space(16)
          anchors.left: nav.right
          anchors.leftMargin: Style.space(20)
          anchors.right: parent.right
          anchors.bottom: footer.top
          anchors.bottomMargin: Style.space(16)
          clip: true
          boundsBehavior: Flickable.StopAtBounds
          contentWidth: width
          readonly property var all: [homePage, characterPage, voicePage, listeningPage, brainPage, openPage]
          readonly property real tallest: Math.max.apply(null, all.map(p => p.implicitHeight))
          contentHeight: all[root.page].implicitHeight

          PageHome { id: homePage; p: root; width: parent.width; visible: root.page === 0 }
          PageCharacter { id: characterPage; p: root; width: parent.width; visible: root.page === 1 }
          PageVoice { id: voicePage; p: root; width: parent.width; visible: root.page === 2 }
          PageListening { id: listeningPage; p: root; width: parent.width; visible: root.page === 3 }
          PageBrain { id: brainPage; p: root; width: parent.width; visible: root.page === 4 }
          PageOpen { id: openPage; p: root; width: parent.width; visible: root.page === 5 }
        }

        // ---- footer
        Column {
          id: footer
          anchors.bottom: parent.bottom
          width: parent.width
          spacing: Style.space(10)
          PanelSeparator { foreground: root.fg }
          Item {
            width: parent.width
            implicitHeight: footerButtons.implicitHeight
            Choice {
              id: footerButtons
              width: parent.width - versionLabel.implicitWidth - Style.space(12)
              options: root.asOptions(root.footerActions)
              foreground: root.fg; fontFamily: root.font
              cursorIndex: root.has(root.footerRow) ? root.cursorCol : -1
              onPicked: function(v, i) { root.runAction(root.footerActions, i) }
              onHoveredIndex: function(i) { root.hover(root.footerRow, i) }
            }
            Text {
              id: versionLabel
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              text: root.alive ? "Jarvis is running" : root.serviceActive ? "Jarvis is starting" : "Jarvis is off"
              color: root.dim
              font.family: root.font
              font.pixelSize: Style.font.caption
            }
          }
        }
      }
    }
  }
}
