// Jarvis.app: the Mac launcher (v1.45 part 5, D305; plan docs/planning/platforms/03-macos.md §1).
//
// Built, signed and placed in ~/Applications by macos/launcher/build.py (python setup.py); never run from here.
// macOS gives the microphone, Accessibility and Screen Recording permissions to the app that starts a process,
// known by its signature. Python and Jarvis's code change with every update, this small app almost never, so it
// keeps the permissions for good. What it does:
//   - starts `.venv/bin/python main.py` (the project folder is in Contents/Resources/jarvis-root) and restarts it:
//     at once after exit code 75 (Jarvis asked to be restarted), after a crash with a growing pause, never after a
//     clean stop;
//   - a menu-bar icon showing Jarvis's state, and a menu: talk, stop, the web UI, the reader, start at login,
//     restart, quit;
//   - Jarvis's shortcuts as global hotkeys (RegisterEventHotKey: no Accessibility permission needed), read from
//     keys.json, which the daemon writes in its runtime folder;
//   - sleep and wake, sent to Jarvis (a Mac has no logind);
//   - Jarvis's notifications, from notify/*.json in the runtime folder, shown as "Jarvis";
//   - `--forget-login`: only leave the Login Items, for uninstall.sh.
// Everything else goes over jarvis.sock, one JSON object per line (jarvis/ipc/socket.py), like `run.py ctl`.
// Compiled in Swift 5 mode (build.py passes -swift-version 5): the globals below are used from the main thread only.

import AppKit
import Carbon.HIToolbox
import ServiceManagement
import UserNotifications

// ---------- where things are ----------

let restartCode: Int32 = 75  // the daemon exits with this to be started again (jarvis/services/controls.py)
let hotKeySignature: OSType = 0x4A52_5653  // "JRVS": marks Jarvis's own hotkeys

/// The project folder setup.py built this app from (Contents/Resources/jarvis-root).
func projectRoot() -> String {
    let file = Bundle.main.url(forResource: "jarvis-root", withExtension: nil)
    let text = file.flatMap { try? String(contentsOf: $0, encoding: .utf8) } ?? ""
    return text.trimmingCharacters(in: .whitespacesAndNewlines)
}

/// The runtime folder: $TMPDIR/jarvis, the folder jarvis/core/paths.py uses on a Mac (the child gets this TMPDIR).
func runtimeDir() -> URL {
    return URL(fileURLWithPath: NSTemporaryDirectory()).appendingPathComponent("jarvis")
}

/// One line in ~/Library/Logs/Jarvis/launcher.log, with the time: what the app did, for finding out why it didn't.
func note(_ text: String) {
    let folder = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Jarvis")
    try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
    let file = folder.appendingPathComponent("launcher.log")
    let line = Data("\(ISO8601DateFormatter().string(from: Date())) \(text)\n".utf8)
    if let handle = try? FileHandle(forWritingTo: file) {
        handle.seekToEndOfFile()
        handle.write(line)
        handle.closeFile()
    } else {
        try? line.write(to: file)
    }
}

// ---------- the socket ----------

/// A connected socket to jarvis.sock, or nil when Jarvis isn't listening.
func connectSocket() -> Int32? {
    let path = runtimeDir().appendingPathComponent("jarvis.sock").path
    let fd = socket(AF_UNIX, SOCK_STREAM, 0)
    if fd < 0 { return nil }
    var address = sockaddr_un()
    address.sun_family = sa_family_t(AF_UNIX)
    let capacity = MemoryLayout.size(ofValue: address.sun_path)
    guard path.utf8.count < capacity else { Darwin.close(fd); return nil }  // a Mac allows 104 bytes
    withUnsafeMutablePointer(to: &address.sun_path) { pointer in
        pointer.withMemoryRebound(to: CChar.self, capacity: capacity) { _ = strncpy($0, path, capacity - 1) }
    }
    let size = socklen_t(MemoryLayout<sockaddr_un>.size)
    let result = withUnsafePointer(to: &address) { pointer in
        pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(fd, $0, size) }
    }
    if result != 0 { Darwin.close(fd); return nil }
    return fd
}

/// Write one JSON object as one line. False when it couldn't be sent.
func writeLine(_ fd: Int32, _ message: [String: Any]) -> Bool {
    guard var data = try? JSONSerialization.data(withJSONObject: message) else { return false }
    data.append(0x0A)
    let bytes = data
    return bytes.withUnsafeBytes { raw in Darwin.write(fd, raw.baseAddress, raw.count) } == bytes.count
}

