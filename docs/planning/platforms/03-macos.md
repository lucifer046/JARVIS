# P3 — macOS

Part of [the platforms plan](README.md). **Status: being built as v1.45 (D303, from 2026-12-11), on the branch
`platforms-macos`; parts in §0.** Needs [P0](00-desktop-layer.md) only: P1 and P2 come later, each on its own
(the owner, 2026-12-11: "P1 is individual, P2 is individual, P3 is completely individual").

**In one sentence:** Jarvis runs on macOS 13 or newer (Apple Silicon and Intel) as a small menu-bar app that you
start like any app, signed with a certificate made on your own Mac (no paid Apple account), with a Mac backend for
windows, typing, the screen and the system.

| | |
|---|---|
| **Size** | ~2,700-3,300 new lines (about 250 of them Swift for the launcher), ~100 changed (only inside P0's doors; their callers don't change) |
| **New files** | `macos/launcher/` (`main.swift`, `Info.plist`; a new top-level folder, so a decision is recorded, AGENTS §3), `jarvis/hands/macos.py`, `jarvis/hands/macos_system.py` |
| **New dependencies** | PyObjC (`pyobjc-framework-Quartz`, `-ApplicationServices`, `-Cocoa`, `-CoreAudio`), installed **only on a Mac** (a platform marker in `pyproject.toml`); Homebrew tools `blueutil` and `switchaudio-osx`; Apple's free Command Line Tools (for `swiftc`) |
| **Visible change on Arch** | none: nothing Mac-only is imported or installed on Linux |
| **Tested on** | friends' Macs from a branch on GitHub (§8; the owner has no Mac), plus GitHub's `macos-latest` runner |

---

## 0. Implementation plan (v1.45, D303)

### 0.1 What changes because P3 comes before P1 and P2

P3 was planned as the last of three steps; it now comes straight after P0. Nothing blocks it, but four things the
plan expected from P1 and P2 are built here first, and later steps reuse them:

| Piece | Planned in | Built in P3 as | Later |
|---|---|---|---|
| `install.sh` choosing its path by package manager | P1 | the branching, with the existing Arch path and a new `brew` path | P1 adds `apt` beside them |
| The browsers' folders (planned as `chrome_dir()` / `native_hosts_dirs()`) | P0 / P1 | `paths.browser_dir()` and `paths.hosts_dir()` in `core/paths.py` (the one path resolver; standard library, so `setup.py` can use them), with the Linux and Mac folders | P1 writes the host files for Chromium and Brave too |
| The talk keys' writer (`shortcuts._writer()`) | P0 / P1 | a choice: Hyprland's `keys.lua` (as today) or the launcher's hotkeys | P1 adds `hyprland.conf`, P2 `gsettings` |
| A desktop with no overlays: the web reader, and you choose in the screen-share dialog | P2 | a `can("overlay")` / `can("share_picker")` path in the reader and in `browser/share.py` | P2 reuses it |

**The doors P0 left out on purpose** (v1.44: "an empty choice point now would be code nobody runs") are made in
P3, each with a Linux branch that is today's code untouched: the system tools in `media.py`, `system.py` and
`audio/devices.py`; apps in `apps.py`; the keyring in `core/config.py`; the CPU and memory reading in
`tts/engine.py`. The Mac is also the first desktop that isn't Hyprland, so a few lines of `desktop.py` and its callers
may change shape where Hyprland's way was taken for granted; each such change keeps Arch's behaviour, and its tests
say so.

### 0.2 Rules for the whole step

1. **Branch `platforms-macos`, never `main`** (§8). It is merged into `v1` and `main` only when two testers pass.
   *Changed by the owner on 2026-12-12 (D307): merged into `main` for one or two days of Mac testing before the
   next release; Linux installs are not touched, because updates come only from published releases (D280).*
2. **Arch is untouched:** every Mac line is behind `platform.system() == "macos"` or the `macos` backend, and Mac
   libraries are imported only on a Mac. The full suite passes on Arch after every part; the Hyprland backend test
   stays.
3. **Testable without a Mac:** every call into macOS (PyObjC, `osascript`, `screencapture`, `pmset` …) sits in a small
   function that the tests replace, the way the Linux tests replace `tools.read`. The `macos-latest` CI runner runs
   the Mac tests and imports every Mac module for real from part 1 on, so the owner sees real-Mac results before a
   friend tries it.
4. **Each part ends green:** `uv run pytest`, `uv run ruff check .`, the privacy check, files under 600 lines.

### 0.3 The parts, in order

