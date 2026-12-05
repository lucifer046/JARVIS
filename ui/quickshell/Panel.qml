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
//   click        the panel (D202's design): a header (name, RAM, the status once), the pages on the left, the page
//                on the right, and a footer of icon buttons over a line of keys:
//                  Home        the live character (click it to talk) with your words as you speak, Yes/No, the
//                              Today block (work, study and its pace, focus, held, next deadline, agents:
//                              TodayCard.qml), the switches, the last exchange
//                  Speaking up speak up by itself, the 22 kinds in groups, the study goal (PageSpeaking.qml)
//                  Character   Jarvis / Panda / Owl / Penguin, bubble, sleep animation, calm, show in
//                              screen shares, fade, size
//                  Voice       the 10 voices (click = sample), speed, quality; push-to-talk / hands-free, enrolment,
//                              follow-up seconds, speech engine
//                  Brain       model, effort, manner, window pictures, safety level, who can answer, today
//                  Phone       phone access, pairing a phone by QR, the paired phones (PagePhone.qml)
//                footer, wide named buttons: on/off (the systemd user service "jarvis"), restart, the web UI, the
//                log, History, Memory, Settings
//   bar icon     the character; a small number when something waits for you (held things, an agent waiting),
//                a thin line under it while a focus session runs
//   right-click  open the full web UI (the owner's choice)
//   omarchy-shell jarvis.assistant toggle      opens or closes the panel (for a key)
//
// Keys (Auren's): arrows or hjkl. Up/down on the pages changes page; right (or Enter) goes into the
// page, left from its first column comes back. In a page, up/down moves between rows, left/right between
// buttons or along a slider; Enter acts, Esc closes, Tab goes to the next bar panel. D202's shortcuts, from
// anywhere in the panel: t talk, f focus on / off, y / n answer, s stop, m say what was held, 1-6 the pages.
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
  // D202: secondary text as the main colour at 72 %, readable on dark and light themes (darker() was too faint)
  readonly property color dim: Qt.rgba(fg.r, fg.g, fg.b, 0.72)
  readonly property bool reducedMotion: Style.reduceMotion   // Omarchy's: off with Hyprland's animations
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
  // D202: the bar tooltip's second line: today's work and study, and what waits
  readonly property string tipToday: !glance || !alive ? "" : "\n" + "work " + hm(glance.day.work_s) + " · study "
    + hm(glance.day.study_s) + (glance.study ? " of " + hm(glance.study.goal_s) : "")
    + (focusLeft > 0 ? " · focus " + hm(focusLeft) + " left" : "") + (heldCount > 0 ? " · " + heldCount + " held" : "")
  readonly property string hintText: !alive ? (serviceActive ? "Loading the voice" : "Click Jarvis or turn it on to start")
                                   : mood === "listening" ? "Super+Z or a click to send"
                                   : busy ? "Click Jarvis or press s to stop"
                                   : "Super+Z, t or a click to talk" + (jarvis.handsFree ? " · or say \"Jarvis\"" : "")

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
  // D202: the Today block and the bar icon's badge: the daemon's `panel` command, every 10 s while the panel is
  // open and every 30 s while it is closed (the badge), only while Jarvis runs
  property var glance: null
  function refreshGlance() { jarvis.request("panel", {}, function(ok, r) { if (ok) root.glance = r }) }
  Timer { interval: root.opened ? 10000 : 30000; running: root.alive; repeat: true; triggeredOnStart: true
          onTriggered: root.refreshGlance() }
  readonly property int heldCount: glance ? glance.held || 0 : 0
  readonly property int agentsWaiting: glance ? (glance.agents || []).filter(a => a.status === "blocked").length : 0
  readonly property int focusMinutes: Number(conf("proactive.focus_minutes", 45))
  // a clock for the countdowns (focus, the follow-up window): ticks only while one runs or the panel is open
  property double nowMs: Date.now()
  Timer { interval: root.jarvis.followUntil > root.nowMs ? 250 : 1000; repeat: true
          running: root.opened || (root.glance && root.glance.focus_until > 0) || root.jarvis.followUntil > 0
          onTriggered: root.nowMs = Date.now() }
  readonly property real focusLeft: glance && glance.focus_until ? Math.max(0, glance.focus_until - nowMs / 1000) : 0
  readonly property real followLeft: Math.max(0, (jarvis.followUntil - nowMs) / 1000)
  function hm(seconds) {      // 7800 -> "2h 10m", 2400 -> "40m", 30 -> "0m"
    var m = Math.floor((seconds || 0) / 60), h = Math.floor(m / 60)
    return h > 0 ? h + "h" + (m % 60 ? " " + (m % 60) + "m" : "") : m + "m"
  }
  function toggleFocus() {    // focus.start / focus.stop through the gate, like saying it
    if (!alive) return
    var stop = focusLeft > 0
    jarvis.request("do", { kind: stop ? "focus.stop" : "focus.start", args: stop ? {} : { minutes: focusMinutes } },
                   function() { root.refreshGlance() })
  }
  function sayHeld() { if (alive) jarvis.request("held", {}, function() { root.refreshGlance() }) }

  function refresh() {
    refreshGlance()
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
    speed: { key: "voice.speed", min: 0.8, max: 1.4, step: 0.05,
      value: () => Number(root.conf("voice.speed", 1)) },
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

  // ---------- Speaking up (D202): the kinds in the phone's groups, the study goal's choices ----------
  readonly property var speakingGroups: [
    { title: "EVERY DAY", kinds: [{ kind: "greeting", label: "Greeting" }, { kind: "welcome", label: "Welcome back" },
      { kind: "break", label: "Breaks" }, { kind: "late", label: "Late nights" }, { kind: "failing", label: "Failures" },
      { kind: "system", label: "Battery, disk, heat" }, { kind: "habit", label: "Habits" }] },
    { title: "WATCHING FOR YOU", kinds: [{ kind: "messages", label: "Important messages" }, { kind: "agents", label: "Coding agents" },
      { kind: "jobs", label: "Downloads, installs" }, { kind: "health", label: "Jarvis's health" }, { kind: "security", label: "Security" }] },
    { title: "THE DAY AHEAD", kinds: [{ kind: "deadline", label: "Deadlines" }, { kind: "calendar", label: "Lectures, meetings" },
      { kind: "study", label: "Study push", tip: "Behind your study goal: a push with focus offered" }] },
    { title: "LOOKING AFTER YOU", kinds: [{ kind: "sleep", label: "Sleep" }, { kind: "care", label: "Meals, eyes" },
      { kind: "review", label: "Weekly review" }, { kind: "leaving", label: "Before you leave" },
      { kind: "presence", label: "Leaving, arriving", tip: "Your phone on the home Wi-Fi" }] },
    { title: "SUGGESTIONS", kinds: [{ kind: "routine", label: "Routines" },
      { kind: "screen", label: "Errors on screen", tip: "Reads a terminal or editor showing an error" }] }
  ]
  readonly property var goalPresets: [0, 60, 120, 180, 240, 360]
  function kindOn(kind) { return (conf("proactive.kinds", []) || []).indexOf(kind) >= 0 }
  function toggleKind(kind) {   // the whole list goes back, one kind more or less
    var list = (conf("proactive.kinds", []) || []).filter(k => k !== kind)
    if (!kindOn(kind)) list.push(kind)
    set("proactive.kinds", list)
  }

  // ---------- the choices (rows of buttons: { value, label, icon?, tip?, run?, on?, enabled? }) ----------
  readonly property var quickActions: [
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
    { label: "Stop", icon: "󰓛", tip: "Stop listening, thinking or talking (s)", enabled: alive, run: () => jarvis.send("cancel") }
  ]
  readonly property var characterActions: [
    { label: place.hidden ? "Show" : "Hide", icon: "󰈈", tip: "Show or hide the character", run: () => overlay(["toggle"]) },
    { label: "Reset place", icon: "󰦛", tip: "Back to the bottom-right corner", run: () => overlay(["reset"]) },
    { label: "Poke", icon: "󰏩", tip: "Say hi", run: () => overlay(["poke"]) }
  ]
  // companion.size (D167): the same three sizes as the web UI's Settings
  readonly property var sizes: [{ value: "small", label: "Small" }, { value: "medium", label: "Medium", tip: "The default" },
                                { value: "large", label: "Large" }]
  // D237: Quality is Supertonic's; a weak PC's Phonon voice has one quality, shown as a single choice that changes
  // nothing (the row stays, so the keyboard rows keep their places)
  readonly property bool phonon: conf("voice.engine", "auto") === "phonon"
  readonly property var qualities: phonon ? [
    { value: String(conf("voice.steps", 8)), label: "Phonon", tip: "This computer's lighter voice: no quality setting" }
  ] : [  // the voice's steps (D227)
    { value: "2", label: "Fast", tip: "2 steps: least CPU" }, { value: "4", label: "Balanced", tip: "4 steps" },
    { value: "8", label: "Best", tip: "8 steps: clearest, more CPU (the default)" }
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
  // D202: the old Open page's buttons; 2026-12-01: wide rectangles with the icon and its name, 4 to a row (the
  // owner couldn't tell small icon squares apart without hovering each one)
  readonly property var footerActions: [
    { label: jarvisOn ? "Turn off" : "Turn on", icon: "󰐥", tip: jarvisOn ? "Turn Jarvis off" : "Turn Jarvis on",
      on: jarvisOn, enabled: !switching, run: () => turnOn(!jarvisOn) },
    { label: "Restart", icon: "󰜉", tip: "Restart Jarvis", enabled: jarvisOn && !switching, run: restart },
    { label: "Web UI", icon: "󰖟", tip: "Open the full web UI", enabled: alive, run: () => openUi("") },
    { label: "Log", icon: "󰦪", tip: "Jarvis's log", run: openLog },
    { label: "History", icon: "󰋚", tip: "Everything you asked", enabled: alive, run: () => openUi("history") },
    { label: "Memory", icon: "󰧑", tip: "What Jarvis remembers", enabled: alive, run: () => openUi("memory") },
    { label: "Settings", icon: "󰒓", tip: "All settings, in the web UI", enabled: alive, run: () => openUi("settings") }
  ]
  function asOptions(list) {
    return list.map((a, i) => ({ value: String(i), label: a.label, icon: a.icon, tip: a.tip || "", enabled: a.enabled, on: a.on }))
  }
  function runAction(list, i) { var a = list[i]; if (a && a.enabled !== false) a.run() }

  // ---------- pages and the keyboard cursor ----------
  readonly property var pages: [
    { label: "Home", icon: "󰋜" }, { label: "Speaking up", icon: "󰍡" }, { label: "Character", icon: "󰚩" },
    { label: "Voice", icon: "󰗋" }, { label: "Brain", icon: "󰧑" }, { label: "Phone", icon: "󰄜" }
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
    if (page === 1) return [{ n: 2, act: c => set("routines.proactive", c === 0) }]
      .concat(speakingGroups.map(g => ({ n: g.kinds.length, act: c => toggleKind(g.kinds[c].kind) })))
      .concat([{ n: goalPresets.length, act: c => set("worktime.study_goal_minutes", goalPresets[c]) }])
    if (page === 2) return [
      { n: characters.length, act: c => pickCharacter(characters[c].kind) },
      { n: 1, act: () => togglePref("bubble") }, { n: 1, act: () => togglePref("sleep_animation") },
      { n: 1, act: () => togglePref("voice_follows") }, { n: 1, act: () => togglePref("calm") },
      { n: 1, act: () => togglePref("show_in_shares") },
      { n: 1, adjust: dx => nudge("opacity", dx) }, { n: sizes.length, act: c => set("companion.size", sizes[c].value) },
      { n: characterActions.length, act: c => runAction(characterActions, c) }]
    if (page === 3) return [
      { n: voices.length, act: c => { set("voice.name", voices[c]); jarvis.send("audition", { voice: voices[c] }) } },
      { n: 1, act: () => jarvis.send("audition", { voice: jarvis.voice }) },
      { n: 1, adjust: dx => nudge("speed", dx) },
      { n: qualities.length, act: c => { if (!phonon) set("voice.steps", Number(qualities[c].value)) } },
      { n: 2, act: c => jarvis.send("handsfree", { on: c === 1 }) },
      { n: 1, act: () => enrol() },
      { n: followChoices.length, act: c => set("handsfree.follow_up_s", Number(followChoices[c].value)) },
      { n: engines.length, act: c => set("stt.engine", engines[c].value) }]
    if (page === 5) return phonePage.rows  // 2026-12-01: phone access, pairing, the paired phones (PagePhone.qml)
    if (page === 4) return [
      { n: models.length, act: c => set("brain.model", models[c].value) },
      { n: efforts.length, act: c => set("brain.effort", efforts[c].value) },
      { n: manners.length, act: c => set("brain.persona", manners[c].value) },
      { n: pictures.length, act: c => set("privacy.screen_to_cloud", pictures[c].value) },
      { n: safeties.length, act: c => jarvis.send("level", { level: safeties[c].value }) }]
    // Home: the character, [Yes/No], focus, [held], the switches (PageHome.qml's rows, in this order)
    return [{ n: 1, act: () => talk() }]
      .concat(awaiting ? [{ n: 2, act: c => answer(c === 0) }] : [])
      .concat(alive ? [{ n: 1, act: () => toggleFocus() }] : [])
      .concat(alive && heldCount > 0 ? [{ n: 1, act: () => sayHeld() }] : [])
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
  // D202's letters, from anywhere in the panel (h j k l and x are the kit's own keys, so not used here)
  function shortcut(key) {
    if (key >= "1" && key <= String(pages.length)) { showPage(Number(key) - 1); inNav = true; cursorActive = true; return }
    switch (key) {
      case "t": talk(); break
      case "f": toggleFocus(); break
      case "s": if (alive) jarvis.send("cancel"); break
      case "m": sayHeld(); break
      case "y": if (awaiting) answer(true); break
      case "n": if (awaiting) answer(false); break
    }
  }

  // ---------- the bar icon ----------
  implicitWidth: button.implicitWidth
  implicitHeight: button.implicitHeight

  BarIconButton {
    id: button
    anchors.fill: parent
    bar: root.bar
    tooltipText: root.opened ? "" : "Jarvis: " + root.statusText + root.tipToday
    iconComponent: Component { BarIcon { p: root; foreground: button.foreground } }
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
      onTextKey: function(text, modifiers) { if (!modifiers) root.shortcut(text.toLowerCase()) }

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
            implicitHeight: Math.max(title.implicitHeight, chip.implicitHeight)
            Row {
              spacing: Style.space(8)
              anchors.verticalCenter: parent.verticalCenter
              Text { id: title; text: "Jarvis"; color: root.fg; font.family: root.font; font.pixelSize: Style.font.title; font.bold: true }
              Text {  // RAM in use: MB below 1 GB, GB with one decimal above
                visible: root.alive && root.ramMb > 0
                anchors.baseline: title.baseline
                text: (root.ramMb < 1024 ? root.ramMb + " MB" : (root.ramMb / 1024).toFixed(1) + " GB") + " RAM"
                color: root.dim
                font.family: root.font
                font.pixelSize: Style.font.caption
              }
            }
            StatusChip {   // D202: the status, once
              id: chip
              p: root
              anchors.right: parent.right
              anchors.verticalCenter: parent.verticalCenter
              maxWidth: parent.width - title.implicitWidth - Style.space(90)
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

        // ---- the page (all five exist so the panel keeps the height of the tallest; one is visible)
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
          readonly property var all: [homePage, speakingPage, characterPage, voicePage, brainPage, phonePage]
          readonly property real tallest: Math.max.apply(null, all.map(p => p.implicitHeight))
          contentHeight: all[root.page].implicitHeight

          PageHome { id: homePage; p: root; width: parent.width; visible: root.page === 0 }
          PageSpeaking { id: speakingPage; p: root; width: parent.width; visible: root.page === 1 }
          PageCharacter { id: characterPage; p: root; width: parent.width; visible: root.page === 2 }
          PageVoice { id: voicePage; p: root; width: parent.width; visible: root.page === 3 }
          PageBrain { id: brainPage; p: root; width: parent.width; visible: root.page === 4 }
          PagePhone { id: phonePage; p: root; width: parent.width; visible: root.page === 5 }
        }

        // ---- footer
        Column {
          id: footer
          anchors.bottom: parent.bottom
          width: parent.width
          spacing: Style.space(10)
          PanelSeparator { foreground: root.fg }
          Choice {   // D202: the footer's buttons, wide rectangles 4 to a row
            id: footerButtons
            width: parent.width
            columns: 4
            options: root.asOptions(root.footerActions)
            foreground: root.fg; fontFamily: root.font
            cursorIndex: root.has(root.footerRow) ? root.cursorCol : -1
            onPicked: function(v, i) { root.runAction(root.footerActions, i) }
            onHoveredIndex: function(i) { root.hover(root.footerRow, i) }
          }
          Text {     // D202: the keys, like a terminal program's bottom line
            width: parent.width
            text: "hjkl move · ⏎ select · t talk · f focus · " + (root.awaiting ? "y/n answer · " : "") + "s stop · "
                  + (root.heldCount > 0 ? "m held · " : "") + "1-" + root.pages.length + " pages · esc"
            color: root.dim
            font.family: root.font
            font.pixelSize: Style.font.caption
            elide: Text.ElideRight
          }
        }
      }
    }
  }
}