/// Call `line` with every JSON line read from the socket until it closes.
func readLines(_ fd: Int32, _ line: ([String: Any]) -> Void) {
    var buffer = Data()
    let size = 4096
    var chunk = [UInt8](repeating: 0, count: size)
    while true {
        let count = Darwin.read(fd, &chunk, size)
        if count <= 0 { return }  // closed (Jarvis stopped) or the time limit passed
        buffer.append(chunk, count: count)
        while let end = buffer.firstIndex(of: 0x0A) {
            let piece = buffer.subdata(in: buffer.startIndex..<end)
            buffer.removeSubrange(buffer.startIndex...end)
            if let object = (try? JSONSerialization.jsonObject(with: piece)) as? [String: Any] { line(object) }
        }
    }
}

/// Send one command to Jarvis in the background, like `run.py ctl <cmd>` (origin cli, as Linux's keys use).
/// The reply is read so Jarvis can finish the request, then dropped; `done` gets whether it was answered.
func send(_ cmd: String, _ args: [String: Any] = [:], done: ((Bool) -> Void)? = nil) {
    DispatchQueue.global().async {
        var answered = false
        if let fd = connectSocket() {
            var limit = timeval(tv_sec: 10, tv_usec: 0)  // a reply comes within 10 s, or it is given up
            setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &limit, socklen_t(MemoryLayout<timeval>.size))
            let request: [String: Any] = ["v": 1, "id": "launcher", "origin": "cli", "cmd": cmd, "args": args]
            if writeLine(fd, request) {
                readLines(fd) { reply in  // one reply is all: stop reading after it
                    answered = (reply["ok"] as? Bool) ?? false
                    _ = Darwin.shutdown(fd, SHUT_RD)
                }
            }
            Darwin.close(fd)
        }
        if let done = done { DispatchQueue.main.async { done(answered) } }
    }
}

// ---------- hotkeys (Carbon's RegisterEventHotKey) ----------

var hotKeyRefs: [EventHotKeyRef] = []
var hotKeyActions: [UInt32: (String, [String: Any])] = [:]  // hotkey id -> (command, its arguments)

/// One hotkey was pressed: send its command.
func hotKeyPressed(_ id: UInt32) {
    if let action = hotKeyActions[id] { send(action.0, action.1) }
}

/// Listen for Jarvis's hotkeys (once). The handler is a plain C function: it reaches the actions through globals.
func installHotKeyHandler() {
    var spec = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed))
    InstallEventHandler(GetApplicationEventTarget(), { _, event, _ in
        var hotKey = EventHotKeyID()
        let status = GetEventParameter(event, EventParamName(kEventParamDirectObject),
                                       EventParamType(typeEventHotKeyID), nil, MemoryLayout<EventHotKeyID>.size,
                                       nil, &hotKey)
        if status == noErr && hotKey.signature == hotKeySignature { hotKeyPressed(hotKey.id) }
        return noErr
    }, 1, &spec, nil, nil)
}

/// Register keys.json's shortcuts, replacing the ones registered before. Each entry: code (a Mac key code),
/// mods (command, option, control, shift), cmd and args. A key another app already holds is skipped.
func registerHotKeys(_ entries: [[String: Any]]) {
    for ref in hotKeyRefs { UnregisterEventHotKey(ref) }
    hotKeyRefs = []
    hotKeyActions = [:]
    let masks: [String: Int] = ["command": cmdKey, "option": optionKey, "control": controlKey, "shift": shiftKey]
    for (index, entry) in entries.enumerated() {
        guard let code = entry["code"] as? Int, let cmd = entry["cmd"] as? String else { continue }
        let mods = (entry["mods"] as? [String]) ?? []
        let flags = mods.reduce(0) { $0 | (masks[$1] ?? 0) }
        let id = EventHotKeyID(signature: hotKeySignature, id: UInt32(index + 1))
        var ref: EventHotKeyRef?
        if RegisterEventHotKey(UInt32(code), UInt32(flags), id, GetApplicationEventTarget(), 0, &ref) == noErr,
           let ref = ref {
            hotKeyRefs.append(ref)
            hotKeyActions[id.id] = (cmd, (entry["args"] as? [String: Any]) ?? [:])
        }
    }
}

