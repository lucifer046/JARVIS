// JarvisLink: the companion's and the bar panel's connection to the Jarvis daemon (jarvis.sock).
//
// Two connections, as the protocol wants (jarvis/ipc/socket.py):
//   events   - sends one "subscribe" request, then only receives events (a snapshot first)
//   commands - sends requests ("talk", "cancel" …); request() also gets the reply back (the panel's
//              settings, brains and today's numbers), send() ignores it
// Both reconnect every 2 s while Jarvis isn't running, so the UI never needs restarting.
// The state is shown by revision number: an older revision than the one on screen is ignored.
import QtQuick
import Quickshell
import Quickshell.Io

Item {
  id: link

  // ---- what the UI binds to
  property bool alive: events.connected        // daemon reachable
  property string status: "off"                 // off / idle / listening / thinking / speaking / …
  property string reason: ""
  property int rev: -1
  property string partial: ""                   // live transcript while you speak
  property string heard: ""                     // what Jarvis heard (final)
  property string caption: ""                   // what Jarvis is saying now
  property real level: 0                        // loudness 0..1 while Jarvis speaks
  property bool muted: false
  property bool standby: false  // "go to sleep": answers when asked, never speaks on its own
  property string safetyLevel: "task"
  property bool handsFree: false                // hands-free: the mic stays open (a marker on the character)
  property double followUntil: 0                // the follow-up window is open until this time (ms), 0 = closed
  property int followSeconds: 0                 // its length, for the countdown bar
  property bool strangerVoice: false            // the last hands-free command wasn't your voice (shown briefly)
  property int mishapCount: 0                   // counts up on every mishap (the character crashes its head) ...
  property string mishapKind: ""                // ... and says which: unheard, refused or failed
  property int angryCount: 0                    // D269: counts up when the character should be angry ...
  property string angryWhy: ""                  // ... and why: blocked (a dangerous command) or security (an alert)
  property bool dictating: false                // typing what you say (v1.13)
  property bool cameraOn: false                 // the hand-gesture camera is on (v1.27: the privacy indicator)
  property string answering: ""                 // the model brain answering now: claude, sonnet, groq, local
  property string doing: ""                     // the action running now, in words ("open firefox")
  property bool mouse: false                    // … and it uses the mouse (the pointer pose)
  property string voice: ""                     // voice.name
  property string name: "Jarvis"                // v1.42 (D274): what the assistant is called (assistant.name)
  property bool enrolled: false                 // your voice is enrolled (the speaker check is on)
  property var prefs: ({})                      // the [companion] settings (character, bubble, fade …)
  property var questions: []                    // open yes/no questions: [{token, question}], newest last
  property var pairing: null                    // a phone sent its pairing code: {device_id, name, model, check} (Phone page)
  readonly property var question: questions.length ? questions[questions.length - 1] : null
  property double lastActivity: Date.now()      // for fading when idle
  // D244: the GitHub update (the panel's Check for update / Install update button); `update` is the `updates`
  // command's status: {ok, why, behind, version, new_version, count, …} (update.py's)
  property var update: ({})
  property bool updateChecking: false
  property bool updateAsked: false              // checked by hand: the button says "Up to date" or "Can't update"
  readonly property bool updateReady: !!update.ok && update.behind > 0
  readonly property string updateLabel: updateChecking ? "Checking…" : updateReady ? "Install update"
                                        : updateAsked ? (update.ok ? "Up to date" : "Can't update") : "Check for update"
  readonly property string updateTip: updateReady
    ? "Version " + (update.new_version || "new") + " is ready (" + (update.count || update.behind)
      + " changes): install it, " + name + " restarts in a minute or two"
    : updateAsked && !update.ok ? "Can't update here: " + (update.why || "unknown")
    : updateAsked ? name + " " + (update.version || "") + " is up to date" : "Look for a new " + name + " version on GitHub"

  signal settingChanged(string key)              // any setting changed (the panel reloads its settings)
  signal readerShow(bool toggle)                 // D229: open the Quickshell answer reader; toggle (D236): or close
  signal readerChat()                            // D234: a follow-up in the reader moved on (it asks reader_live)
  signal readerListen(var e)                     // D235: the reader's mic opened, or ended with words (or why not)

  // JARVIS_SOCKET: a fake Jarvis for usertests/companion.py (the gallery-free checks); normally unset
  readonly property string socketPath: Quickshell.env("JARVIS_SOCKET") || Quickshell.env("XDG_RUNTIME_DIR") + "/jarvis/jarvis.sock"
  property int nextId: 1
  property var waiting: ({})                    // request id -> callback(ok, result)

  // Send one command, e.g. send("talk", {action: "toggle"}). The reply is ignored.
  function send(cmd, args) { request(cmd, args, null) }

  // Send one command and call done(ok, result) with the reply (result is the error text when !ok).
  function request(cmd, args, done) {
    if (!commands.connected) { if (done) done(false, name + " isn't running"); return }
    var id = "qs-" + (nextId++)
    if (done) waiting[id] = done
    commands.write(JSON.stringify({v: 1, id: id, origin: "overlay", cmd: cmd, args: args || {}}) + "\n")
    commands.flush()
  }

  // A reply on the commands connection -> the callback that asked for it.
  function replied(line) {
    var r
    try { r = JSON.parse(line) } catch (error) { return }
    var done = waiting[r.id]
    if (!done) return
    delete waiting[r.id]
    done(!!r.ok, r.ok ? r.result : r.error)
  }

  // Change a setting (same as the web UI): set("companion.character", "panda").
  function set(key, value) { send("set", {key: key, value: value}) }
  // v1.42 (D274): "Jarvis" in a sentence said as the assistant's own name; never in a path or a command
  // ("~/.jarvis", "jarvis doctor" are lowercase) and never "Jarvis app" (the phone app keeps its name)
  function named(text) {
    var words = String(text === undefined || text === null ? "" : text)
    if (name === "Jarvis") return words
    return words.replace(/(^|[^\w.\/~-])Jarvis(?![\w\/]| app\b|\.\w)/g, function(m, before) { return before + name })
  }

  // D244: where this install stands. fetch=false (the panel opens): instant, from what the last check (every 6 h,
  // or by hand) brought from GitHub; fetch=true (the button): asks GitHub now, a few seconds.
  function checkUpdate(fetch) {
    if (updateChecking) return
    updateChecking = fetch
    request("updates", {check: fetch}, function(ok, r) {
      updateChecking = false
      if (ok) update = r.status || ({})
      else if (fetch) update = ({why: String(r)})    // e.g. "Jarvis isn't running"
      if (fetch) updateAsked = true
    })
  }

  // D244: install the ready update through the safety gate, like saying "update Jarvis": at "task" and "ask"
  // Jarvis asks first (the question shows on Home), at "free" it counts down. Jarvis restarts once it is in.
  // v1.40 (D272): the click on Install is the yes: installs and restarts Jarvis by itself, no second question
  function installUpdate() { send("update_install", {}) }

  // Answer the newest open question (the overlay's Yes/No buttons).
  function answer(yes) {
    if (question) send("answer", {token: question.token, yes: yes})
  }

  // One event from the daemon -> properties above.
  function handle(line) {
    var e
    try { e = JSON.parse(line) } catch (error) { return }
    if (e.event === undefined) return                     // the reply to "subscribe"
    lastActivity = Date.now()
    if (e.event === "setting") settingChanged(e.key)
    if (e.event === "reader_show") readerShow(!!e.toggle)   // a full answer, "show the answer", the reader key (D229)
    if (e.event === "reader_chat") readerChat()          // a follow-up's reply grew, ended or failed (D234)
    if (e.event === "reader_listen") readerListen(e)     // the reader's mic: listening, done, cancelled, failed (D235)
    if (e.event === "snapshot") {                          // (re)connected: trust it fully
      rev = e.rev; status = e.state; reason = e.reason || ""; muted = !!e.muted; standby = !!e.standby
      handsFree = !!e.hands_free; dictating = !!e.dictating; answering = e.answering || ""; cameraOn = !!e.camera
      voice = e.voice || ""; enrolled = !!e.voice_enrolled; prefs = e.companion || ({})
      name = e.assistant_name || "Jarvis"
      partial = ""; level = 0; doing = ""
      safetyLevel = e.safety_level || "task"
      questions = (e.questions || []).map(q => ({token: q.token, question: q.question}))
    } else if (e.event === "state") {
      if (e.rev <= rev) return                            // older than what we show
      rev = e.rev; status = e.state; reason = e.reason || ""
      if (status === "listening") { partial = ""; heard = ""; caption = "" }
      if (status === "idle") { level = 0; doing = ""; answering = "" }
    } else if (e.event === "partial") {
      partial = e.text
    } else if (e.event === "heard") {
      heard = e.text || "(nothing heard)"; partial = ""
    } else if (e.event === "turn") {
      if (heard === "") heard = e.text                    // typed requests show too
    } else if (e.event === "caption") {
      caption = e.part > 0 ? caption + " " + e.text : e.text
    } else if (e.event === "phone_pairing") {           // v1.28: both screens show the same 6 digits; you confirm
      pairing = {device_id: e.device_id, name: e.name || "", model: e.model || "", check: e.check || ""}
    } else if (e.event === "update_waiting") {          // F88: newer code on disk is used only after a restart
      caption = "I was updated. Say \"restart yourself\" to use the new code."
    } else if (e.event === "level") {
      level = e.value
    } else if (e.event === "setting" && e.key === "muted") {
      muted = !!e.value
    } else if (e.event === "setting" && e.key === "standby") {
      standby = !!e.value
    } else if (e.event === "setting" && e.key === "safety.level") {
      safetyLevel = e.value
    } else if (e.event === "setting" && e.key === "hands_free") {
      handsFree = !!e.value; if (!handsFree) followUntil = 0
    } else if (e.event === "setting" && e.key === "camera") {
      cameraOn = !!e.value
    } else if (e.event === "setting" && e.key === "dictating") {
      dictating = !!e.value
    } else if (e.event === "setting" && e.key === "voice.name") {
      voice = e.value
    } else if (e.event === "setting" && e.key === "assistant.name") {
      name = e.value || "Jarvis"
    } else if (e.event === "setting" && String(e.key).indexOf("companion.") === 0) {
      var p = Object.assign({}, prefs); p[e.key.slice(10)] = e.value; prefs = p   // a new object: bindings update
    } else if (e.event === "doing") {
      doing = e.text || ""; mouse = /^(mouse\.|screen\.click)/.test(e.kind || "")
    } else if (e.event === "brain") {
      answering = e.name || ""
    } else if (e.event === "follow_up") {
      followSeconds = e.seconds; followUntil = e.seconds > 0 ? Date.now() + e.seconds * 1000 : 0
    } else if (e.event === "speaker") {
      strangerVoice = true; strangerTimer.restart()
    } else if (e.event === "mishap") {
      mishapKind = e.kind || "failed"; mishapCount += 1
    } else if (e.event === "angry") {
      angryWhy = e.why || "blocked"; angryCount += 1
    } else if (e.event === "confirm") {
      questions = questions.concat([{token: e.token, question: e.question}])
    } else if (e.event === "confirm_done") {
      questions = questions.filter(q => q.token !== e.token)
    }
  }

  Socket {
    id: events
    path: link.socketPath
    connected: true
    parser: SplitParser { onRead: data => link.handle(data) }
    onConnectionStateChanged: {
      if (connected) {
        write(JSON.stringify({v: 1, id: "qs-events", origin: "overlay", cmd: "subscribe"}) + "\n")
        flush()
      } else {
        link.status = "off"; link.rev = -1; link.level = 0
      }
    }
  }

  Socket {
    id: commands
    path: link.socketPath
    connected: true
    parser: SplitParser { onRead: data => link.replied(data) }
    onConnectionStateChanged: if (!connected) link.waiting = ({})   // those replies will never come
  }

  Timer { id: strangerTimer; interval: 6000; onTriggered: link.strangerVoice = false }

  Timer {  // reconnect while Jarvis is down (cheap: one attempt every 2 s)
    interval: 2000
    repeat: true
    running: !events.connected || !commands.connected
    onTriggered: {
      if (!events.connected) events.connected = true
      if (!commands.connected) commands.connected = true
    }
  }
}