| Part | What | Files | Done when |
|---|---|---|---|
| **1. Groundwork** (no Mac needed) **· built 2026-12-11** | D303; `platform` knows macOS (version, the Mac's tools with `brew` install hints, `wanted()`); `runtime_dir()` = `$TMPDIR/jarvis` on a Mac; keys from the Keychain (`security`), else `secrets.env`; `keymouse.primary()` = `cmd` and the clipboard through `pbcopy`/`pbpaste`; RAM and AVX2 read with `sysctl`; `paths.browser_dir()` / `hosts_dir()` with the Mac's folders, used by `setup.py`, `browser/obu.py`, `browser/profiles.py` and the WhatsApp host; the browser bridge's Mac build (the pinned package has `darwin-arm64` and `darwin-amd64`); the `macos-latest` CI job | `core/platform.py`, `core/paths.py`, `core/config.py`, `hands/keymouse.py`, `tts/engine.py`, `browser/profiles.py`, `browser/obu.py`, `setup.py`, `jarvis/firstrun.py`, `.github/workflows/tests.yml`, `tests/test_macos.py` | the Mac tests pass on Linux and on the CI Mac; Arch unchanged |
| **2. The desktop backend** **· built 2026-12-11** | PyObjC in `pyproject.toml` for Macs only (its first user); `hands/macos.py` (§2): windows, focus, close, minimise, maximize, fullscreen, place, monitors, screenshots, locked, wake; `hands/macos_input.py` (split for size): the pointer, clicks, the wheel, keys, typing any text, for `keymouse`; `desktop.backend()` loads it; `can()` answers (§2); a hidden `special:` workspace becomes a minimise; Mission Control's Ctrl+N for "workspace N" | `pyproject.toml`, `uv.lock`, `hands/macos.py`, `hands/macos_input.py`, `hands/desktop.py`, `hands/keymouse.py`, `brain/orchestrator.py`, `tests/test_macos_desktop.py` | fakes pass; on the CI Mac the module imports and lists windows without a crash |
| **3. The system** **· built 2026-12-12** | `hands/macos_system.py`, `hands/macos_media.py` and `audio/macos_audio.py` (split by layer: devices are below `hands/`) (§4): volume, output device, media and brightness keys, Wi-Fi, Bluetooth, battery and system numbers, lock, sleep, shut down, no-lock (`caffeinate`), Night Shift and Focus through Shortcuts; the choice points in `media.py`, `system.py`, `audio/devices.py`; hands-free on speakers says "use headphones" | `hands/macos_system.py`, `hands/media.py`, `hands/system.py`, `audio/devices.py` | every system action answers or says "unavailable on a Mac" (never a Linux tool's error) |
| **4. Apps and the browser** **· built 2026-12-12** | `.app` bundles, `open -b`, AppleScript quit, Mac aliases (§5); WhatsApp "out of sight" opened minimised (`apps.open_app` with a far workspace, §3); choosing an area for a screenshot; Chrome started with its flags; the reader as a Chrome app window; Meet share: Jarvis clicks Share and you pick; presence from the lock state. As built: `hands/macos_apps.py`; "close" quits the app; Jarvis's own windows by the UI's Chrome profile; `desktop.screenshot_picked` (`screencapture -i -s`); a call named by its open tab when the Mac says only "an app"; the bridge runs on Apple Silicon unsigned (CI) | `hands/apps.py`, `hands/macos_apps.py`, `browser/*`, `ipc/web.py` | "open Safari", "close Notes", the reader and a Meet share work in fakes |
| **5. The launcher** **· built 2026-12-12 (D305)** | `macos/launcher/` (Swift, `Info.plist`; a new top-level folder, decision recorded): starts and restarts Python, menu-bar icon and menu, global talk keys, sleep and wake, notifications, Login Item; the local signing certificate; `setup.py` builds, signs and places `~/Applications/Jarvis.app`; `jarvis restart` / `status` without systemd. As built: exit code 75 = restart; the shortcuts in the runtime folder's `keys.json` (Super = Cmd+Option on a Mac), notifications in its `notify/`; the build in `macos/launcher/build.py`; no Mute in the menu; `status` is `ctl status` (already over the socket) | `macos/launcher/`, `setup.py`, `jarvis/cli.py`, `main.py`, `services/controls.py`, `hands/shortcuts.py`, `hands/macos_system.py` | `swiftc` compiles on the CI Mac; a rebuilt launcher keeps its signature identity |
| **6. Install, update, uninstall** **· built 2026-12-12** | `install.sh`: the branching and the `brew` path, bash 3.2 safe (§6); `update.py` rebuilds the launcher only when `macos/launcher/` changed; `uninstall.sh` on a Mac; the web UI built with Homebrew's Node | `install.sh`, `update.py`, `uninstall.sh`, `setup.py` | `install.sh --dry-run` on the CI Mac prints the Mac path; on Arch the same commands as before (a test) |
| **7. First run and the testers' report** **· built 2026-12-12 (Night Shift and Focus not yet)** | `doctor` and the first-run wizard show each permission (§1.3) and open its System Settings page; `usertests/macos.py --report` (§8.5; a first version for parts 1-3 was built early, 2026-12-12, §8.8, and grows with each part) | `jarvis/firstrun.py`, `usertests/macos.py` | the report runs on the CI Mac (permissions "not given" there) |
| **8. Docs, website, testers** | everything in §10; a friend installs from the branch (§8.3); fixes from their reports; merge after two Macs pass (§8.7) | docs, `site/` | §8.7 |

Sizes and sessions: parts 1-4 are Python (~1,800 lines with tests), part 5 Swift (~250) and setup (~200), parts 6-8
installer, wizard and docs. About 6-8 sessions in all, as estimated; part 1 is the first.

## 1. The launcher app (the permission answer the owner chose, option 3)

### 1.1 Why it is needed

macOS gives the microphone, Accessibility (typing, clicks, window control) and Screen Recording permissions to the
app that started a process, identified by its code signature. An unsigned Python in `.venv` is identified by a hash
of its file, which changes with every Python or `.venv` update, so permissions would silently stop working. A small
launcher app that rarely changes, signed with the same certificate every time, keeps one identity forever: Python,
`.venv` and Jarvis's code can update freely underneath it.

### 1.2 Its four parts (all built by `setup.py`, once)

1. **The app, `~/Applications/Jarvis.app`** (no admin password needed for this folder). `main.swift`, ~250 lines:
   - starts `.venv/bin/python main.py` as its child process, restarts it if it crashes (with a growing pause, like
     the systemd service's `Restart=on-failure`), and stops it when you quit;
   - a **menu-bar icon** (`NSStatusItem`): Jarvis's state (idle, listening, speaking, muted) and a menu: Talk, Stop,
     Open the web UI, Open the reader, Start at login, Restart, Quit (as built, D305: no Mute, which has no single
     command yet). It stands in for Omarchy's bar panel and the companion;
   - **global talk keys** through `RegisterEventHotKey` (works without the Accessibility permission): each key sends
     the same command `jarvis ctl talk` sends today, over Jarvis's own socket. As built (D305): the daemon writes the
     keys to `keys.json` in its runtime folder as Mac key codes, and Super means Cmd+Option on a Mac (Cmd
     alone belongs to the apps: Cmd+Z is undo; the owner chose Cmd+Option over Control+Option), so talk is Cmd+Option+Z;
   - forwards **sleep and wake** (`NSWorkspace.willSleep` / `didWake`) to the daemon, in place of logind;
   - shows **Jarvis's notifications** as "Jarvis" (`UNUserNotificationCenter`).
2. **The certificate, made on your Mac.** `setup.py` creates a code-signing certificate ("Jarvis Local Signing") with
   `openssl`, adds it to your login keychain with `security import`, and marks it trusted for code signing
   (`security add-trusted-cert -p codeSign`: macOS asks for your login password once). It never leaves your Mac and
   isn't in the repository. `codesign --sign "Jarvis Local Signing"` signs the app. macOS then identifies the app by
   its bundle id and this certificate, so a rebuilt launcher keeps its permissions.
3. **`Info.plist`**: bundle id `local.jarvis.launcher`; `LSUIElement` (menu bar only, no Dock icon); the reasons macOS
   shows for each permission (`NSMicrophoneUsageDescription`, `NSCameraUsageDescription` for gestures,
   `NSAppleEventsUsageDescription` for controlling Music, Spotify and System Events). Without these lines macOS refuses
   the permission outright.
4. **Start at login** through `SMAppService.mainApp.register()` (macOS 13+): Jarvis shows in System Settings →
   General → Login Items, where you can switch it off like any app.

Compiling needs `swiftc` from Apple's Command Line Tools (free; `xcode-select --install`; Homebrew needs them anyway).
`update.py` rebuilds and re-signs the launcher only when `macos/launcher/` changed, which should be rare.

### 1.3 Permissions you give once

| Permission | When | How |
|---|---|---|
| Microphone | the first time Jarvis listens | macOS asks; click Allow |
| Accessibility (typing, clicks, windows) | first-run wizard | macOS opens the page; you switch Jarvis on |
| Screen Recording (screenshots, window titles) | first-run wizard | the same; macOS asks you to confirm again about monthly (Apple does this for every app) |
| Automation (control Music, Spotify, System Events, Chrome) | the first time Jarvis controls each app | macOS asks once per app |
| Camera | only if you switch hand gestures on | macOS asks |
| Location | only for the Wi-Fi network's name (macOS 14+ hides it otherwise) | optional; without it Jarvis says "connected" without the name |

`jarvis doctor` shows each permission's state (`AXIsProcessTrusted`, `CGPreflightScreenCaptureAccess` …) and the
wizard opens the right System Settings page for each. As built (part 7): both are asked of the running Jarvis
(the `permissions` command over jarvis.sock), because a terminal's own permissions say nothing about the app's;
the wizard opens Accessibility and Screen Recording in turn and restarts the app once at the end
(`jarvis/firstrun_mac.py`). The microphone, Automation, Camera and Location are asked by macOS when first used.

### 1.4 Alternatives weighed (from the 2026-12-11 discussion)

| Option | Verdict |
|---|---|
| **The launcher app with a self-made certificate** | **picked** |
| Run from Terminal | Terminal gets every permission for everything run in it; Jarvis stops when the window closes; no start at login |
| Ad-hoc signing (`codesign --sign -`) | the identity is still a file hash: permissions reset after updates |
| A paid Apple Developer account and notarization | the owner won't buy one; not needed for an app built on the user's own Mac (it carries no quarantine flag) |

## 2. `hands/macos.py`: windows, typing, the pointer, the screen (~450 lines)

| Need | macOS way | Permission |
|---|---|---|
| List windows (app, title, box, pid) | `CGWindowListCopyWindowInfo` | Screen Recording (for titles) |
| Focus, close, minimise, restore, move, resize, maximise | the Accessibility API on the app's windows (`AXRaise`, `AXMinimized`, `AXPosition`/`AXSize`, the close button) plus `NSRunningApplication.activate` | Accessibility |
| Match a listed window to its Accessibility object | by the window id (`_AXUIElementGetWindow`, widely used though not documented), else by title and box | — |
| Monitors | `NSScreen` | — |
| Pointer position, move, clicks, scrolling | Quartz events (`CGEventCreateMouseEvent`, `CGWarpMouseCursorPosition`, scroll events) | Accessibility |
| Typing text | `CGEventKeyboardSetUnicodeString`: **any text, Hindi and emoji included**, no clipboard needed (better than Linux) | Accessibility |
| Key combinations | Quartz key events with Mac key codes | Accessibility |
| Clipboard | `pbcopy` / `pbpaste` | — |
| Screenshot of an area or a window | `screencapture -x -R x,y,w,h` / `-l <window id>` | Screen Recording |
| Locked? | `CGSessionCopyCurrentDictionary` (`CGSSessionScreenIsLocked`) | — |
| Wake the screen | `caffeinate -u -t 2` | — |
| `can()` | `workspaces` no, `overlay` no, `share_picker` no, `night_light` no, `dnd` no, `power_profiles` no | — |

**Ctrl and Cmd.** Shortcuts that are Ctrl on Linux are Cmd on a Mac (copy, paste, new tab, the address bar, tab 2).
`keymouse.primary()` (made in P0, with every "app's shortcut" caller already using it) answers `cmd` on a Mac,
`ctrl` elsewhere: P3 changes only that one function.
The brain's key words stay the same; `parse_keys` maps them.

## 3. Workspaces (Spaces): what is possible

Apple gives apps no public way to list Spaces, move a window to another Space, or put a new window on one.

| Feature | macOS plan | Alternative |
|---|---|---|
| "Switch to workspace 2" | **partly:** if you switch on Mission Control's "Switch to Desktop N" shortcuts (System Settings → Keyboard Shortcuts), Jarvis presses Ctrl+2. The wizard offers to show you where | yabai (needs System Integrity Protection partly off: not acceptable for Jarvis) |
| "Move this window to workspace 5" | **not possible** | — |
| WhatsApp "out of sight" (D204, F376) | `desktop.out_of_sight()` (P0) **minimises** WhatsApp's window instead of moving it to workspace 5. Chrome may draw less in a minimised window, as on a hidden Hyprland workspace (F130); the same "read only as far as drawn" limits apply | keep it on a second Space by hand; Jarvis never moves it |
| Screen peek of another workspace | **not possible**; a peek of another app's window works (`screencapture -l`) | — |
| Study mode | works without the workspace parts (it closes or hides the distracting app) | — |

## 4. `hands/macos_system.py`: the system (~450 lines)

`hands/system.py`, `hands/media.py` and `audio/devices.py` keep their Linux code and their public functions. P0 put
one choice point in each file in front of its OS tools; P3 points it at `macos_system.py` on a Mac. No public
function and no caller changes.

| Feature | macOS way | Result |
|---|---|---|
| Volume, mute (read and set) | `osascript` (`set volume output volume 40`) | ✅ |
| Output device, headphones or speakers | `SwitchAudioSource` (Homebrew `switchaudio-osx`) | ✅ |
| Device changes (headphones plugged in) | polling `SwitchAudioSource -c` every 2 s | ✅ |
| Is the mic in use, by whom | CoreAudio's "running somewhere" flag, read with ctypes (no library) | ⚠️ "in use" ("an app"), not which app; nothing while Jarvis records itself |
| Echo cancelling for hands-free on speakers | no PipeWire module. First version: hands-free on speakers says "use headphones on a Mac" | later option: the launcher records with Apple's own voice processing (`AVAudioEngine` voice processing) and streams the cleaned audio to Python (~150 more Swift lines) |
| Play, pause, next, previous (any player) | the media keys, posted as system events | ✅ |
| "What's playing" | AppleScript for Music and Spotify; Chrome tabs through the browser bridge (YouTube titles) | ⚠️ (Apple closed the general "Now Playing" API in macOS 15.4) |
| Brightness | as built (part 3): DisplayServices, the framework macOS's own brightness keys use (not public, stable for years), through ctypes | ✅ exact level on the built-in screen; ⚠️ an external screen says unavailable |
| Night Shift, Focus (do not disturb) | no public API | ⚠️ alternative: two Shortcuts you make once in the Shortcuts app ("Jarvis Night Shift", "Jarvis Focus"); Jarvis runs them with `shortcuts run`. The wizard shows how (1 minute). **Not built in part 3:** Jarvis's on/off actions read the state first and macOS can't tell it, so they say unavailable until part 7 decides how |
| Clear notifications | no public API | ❌ |
| Wi-Fi on/off, network name | `networksetup -setairportpower`; the name through CoreWLAN | ✅ (the name needs Location) |
| Bluetooth on/off, devices | `blueutil` (Homebrew) | ✅ |
| Battery, memory, disk, uptime, IP, CPU load, top process | `pmset -g batt`, `vm_stat`/`sysctl`, `shutil`, `sysctl kern.boottime`, `os.getloadavg`, `ps` | ✅ |
| CPU temperature | needs admin (`powermetrics`) | ❌ |
| Power profiles | Low Power Mode needs admin | ❌ |
| Lock, sleep | `pmset displaysleepnow` (locks when "require password" is on), `pmset sleepnow` | ✅ |
| Shut down, restart | AppleScript to System Events (apps may ask to save) | ✅ |
| No-lock mode | `caffeinate -d -i -t <seconds>` | ✅ |
| Keys and secrets | `security add-generic-password` / `find-generic-password -w` (Keychain), else `secrets.env` 0600 | ✅ |

## 5. Apps, browsers and the other OS-bound pieces

| Piece | Change |
|---|---|
| `hands/apps.py` (behind P0's `_installed_apps`, `_launch`, `_quit`) | apps from `/Applications`, `~/Applications`, `/System/Applications` (`*.app`, name and bundle id from `Info.plist`), in place of XDG entries; open with `open -b <bundle id>`; close with AppleScript `quit` or the windows' close buttons; Mac aliases ("finder", "terminal" → Terminal or iTerm, "vs code" → Visual Studio Code). ~100 lines |
| `core/paths.py` | `runtime_dir()` on a Mac: `$TMPDIR/jarvis` (private to you, emptied at restart, short enough for socket paths' 104-character limit). `~/.jarvis` stays the data folder on every system |
| Chrome profiles and native-messaging hosts | `~/Library/Application Support/Google/Chrome` (and `…/NativeMessagingHosts`) from `paths.browser_dir()` / `hosts_dir()` (built in part 1) |
| Chrome flags (F119, `chrome-flags.conf`) | Linux's Chrome launcher reads that file; on a Mac flags are only given when Chrome starts, so Jarvis starts Chrome with them when it opens Chrome itself |
| Browser bridge (OBU) | the pinned `open-browser-use` 1.1.0 package has `darwin-arm64` and `darwin-amd64` builds (checked 2026-12-11): `setup.py` takes the one for the Mac's chip, with the same SHA-512 check |
| Meet screen share | Chrome's own picker (tab, window, screen) appears; Jarvis clicks Share and says "pick the screen in Chrome's dialog". **Alternative:** a dedicated Chrome profile started with `--auto-select-desktop-capture-source` |
| The answer reader | the web reader in a Chrome app window (`open -na "Google Chrome" --args --app=…`) |
| Companion character | the menu-bar icon (§1.2). **Alternative, later:** a small floating window drawn by the launcher (AppKit, ~300 Swift lines) |
| Voice model choice (`tts/engine.py`) | reads `/proc` today (behind P0's `_cpu_and_memory()`); on a Mac `sysctl` (memory, CPU). Apple Silicon picks Supertonic |
| Hand gestures | camera through the launcher's permission; pointer through Quartz; `mediapipe` has Mac builds |
| `jarvis restart`, `status` (systemd today) | on a Mac the daemon exits with a "restart" code and the launcher starts it again; `status` asks the daemon's socket |
| Speech-to-text, voices, brain, WhatsApp logic, web UI, phone app | unchanged |

## 6. Installer

`install.sh` must run under macOS's own bash 3.2 (`curl … | bash`): no associative arrays or `mapfile` in the Mac
branch. The Mac path, in the same 7 steps:
1. Checks: macOS 13+; not root; the Command Line Tools (`xcode-select -p`, else start their installer and stop with
   "run this again when it finishes"); Homebrew (else print its official install line and stop: Jarvis doesn't
   install Homebrew itself).
2. `brew install git node uv tesseract blueutil switchaudio-osx qrencode` (only the missing ones; setup.py installs the same list on every update, F428), and Claude Code with npm when it is missing.
3. No `/dev/uinput` step (Quartz events need no device).
4. The same git clone.
5. `python setup.py`: libraries (PyObjC only here), the voice, models, web UI (P1's pre-built download if Node is
   old), the certificate, the launcher (build, sign, place in `~/Applications`), the host manifests.
6. The `jarvis` command in `~/.local/bin` (and a note to add it to PATH in `~/.zshrc` if missing).
7. The first-run wizard: opens Jarvis.app, then walks through the permissions in §1.3.

`uninstall.sh` on a Mac: removes the app, its Login Item, the host manifests and, if you say yes, the certificate;
never Homebrew or its packages; `~/.jarvis` stays (as on Linux).

As built (part 6): `install.sh` keeps Arch's path as it was and branches on `uname` (bash 3.2 safe); setup.py
runs through `uv run --python 3.13` (a Mac's own python3 is too old). `uninstall.sh` takes Jarvis out of the
Login Items by running the app with `--forget-login` (only an app can unregister its own `SMAppService` item),
needs no sudo, and also removes `~/Library/Logs/Jarvis`. `update.py` on a Mac quits the Jarvis app, opens it
again and waits for a ping on jarvis.sock; setup.py rebuilds the app only when `macos/launcher/` changed.

## 7. Tests

- `macos.py` and `macos_system.py` against fakes (PyObjC calls behind small functions the tests replace, as the
  Linux tests replace `tools.read`).
- CI on `macos-latest`: the suite with Linux-only tests skipped and Mac tests run; `swiftc` compiles the launcher;
  `install.sh --dry-run` on the Mac path.
- Live on a real Mac: `usertests/hands.py`, `screen.py`, `system.py`, `whatsapp.py`, `voice_loop.py`, `gesture.py`,
  plus a new `usertests/macos.py` (permissions, the launcher's restart, the hotkeys, a launcher rebuild that keeps
  its permissions).
- **Arch guard:** PyObjC is not installed on Linux (platform marker); a test imports every `jarvis` module on Linux
  with `sys.platform` patched to `darwin` only where safe, and the P0 backend test (Hyprland wins).

## 8. Testing without your own Mac (owner, 2026-12-11: friends with Macs test it)

The owner has no Mac; friends who have one test P3. They can only get the code from GitHub, so:

1. **A branch of its own, never `main`.** P3 is pushed to a branch such as `platforms-macos`. Updates reach every
   install from `main` (D238), so unfinished Mac code must not land there until the friends' tests pass.
2. **CI first.** The `macos-latest` runner (tests, `swiftc`, `install.sh --dry-run`) must be green before a friend
   spends time: it catches what doesn't even start.
3. **Installing from the branch:** `install.sh` already reads `JARVIS_BRANCH`:
   `curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash`.
   A new round of fixes: run the same line again (each step skips what is done), or `git pull` and
   `python setup.py` in the clone.
4. **Their own accounts:** Jarvis signs in with the tester's own Claude, AssemblyAI and Groq accounts, never the
   owner's keys (nothing personal leaves the owner's PC). The safety level stays at "ask", so nothing changes on their
   Mac without a yes.
5. **A report that holds nothing personal.** `usertests/macos.py --report` runs every check in §7 that needs no
   speaking, and writes `macos-report.txt`: macOS version, chip, each permission's state, which checks passed or
   failed and their error text, timings. No window titles, app lists, names, screenshots or log lines with words in
   them. The tester reads it, then sends it (a GitHub issue with a "macOS test" label, or a message). A short list of
   spoken checks goes with it ("say: open Safari … did it?").
6. **Clean up:** `uninstall.sh` removes the app, its Login Item, the host manifests and the local certificate, so a
   tester's Mac is left as it was (Homebrew packages stay; they say so).
7. **Done means:** two testers on two different Macs (one Apple Silicon; Intel if one is available) pass the report
   and the spoken checks, and a launcher rebuild keeps its permissions. Then the branch is merged to `main`.

### 8.8 Testing parts 1-4 now, before the installer (2026-12-12)

This is the short check of the Mac parts on their own; running Jarvis itself through the Jarvis app is §8.9. What
is built so far (the Mac's places and tools, windows, typing, the pointer, pictures, volume, players, brightness,
Wi-Fi, Bluetooth, power and the numbers; apps, Chrome, the reader window, area screenshots) is tested with
`usertests/macos.py`, from Terminal, in about 20 minutes.
For the tester, step by step:

1. **What you need:** a Mac with macOS 13 or newer, and [Homebrew](https://brew.sh). Nothing is installed
   outside one folder, except four small Homebrew tools.
2. **Tools:** `brew install uv git blueutil switchaudio-osx`
3. **The code:** `git clone https://github.com/lucifer046/JARVIS.git jarvis-test`, then
   `cd jarvis-test`, then `uv sync` (it fetches Python 3.13 if the Mac doesn't have it).
4. **The read-only report:** `uv run python usertests/macos.py --report`. The first run installs the libraries
   (a minute or two). It changes nothing on the Mac; one check downloads the browser bridge into a temporary
   folder and starts it once, to see whether macOS lets it run.
5. **Permissions:** System Settings, Privacy & Security: under **Accessibility** and **Screen Recording** switch
   **Terminal** on (add it with + if it isn't listed). Quit Terminal and open it again, `cd jarvis-test`, and run
   the report again: the permissions line should say yes twice, and the picture check should run.
6. **The live steps:** `uv run python usertests/macos.py --live` (`--list` shows them). Each says what it will do
   and asks first; it then checks itself and asks what you saw, and puts everything back. macOS asks once whether
   Terminal may control TextEdit: allow it. Step 9 (switching desktops) needs two desktops in Mission Control and
   the "Switch to Desktop 1/2" shortcuts switched on (System Settings, Keyboard, Keyboard Shortcuts, Mission
   Control); otherwise answer no. Steps 11-13 turn Wi-Fi off, Bluetooth off (a Bluetooth keyboard or mouse stops
   for five seconds) and lock the screen: each asks twice; skip any you don't want. Steps 14-17 (part 4) open and
   quit Calculator (macOS asks once whether Terminal may control it: allow it), open it minimised, let you drag a
   box for a screenshot (Escape cancels), and open a small Chrome window titled "Jarvis answer" (needs Google
   Chrome). Typing `q` stops the run.
7. **Send back** `macos-report.txt` (in `jarvis-test`): read it first; it holds the macOS version, the chip, each
   check's PASS / FAIL / SKIP with its error, timings, and your answers. No names, titles, networks or pictures.
8. **Clean up:** `cd .. && rm -rf jarvis-test`; switch Terminal off again in Privacy & Security if you like;
   `brew uninstall blueutil switchaudio-osx` if you don't use them.

What a FAIL means is in its line (the error's own text). The checks are tested on a fake Mac on every change
(`tests/test_macos*.py`, also on GitHub's Mac runner), so a FAIL on a real Mac is a real finding.

### 8.9 Running Jarvis itself on a Mac (beta testers, from part 5, 2026-12-12)

With the Jarvis app (part 5, D305) Jarvis can run on a Mac: the app starts it, holds its permissions and gives it a
menu-bar icon. The one-command installer (part 6) and the Mac's own first-run steps (part 7) come later, so a tester
installs by hand, about 30 minutes plus the downloads. **Nobody has run this on a real Mac yet**: the first tester is
the first real start, and every failure they report is expected and useful. Use your own Claude, AssemblyAI and
Groq accounts (§8 point 4). Unlike §8.8 this is a real install: Jarvis keeps its data in `~/.jarvis` on the Mac
until it is removed (step 10).

1. **What you need:** macOS 13 or newer; [Homebrew](https://brew.sh); Google Chrome (the web UI and the browser
   parts use it); about 2 GB free; a microphone (headphones are best: hands-free on a Mac's speakers isn't
   supported yet).
2. **Tools:** `xcode-select --install` (Apple's Command Line Tools: they compile the Jarvis app; skip if Homebrew
   already put them there), then `brew install uv git node tesseract blueutil switchaudio-osx qrencode`.
3. **Claude Code, signed in:** `curl -fsSL https://claude.ai/install.sh | bash`, then `claude`: sign in in the
   browser and type `/exit`. Check: `claude -p "say hello"` answers. Get the two hearing keys too (README step 2:
   free accounts at AssemblyAI and Groq).
4. **The code:** `git clone https://github.com/lucifer046/JARVIS.git jarvis-test`, then
   `cd jarvis-test` (already cloned for §8.8: `cd jarvis-test && git pull`).
5. **Set up:** `uv run python setup.py` (libraries, the browser bridge, `~/.jarvis`, the web UI, the Jarvis app,
   the voice model). Building the app makes Jarvis's own signing certificate: macOS asks for **your login
   password** once to trust it, and may ask whether **codesign** may use its key: click **Always Allow**. The
   line `Jarvis.app is in …/Applications, signed with Jarvis Local Signing` means it worked; "signed ad hoc" means
   the password was cancelled (it still runs, but macOS forgets its permissions after each rebuild: run
   `uv run python setup.py --launcher` again and give the password).
6. **The first-run questions:** `uv run python run.py first-run` (your keys, your name, the voice, the safety
   level: keep it at **ask**, so nothing changes on the Mac without your yes). Its last step opens the Jarvis app;
   lines about Linux-only things (the service, PipeWire) can be ignored on a Mac.
7. **Open Jarvis:** `open ~/Applications/Jarvis.app` (or from Finder, or Spotlight). A round icon appears in the
   menu bar; its menu says Jarvis's state. Allow notifications when macOS asks. Jarvis starts at every login from
   now on (untick "Start at login" in its menu to stop that).
8. **Permissions** (System Settings, Privacy & Security): under **Accessibility** and **Screen Recording** add
   **Jarvis** with **+** (from your own Applications folder) and switch it on; then **Quit Jarvis** from its menu
   and open it again. The **microphone** is asked the first time you talk; Music, Spotify, System Events and
   Chrome are each asked the first time Jarvis controls them. If anything was given to **Terminal** for §8.8, that
   doesn't count for the app.
9. **Try it** (each line: what to do, what should happen). Typed first, from the menu's **Open the web UI**, Chat:
   - "what time is it": an answer, also spoken;
   - "open calculator", then "close calculator": it opens, then quits;
   - "volume 30", "mute", "unmute": the volume changes;
   - "what's on my screen": it describes the screen (needs Screen Recording);
   - "take a screenshot of an area": a crosshair; drag a box; the picture is on the clipboard;
   - "remind me in 1 minute to stretch": a notification from Jarvis a minute later.

   Then by voice: **Cmd+Option+Z**, speak, Cmd+Option+Z again (on a Mac "Super" in the shortcuts is
   Cmd+Option). Try "how's my battery" and "open Safari". The menu's **Talk** does the same. Then
   **Restart Jarvis** from the menu: the icon shows an hourglass for a few seconds, then Jarvis is back.
10. **Report and clean up:** `uv run python usertests/macos.py --report` (its part 5 lines say whether the app is
    built and Jarvis answers) and send `macos-report.txt` with a list of the steps above that worked or didn't, as
    a GitHub issue titled "macOS test". Two logs help with a failure, but they hold what you said: read them and
    send only the lines around the error: `~/.jarvis/logs/jarvis.log` and `~/Library/Logs/Jarvis/daemon-errors.log`.
    To remove everything (part 6 makes this one command): untick "Start at login" and **Quit Jarvis** in its menu;
    `security delete-identity -t -c "Jarvis Local Signing"` (the certificate, its key and its trust);
    `rm -rf ~/Applications/Jarvis.app ~/Library/Logs/Jarvis ~/.jarvis`;
    `rm -f ~/Library/Application\ Support/Google/Chrome/NativeMessagingHosts/com.ifuryst.open_browser_use.extension.json`;
    remove Jarvis from the Privacy & Security lists (select it, then **−**); `cd .. && rm -rf jarvis-test`; and
    `brew uninstall` the tools you don't want.

**Updating** during the test: `cd jarvis-test && git pull && uv run python setup.py`. When the app itself changed,
setup builds it again: quit Jarvis from its menu and open it again. Jarvis's own "update" doesn't apply here (it
updates only installs on `main`, and says so).

## 9. Pros, cons, what is lost, alternatives

| | |
|---|---|
| **Pros** | the biggest group of likely users after Windows; Apple Silicon runs the voices and speech models well; typing any language works better than on Linux; an app-like start (menu-bar icon, Login Item); no paid account needed |
| **Cons** | needs a real Mac to test; almost every system tool is different, so the most new code; several permissions to switch on by hand once, and Screen Recording re-confirmed about monthly; Apple can close more APIs in future releases |
| **What is lost vs Arch** | workspaces (only switching, with Mission Control's shortcuts), WhatsApp on a far workspace (minimised instead), the screen peek of a workspace, the Quickshell reader (the web reader instead; the hover bot itself runs on a Mac since D306, drawn by Qt), reading other apps' notifications (macOS allows none, F405), night light and DND without the Shortcuts trick, exact brightness, clearing notifications, power profiles, CPU temperature, automatic screen-share picking, echo cancelling on speakers in the first version |
| **Alternatives** | the Shortcuts app for Night Shift and Focus; Apple's voice processing in the launcher for hands-free on speakers; a floating companion window drawn by the launcher (D306 chose Qt drawing Linux's own characters instead); Mission Control's shortcuts for switching Spaces |

## 10. Docs to update when built (§7c)

README (a macOS install part), `site/src/pages/Install.vue` (a macOS tab) and `Download.vue`, USER-MANUAL (what
differs on a Mac, the permissions), FEATURES, CHANGELOG, SECURITY.md (the local certificate, the permissions and what
each lets Jarvis do, the Keychain), `docs/subsystems/hands.md`, decisions.md (the launcher, the new `macos/` folder,
PyObjC), `Help.vue` (permission troubleshooting), and the update log.