// ---------- the app ----------

final class Launcher: NSObject, NSApplicationDelegate, UNUserNotificationCenterDelegate {
    lazy var statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)  // made at launch
    let stateLine = NSMenuItem(title: "Jarvis is starting", action: nil, keyEquivalent: "")
    let loginItem = NSMenuItem(title: "Start at login", action: #selector(Launcher.toggleLogin), keyEquivalent: "")
    var child: Process?
    var startedAt = Date()
    var pause: TimeInterval = 2  // the wait before a restart after a crash: 2 s, doubled up to 60 s
    var quitting = false
    var stopped = false  // Jarvis stopped on purpose (ctl shutdown): not restarted until you ask
    var keysStamp: Date?

    func applicationDidFinishLaunching(_ notification: Notification) {
        note("the Jarvis app started (pid \(ProcessInfo.processInfo.processIdentifier)), project: \(projectRoot())")
        // 1. the menu-bar icon and its menu
        buildMenu()
        show(state: "starting")
        statusItem.isVisible = true
        statusItem.autosaveName = "Jarvis"  // macOS remembers where you drag it in the menu bar
        note("menu-bar icon made (visible: \(statusItem.isVisible), image: \(statusItem.button?.image != nil))")
        // 2. notifications shown as Jarvis (macOS asks once)
        UNUserNotificationCenter.current().delegate = self
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        // 3. start at login, asked once; afterwards it is yours to switch in the menu or System Settings
        if !UserDefaults.standard.bool(forKey: "loginItemAsked") {
            try? SMAppService.mainApp.register()
            UserDefaults.standard.set(true, forKey: "loginItemAsked")
        }
        // 4. sleep and wake go to Jarvis, as logind's PrepareForSleep does on Linux
        let center = NSWorkspace.shared.notificationCenter
        center.addObserver(forName: NSWorkspace.willSleepNotification, object: nil, queue: .main) { _ in
            send("sleep_wake", ["state": "sleep"])
        }
        center.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { _ in
            send("sleep_wake", ["state": "wake"])
        }
        // 5. hotkeys, the state stream, the runtime folder's files, and Jarvis itself
        installHotKeyHandler()
        listen()
        Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.lookAtFiles() }
        startJarvis()
    }

    /// Opening Jarvis again while it runs (Spotlight, Finder, the Applications folder): its menu at the pointer.
    /// The way in when macOS hides the menu-bar icon (no room beside a MacBook's notch, or the Menu Bar settings).
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        note("opened again: the menu at the pointer")
        NSApp.activate(ignoringOtherApps: true)
        statusItem.menu?.popUp(positioning: nil, at: NSEvent.mouseLocation, in: nil)
        return false
    }

    // ---------- the menu ----------

    /// The menu: the state line, the commands, start at login, restart and quit.
    func buildMenu() {
        let menu = NSMenu()
        stateLine.isEnabled = false
        menu.addItem(stateLine)
        menu.addItem(NSMenuItem.separator())
        let commands: [(String, String, [String: Any])] = [
            ("Talk (again to send)", "talk", ["action": "toggle"]), ("Stop everything", "stop", [:]),
            ("Open the web UI", "open_ui", [:]), ("Open the reader", "reader", [:])]
        for (title, cmd, args) in commands {
            let item = NSMenuItem(title: title, action: #selector(runCommand(_:)), keyEquivalent: "")
            item.target = self
            item.representedObject = [cmd, args]
            menu.addItem(item)
        }
        menu.addItem(NSMenuItem.separator())
        loginItem.target = self
        menu.addItem(loginItem)
        let restart = NSMenuItem(title: "Restart Jarvis", action: #selector(restartJarvis), keyEquivalent: "")
        restart.target = self
        menu.addItem(restart)
        let quit = NSMenuItem(title: "Quit Jarvis", action: #selector(quitAll), keyEquivalent: "q")
        quit.target = self
        menu.addItem(quit)
        statusItem.menu = menu
    }

    /// The icon and the state line for one of Jarvis's states (jarvis/core/events.py STATES).
    func show(state: String) {
        let symbols = ["off": "circle.dashed", "starting": "hourglass", "idle": "waveform.circle",
                       "listening": "mic.circle.fill", "thinking": "ellipsis.circle", "working": "ellipsis.circle",
                       "speaking": "speaker.wave.2.circle", "confirm": "questionmark.circle",
                       "error": "exclamationmark.circle", "stopping": "hourglass"]
        let image = NSImage(systemSymbolName: symbols[state] ?? "waveform.circle", accessibilityDescription: "Jarvis")
        image?.isTemplate = true  // drawn in the menu bar's own colour, light or dark
        statusItem.button?.image = image
        statusItem.button?.title = image == nil ? "J" : ""
        stateLine.title = state == "off" ? "Jarvis is stopped" : "Jarvis: \(state)"
        loginItem.state = SMAppService.mainApp.status == .enabled ? .on : .off
    }

    @objc func runCommand(_ sender: NSMenuItem) {
        guard let pair = sender.representedObject as? [Any], let cmd = pair[0] as? String else { return }
        send(cmd, (pair[1] as? [String: Any]) ?? [:])
    }

    @objc func toggleLogin() {
        if SMAppService.mainApp.status == .enabled {
            try? SMAppService.mainApp.unregister()
        } else {
            try? SMAppService.mainApp.register()
        }
        loginItem.state = SMAppService.mainApp.status == .enabled ? .on : .off
    }

    @objc func restartJarvis() {
        // running: Jarvis restarts itself (it may say it's busy); stopped: started again now
        if child?.isRunning == true {
            send("restart")
        } else {
            stopped = false
            startJarvis()
        }
    }

    @objc func quitAll() {
        NSApp.terminate(nil)
    }

    // ---------- Jarvis itself ----------

    /// Start `.venv/bin/python main.py` in the project folder.
    func startJarvis() {
        let root = projectRoot()
        let process = Process()
        process.executableURL = URL(fileURLWithPath: root + "/.venv/bin/python")
        process.arguments = [root + "/main.py"]
        process.currentDirectoryURL = URL(fileURLWithPath: root)
        var environment = ProcessInfo.processInfo.environment
        environment["JARVIS_LAUNCHER"] = "1"  // Jarvis restarts itself through this app (exit code 75)
        environment["TMPDIR"] = NSTemporaryDirectory()  // the same runtime folder on both sides
        // an app gets a bare PATH: Homebrew's tools and Claude Code (~/.local/bin) wouldn't be found
        let home = FileManager.default.homeDirectoryForCurrentUser.path
        environment["PATH"] = "/opt/homebrew/bin:/usr/local/bin:\(home)/.local/bin:" +
            (environment["PATH"] ?? "/usr/bin:/bin:/usr/sbin:/sbin")
        process.environment = environment
        process.standardInput = FileHandle.nullDevice
        process.standardOutput = FileHandle.nullDevice  // Jarvis writes its own log (~/.jarvis/logs)
        process.standardError = errorLog()
        process.terminationHandler = { [weak self] ended in
            DispatchQueue.main.async { self?.ended(ended.terminationStatus, ended.terminationReason) }
        }
        do {
            try process.run()
            child = process
            startedAt = Date()
            note("Jarvis started (pid \(process.processIdentifier))")
        } catch {
            note("Jarvis couldn't start: \(error)")
            show(state: "error")
            stateLine.title = "Jarvis couldn't start: run python setup.py again"
        }
    }

    /// Python's own errors before Jarvis's log is open (a missing library, say): ~/Library/Logs/Jarvis.
    func errorLog() -> FileHandle {
        let folder = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Jarvis")
        try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let file = folder.appendingPathComponent("daemon-errors.log")
        FileManager.default.createFile(atPath: file.path, contents: nil)  // a fresh file at every start
        return (try? FileHandle(forWritingTo: file)) ?? FileHandle.nullDevice
    }

    /// Jarvis's process ended: start it again, now or after a pause, or leave it stopped.
    func ended(_ code: Int32, _ reason: Process.TerminationReason) {
        child = nil
        note("Jarvis ended (\(reason == .exit ? "exit code" : "signal") \(code))")
        if quitting { return }
        if reason == .exit && code == restartCode {  // jarvis restart, the web UI's Restart
            pause = 2
            startJarvis()
            return
        }
        if reason == .exit && code == 0 {  // stopped on purpose: the menu's Restart starts it again
            stopped = true
            show(state: "off")
            return
        }
        // a crash: like systemd's Restart=on-failure, with a growing pause (reset after a minute of running well)
        if Date().timeIntervalSince(startedAt) > 60 { pause = 2 }
        show(state: "error")
        DispatchQueue.main.asyncAfter(deadline: .now() + pause) { [weak self] in
            guard let self = self, !self.quitting, !self.stopped, self.child == nil else { return }
            self.startJarvis()
        }
        pause = min(pause * 2, 60)
    }

    /// Quit: stop Jarvis first (its one shutdown path, SIGTERM), wait up to 30 s, then quit.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        quitting = true
        guard let process = child, process.isRunning else { return .terminateNow }
        process.terminationHandler = { _ in
            DispatchQueue.main.async { NSApp.reply(toApplicationShouldTerminate: true) }
        }
        process.terminate()
        DispatchQueue.main.asyncAfter(deadline: .now() + 30) {
            if process.isRunning { kill(process.processIdentifier, SIGKILL) }
            NSApp.reply(toApplicationShouldTerminate: true)
        }
        return .terminateLater
    }

    // ---------- Jarvis's state ----------

    /// Follow Jarvis's state events on a thread of their own, connecting again whenever Jarvis restarts.
    func listen() {
        Thread.detachNewThread { [weak self] in
            while true {
                if let fd = connectSocket() {
                    if writeLine(fd, ["v": 1, "id": "watch", "origin": "cli", "cmd": "subscribe"]) {
                        readLines(fd) { event in
                            if let state = event["state"] as? String {
                                DispatchQueue.main.async { self?.show(state: state) }
                            }
                        }
                    }
                    Darwin.close(fd)
                }
                DispatchQueue.main.async {
                    guard let self = self else { return }
                    self.show(state: self.child?.isRunning == true ? "starting" : (self.stopped ? "off" : "error"))
                }
                Thread.sleep(forTimeInterval: 2)
            }
        }
    }

    // ---------- the runtime folder's files ----------

    /// Once a second: new shortcuts in keys.json are registered, and each notify/*.json is shown, then deleted.
    func lookAtFiles() {
        let keys = runtimeDir().appendingPathComponent("keys.json")
        let stamp = (try? FileManager.default.attributesOfItem(atPath: keys.path))?[.modificationDate] as? Date
        if let stamp = stamp, stamp != keysStamp, let data = try? Data(contentsOf: keys),
           let entries = (try? JSONSerialization.jsonObject(with: data)) as? [[String: Any]] {
            keysStamp = stamp
            registerHotKeys(entries)
        }
        let folder = runtimeDir().appendingPathComponent("notify")
        let files = (try? FileManager.default.contentsOfDirectory(at: folder, includingPropertiesForKeys: nil)) ?? []
        for file in files.filter({ $0.pathExtension == "json" }).sorted(by: { $0.path < $1.path }) {
            if let data = try? Data(contentsOf: file),
               let note = (try? JSONSerialization.jsonObject(with: data)) as? [String: Any] {
                notify(title: (note["title"] as? String) ?? "Jarvis", text: (note["text"] as? String) ?? "")
            }
            try? FileManager.default.removeItem(at: file)
        }
    }

    /// Show one notification as Jarvis.
    func notify(title: String, text: String) {
        let content = UNMutableNotificationContent()
        content.title = title
        content.body = text
        let request = UNNotificationRequest(identifier: UUID().uuidString, content: content, trigger: nil)
        UNUserNotificationCenter.current().add(request)
    }

    /// Show notifications even while the menu is open (the app counts as in front then).
    func userNotificationCenter(
        _ center: UNUserNotificationCenter, willPresent notification: UNNotification,
        withCompletionHandler completionHandler: @escaping (UNNotificationPresentationOptions) -> Void
    ) {
        completionHandler([.banner, .sound])
    }
}

// ---------- start ----------

// uninstall.sh (v1.45 part 6): `Jarvis --forget-login` takes Jarvis out of the Login Items and ends. Only the app
// itself can unregister its own SMAppService item, so the uninstaller runs it this way before deleting it.
if CommandLine.arguments.contains("--forget-login") {
    try? SMAppService.mainApp.unregister()
    exit(0)
}

let app = NSApplication.shared
let launcher = Launcher()
app.delegate = launcher
app.setActivationPolicy(.accessory)  // menu bar only (LSUIElement says the same)
app.run()
