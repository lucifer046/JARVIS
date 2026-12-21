# hands.md — Linux desktop and system control ("hands")

Decisions: D21 include screen vision + click/drag/type anywhere and risk-classified shell commands in phase 1; D22 coding-agent delegation (herdr) and Spotify are **phase 2** (not most important); Excalidraw **skipped**. Interpretation note: "these 2 features for later" was read as coding-agent delegation + Spotify. Confirm if you meant otherwise.

## 1. Principle
One **typed Action** is the only thing the executor accepts, whether it came from a rule (T0), the local classifier (T1a), or Claude's MCP tool call (T2/T3). Pipeline (Kayra's, kept because it is testable and verified):
```
Action{domain, action, target, params, confidence}
  → policy.classify_action  → ALLOW / CONFIRM / DENY           (safety.md)
  → resolver                → Resolution (exact identity; AMBIGUOUS is a first-class outcome: "Which one?")
  → planner                 → ordered groups, mutating actions SEQUENTIAL (concurrent gather once sent keys to the wrong window)
  → executor                → ActionResult
  → verify                  → poll / re-stat / diff; never say "Done" unverified
  → undo stack push         (10 actions / 5 min)
```
The sentence is parsed once. Names are never guessed (apps resolve from XDG desktop entries by **exact identity**; windows by Hyprland address).

> **Full list of every automation (families A–P: apps, windows, input, media, connectivity, power, timers, files, sysadmin, diagnostics, scenes/triggers/briefing, screen understanding, undo, assistant control) and the Kayra-module → Jarvis-module port map is in [automation-catalog.md](../planning/automation-catalog.md).** The table below is a summary; the catalog is authoritative. Screen sharing has its own design: [screen-share.md](screen-share.md).

## 2. Capability inventory (Linux, Omarchy/Hyprland)
| Area | Actions | Mechanism (exact tools) |
|---|---|---|
| Apps | open/focus/close, launch on workspace N | XDG `.desktop` resolution (`linux_apps.py`), `omarchy-launch-or-focus*`, `uwsm-app`; web apps via Omarchy web-app launchers |
| Windows / workspaces | focus, close (asks, verified), move, snap, maximize, minimize, fullscreen, "an empty workspace" = lowest-numbered empty | **Hyprland IPC socket client** (never `hyprctl` subprocess). **Hyprland 0.55+ dispatch is Lua**: always `platforms.hyprland.dispatch(lua, legacy)`, try `hl.dsp.*` first, fall back, count only literal `ok` |
| Volume / media / brightness | set/mute, play/pause/next, brightness | `wpctl` (PipeWire), `playerctl` / MPRIS over `gdbus`, `brightnessctl`, Omarchy audio/brightness commands |
| Connectivity | Wi-Fi / Bluetooth on/off | `nmcli`, `bluetoothctl` |
| Clipboard / typing / keys | copy/paste, type text, shortcuts | `wl-clipboard`, `wtype`; never `keyboard.press_and_release` (stuck-modifier bug) — one `send_keys()` that normalises modifiers |
| Screenshots | full/region/window | `grim` (+ `slurp`) |
| Timers / reminders / notifications | set, list, cancel | `omarchy-reminder`, `omarchy-notification-send`, notification log child process (reaped by handle) |
| System info | battery, RAM, disk, CPU, IP, GPU | sysfs/`/proc` (battery from sysfs, no subprocess on hot paths), `psutil`; answered deterministically in ~1 ms |
| Files | find / open / recent / space / duplicates / organize Downloads (v1.26 `actions/files.py`, D151); trash / move / rename / create / convert / summarize (v1.26 `actions/file_edit.py`, D152) | stdlib + `xdg-open`; home folder only, never hidden or tool folders; walks bounded (300 k entries, 6 s); organize asks (`loss`) and can be undone; trash (the desktop Trash, never rm) asks at ask and task, move / rename / create / convert ask at "ask"; each can be undone; Claude may propose them (D151) |
| Power | shutdown/restart/lock/sleep | CONFIRM; **power-target boundary** (Kayra): "shutdown" for Jarvis ≠ for the computer |
| Voice settings | voice gender/speed, safety level, mode | local control layer |
| Undo | pop last action | Kayra undo stack |
| Diagnosis | read-only checks, then fixes via CONFIRM | `diagnostics.py` |

## 3. Screen vision + click/drag/type anywhere (D21, Auren's `hands/screen.py`)
Tools: `look_at_screen`, `click_at`, `drag_at`, `scroll_at`, `type_text`, `press_keys`.
- `grim` screenshot, resized (1024 px wide) and **annotated with numbered boxes** (from the AX tree or a detector) rather than Auren's dense magenta grid (research: grids obscure UI); keep the **300 s staleness guard** (image→layout coordinate map, screenshot id binding).
- Input injection: `/dev/uinput` via `evdev` (real clicks/drags), `wtype` for text, clipboard paste for long text. Needs a udev rule/group (ops.md). Without access: reported unavailable once, never silently ignored.
- **OCR click by visible text** (Kayra: `grim` + `tesseract` on the focused monitor, never inside Jarvis's own window), CONFIRM-gated for risky words.
- With a browser in front and a bridge connected, clicks go **into the page** (browser.md), not to OCR/uinput. Screen layer is the fallback for popups, permission dialogs, screen-share pickers, non-DOM apps.
- Focus handling: "held windows" — no workaround keystrokes while a confirmation question is open.
- Screenshots go to the cloud only per `privacy.screen_to_cloud` (brain.md); local vision (thinking off) otherwise.

## 4. Shell commands (D21)
- Tools: `run_command`, `job_status`, `close_job`. Foreground in a visible terminal tab when long/interactive, else background job with captured output.
- Analysis before running (both projects, merged): Auren regex families + `shlex` walker (wrappers, `bash -c`, `find -exec`, `mv`, `rsync --delete`, `cd && rm`, `$()`), plus Kayra's **DENY list**: stopping/disabling/masking any service, `kill`/`pkill`, critical-package or forced removal, recursive chmod/chown of system paths or `~`, `rm -rf ~`, kernel/boot/firewall/mount/user-management tools. Inline code (`-c/-e/-m`) and network kill-switches = CONFIRM.
- `shell=False` always, argument vectors, no string concatenation; never terminate by process name (PID-scoped only) — AST-asserted in tests.
- Command output is `<untrusted>` when fed back to the model.

## 5. Phase 2 (not most important)
| Feature | Source | Plan |
|---|---|---|
| ~~Coding-agent delegation~~ | Auren `herdr` tools | **moved to v1.34 (D182)**: see [coding-agents.md](../planning/coding-agents.md); agents run in their own terminal windows (D195, no herdr): `hands/coding_agents.py`, `hands/claude_sessions.py`, `hands/codex_sessions.py` + `actions/agents.py`, `actions/agent_jobs.py` |
| **Spotify "play X"** | Auren `spotify_play` | MPRIS + `OpenUri` + vision on the green button + MPRIS verification |
| ~~Excalidraw~~ | — | **skipped** |

## 6. Hyprland / Wayland specifics that bit you before
- Hyprland 0.55+ Lua dispatch (above); `movecursor` silently stopped working on 0.56 → verified via dispatch wrapper.
- `/dev/uinput` is root-only by default.
- Wayland: no global key injection without `wtype`/uinput; no window list outside the compositor IPC.

## 7. Tech stack
| Concern | Choice |
|---|---|
| Compositor | Hyprland IPC (stdlib socket client) |
| Audio/media | `wpctl`, `playerctl`, `gdbus` MPRIS |
| Input | `evdev` (uinput), `wtype`, `wl-clipboard` |
| Capture/OCR | `grim`, `slurp`, `tesseract` |
| System | `psutil`, sysfs, `nmcli`, `bluetoothctl`, `brightnessctl`, `omarchy-*` |
| Apps | XDG desktop entries, `uwsm-app` |
| Logging | structured `logbus` with subsystem constants, credential redaction |

## 8. Tests
Kayra's pattern: fake compositor + recording runner (unit tier never touches the host), AST asserts (no `shell=True`, no kill-by-name, no import-time side effects), matrix test for the classifier, live tier needs a human.

## 8a. As built in v1.10 (D91)
| File | What it does |
|---|---|
| `hands/tools.py` | the one runner: `read()` (always runs), `change()` (recorded instead in a dry run), `wait_for()` polling, `Unavailable` |
| `hands/hyprland.py` | socket client, Lua-first dispatch, windows (by address, Jarvis's own excluded), window state toggles, workspaces, pointer moves |
| `hands/apps.py` | XDG entries with exact identity + aliases (files, terminal, browser, vs code …), open = focus or launch and wait, close and verify gone |
| `hands/keymouse.py` | `wtype` typing (stdin) and shortcuts (one call), clipboard, uinput mouse click/scroll, `release_all()` for panic |
| `hands/media.py` | MPRIS players via `gdbus`, volume on the real speaker Omarchy's keys and bar use (`omarchy-audio-output-sink` + `pactl`, F182; else `wpctl`) and the mic (`wpctl`), brightness (Omarchy script, ≥ 5 %), night light, do-not-disturb, clear notifications |
| `hands/system.py` | Wi-Fi, Bluetooth, lock / sleep / shutdown / restart, power profile, device questions (battery, CPU temp/load, memory, disk, uptime, IP, top process, time); **No-lock mode** (D188): the flag the idle plugin reads and the self-ending `systemd-inhibit` sleep block; `hyprland.wake_screen()` closes Omarchy's screensaver before Jarvis uses the screen |
| `hands/timers.py` | timers and reminders, saved across restarts, notification + spoken when due (not in standby or a call, v1.11) |
| `hands/screen.py` (v1.11) | focused-window `grim` at 2×, grey + invert on dark themes, Tesseract word boxes, whole-phrase find, overlay excluded; screenshots you ask for (`~/.jarvis/data/screenshots`, newest 30); **screen peek** (v1.32, D177): `peek(workspace, app, fmt)` captures another workspace by switching there with the slide animation off and straight back (always in `finally`, the same window refocused), or one window by its box; refuses a locked PC, a minimized window and switching during a share; in memory only |
Actions: `actions/desktop.py` (families A, B), `actions/system.py` (C–G) and `actions/screen.py` (L, v1.11: describe, read, copy text, click by text with risky words always asking, screenshots). Undo (M, v1.11): last 10 reversible actions from the last 5 minutes; irreversible ones say so. Sentences: `brain/fastpath/rules.py`. Probe: `python usertests/hands.py` (dry run) / `--live`. Not built yet: per-app volume, audio-output switch, display resolution/scale, screen recording, Bluetooth connect by name, reading notifications, "shut down in 30 minutes", layouts and "what's open where" beyond the list.

## 8e. The desktop layer (v1.44, D301, platforms P0)
Every caller talks to the window system through `hands/desktop.py`, never `hands/hyprland.py`. `desktop.*` forwards
to the backend picked once (`desktop.backend` = auto: Hyprland's signature first, then GNOME, then macOS; nothing
found: Hyprland). Two backends exist: Hyprland and macOS (P3 part 2, D303); GNOME answers "isn't available on
this desktop" until P2 ([plan](../planning/platforms/README.md)).
- **Windows and workspaces:** `windows`, `active`, `find`, `focus`, `close`, `window_state`, `go_to_workspace`,
  `move_to_workspace`, `bring_forward` (shows a scratchpad first), `place`, `place_next` (a window rule for the
  next window of an app), `hide_scratchpad`, `own_windows` (Jarvis's own, which `windows()` leaves out).
- **Screens and the pointer:** `monitors()` as plain data in layout points (turned for a rotated screen),
  `focused_monitor`, `overlay_layers(prefix)`, `cursor_pos`, `move_cursor`, `pause_animations` /
  `resume_animations` (the screen peek), `locked`, `wake_screen`.
- **Pictures:** `screenshot(box, file, scale, fmt, quality, output, saving)`, `screenshot_window(ident, …)` (a
  window's own picture, `Window.ident`), `pick_area()` (you drag a box). On Hyprland: `grim`, `grim -T`, `slurp`.
- **Keys:** `taken_keys()` and `load_keys(file)` for `hands/shortcuts.py`.
- **What a desktop may lack:** `can(feature)` and `need(feature, what)` before night light, do not disturb, clearing
  notifications, power profiles, a look at another workspace, the companion overlay and the Quickshell reader.
- **Typing and the clipboard:** `keymouse`'s four helpers are its only program calls; `keymouse.primary()` is the
  app shortcut key (ctrl; Cmd on a Mac), written `f"{primary()}+c"` wherever an app's own shortcut is meant.
- **On a Mac** (`hands/macos.py`, `hands/macos_input.py`, v1.45): windows from the window server, front to back
  (the front one counts as the most recent); focus, close, minimise, move and resize through the Accessibility API;
  maximize fills the screen without the menu bar and the Dock, and a second maximize puts the window back.
  Workspaces have no names (`current_workspace()` is ''); "workspace N" presses Ctrl+N (Mission Control's "Switch
  to Desktop N", switched on once); a hidden `special:` workspace becomes a real minimise; moving a window to
  another Space, float, pin, `pick_area()` and every `can()` feature say "isn't available on a Mac" (a screenshot of
  an area is one step there: `desktop.screenshot_picked`, macOS's own crosshair). Keys, text
  (any language, emoji too), clicks and the wheel are Quartz events; "cmd"/"command" and "option" are key names.
  Pictures come from `screencapture`, scaled and written as PPM, PNG or JPEG with ImageIO. Without the
  Accessibility or Screen Recording permission Jarvis says which one to switch on. Every call into macOS is in the
  small functions at the end of each file, which the tests replace (`tests/test_macos_desktop.py`).
- **The system on a Mac** (v1.45 part 3): `media.py`, `system.py` and `audio/devices.py` each have a `_mac()`
  switch that sends their public functions to `hands/macos_media.py`, `hands/macos_system.py` and
  `audio/macos_audio.py`; the Linux code below it is unchanged. Volume and the microphone's level through
  AppleScript (the microphone's mute = level 0 and back); Music and Spotify through AppleScript, anything else
  through the media keys (state "Unknown", which play/pause's check accepts); brightness of the built-in screen
  through DisplayServices; who has the mic = "an app" (CoreAudio, not while Jarvis records itself); Wi-Fi with
  `networksetup` (the name needs the Location permission), Bluetooth with `blueutil`; lock = Ctrl+Cmd+Q, sleep
  `pmset`, shut down and restart through System Events; No-lock = `caffeinate`; battery, memory, uptime, CPU and
  the top program from `pmset`, `vm_stat`, `sysctl`, `ps`. Hands-free on a Mac's speakers says "plug in
  headphones" (no echo canceller). Night light, do not disturb, clearing notifications, power profiles and the CPU
  temperature say unavailable (`tests/test_macos_system.py`).
- **Apps on a Mac** (v1.45 part 4, `hands/macos_apps.py`): `apps.py` reads the `.app` bundles (~/Applications
  first, /Applications, /System/Applications, their Utilities, Chrome's web apps, Finder) instead of desktop
  entries, known by bundle id (each window's `app` on a Mac) and named by folder; the Mac's own aliases (files =
  Finder, browser = the default from LaunchServices, terminal = iTerm or Terminal). Open = `open -b`; close = quit
  through AppleScript (never with a Claude Code terminal among its windows, F26); "out of sight" (D204) = minimised,
  and "on workspace N" switches to desktop N before the app opens. Jarvis's own windows (the web UI, the reader)
  are the UI Chrome profile's app windows, found by that profile on their process's command line
  (`tests/test_macos_apps.py`).
- **The Jarvis app on a Mac** (v1.45 part 5, D305, `macos/launcher/`): a signed Swift menu-bar app starts Jarvis
  and holds its permissions. For `hands/`: `shortcuts.apply()` writes the keys to `keys.json` in the runtime folder
  (Mac key codes; Super = Cmd+Option there), which the app registers as global hotkeys, and
  `macos_system.notify()` leaves notifications in `notify/` for the app to show as Jarvis
  (`tests/test_macos_launcher.py`).

## 8c. Fixes 2026-11-21 (BUGS.md F26, F35, F36)
- **Protected windows (F26):** a terminal whose title says "claude" (a Claude Code session) is never closed by Jarvis
  (`hands/apps.py protected`, checked in `close_windows`, so every close path refuses). Moving or focusing it is
  still allowed.
- **The Claude desktop app (F133):** "close" means taking its window off the screen: it is moved to the hidden
  `special:minimized` workspace (`apps.HIDE_ONLY`), never closed or quit, so its background process keeps running.
  "close claude" says "Claude is off your screen (it keeps running in the background)".
- **Close everything (F134):** `windows.close_all {keep, then}` (floor: one question, or one countdown at free)
  closes every window on every workspace in one step: all close requests go out at once (apps still get to save),
  then one wait (6 s). A window still open (asking to save) is never forced, and `then` (shutdown / restart) is
  then NOT done: Jarvis names the app instead. Minimized windows and a Claude Code terminal are left; the read-back
  says the terminal ends with a shutdown. Instant rule: "close everything (except X) (and shut down / restart)";
  Claude's `apps` tool has op close_all. The usertest example keeps "*" (closes nothing).
- **Closing by workspace (F26):** `app.close` takes an optional `workspace` (only that app's windows there), and
  `windows.close_workspace` closes every window on a workspace except protected ones and the apps in `keep`
  (floor: always asks). The question names each window and the workspace. `windows.list` gives each window's
  title and marks protected ones, so the brain can answer "what's on workspace 5?" before closing anything.
- **Switching to a window by its title (F36):** `window.focus_title` focuses the one window whose title holds
  the words ("the Meet tab" when that tab is in front of its browser window). None or several matches are said;
  a tab behind others needs the browser part (v1.20).
- **Screen reading (F35):** every layer named `jarvis-…` (overlay, input, speech bubble) is left out of the OCR.
- **Reading for a brain (F122):** an instant "read this" rule speaks at most 80 words. When a brain asks
  (`screen.read full=true`), it gets up to 1500 words, read with Tesseract's page mode (`--psm 3`) in its own
  reading order, so a side panel comes out as one block instead of being mixed with the rest of the window.
  Clicking by text still uses the sparse mode (`--psm 11`), which finds lone buttons best. A call's chat is read
  from the page instead (`web.call_chat`, browser.md).

## 8d. The screen agent (v1.30, D140, D141)
When the page's accessibility tree and OCR can't find a thing (an icon, an empty search box, Chrome's own share
dialog, another app), `services/screen_agent.py` looks at the screen and acts, one step at a time:
1. `hands/screen.screen_shot()`: the focused monitor 1024 px wide with a faint grid every 50 px, numbered every
   100 (from Auren, D143: the model reads positions off it; numpy + zlib PNG, ~240-450 KB, ~0.3 s), mapped back to layout points (the 2.25x laptop gives
   1440x900 in the same points the pointer uses, so no scaling error), shrunk only past 1568 px; ~0.3 s; kept in
   memory. Never taken while a password, bank, payment or sign-in window is on screen (`PRIVATE_WINDOW`).
2. Claude (Haiku; Sonnet after a step that changed nothing or when Haiku is stuck), in ONE warm look-only process
   per task (F51: started while "click X" still tries the faster ways; 2nd look 3.3 s vs 6.9 s cold), answers ONE
   JSON step: click a
   point (with the label of what it is), type or replace text (its own writing too), press any key or shortcut,
   done or stuck (D331).
3. The step goes through the gate: `screen.point` glides the real pointer there (`keymouse.glide`: 12 eased steps,
   0.35 s) and clicks; a risky label (Send, Share, Delete …) or no label asks first; never on Jarvis's own layers.
4. A fresh picture checks it; at most 20 steps and 180 s (D331; was 8 and 60). The brain may ask for Sonnet from
   the first look (`hard`) for writing or fixing text. The agent's Ctrl+W, Ctrl+Q, Alt+F4, Ctrl+Alt+Delete and
   Super shortcuts always ask (`actions/screen.keys_risk`); its own writing is risk "loss" (a countdown at free); a
   `replace` step selects everything first (F500). It works the same in any app: VS Code, a terminal, a site.
"Click X" uses it last: page tree on the tab in front (`web.click`) -> OCR (`screen.click`) -> the agent, from an
instant rule and from the brain's `screen op click_text` alike (F501). A key press (`input.keys`) logs and returns
its keys and the window in front, and says it confirms nothing (F497); keyboard, clipboard and mouse actions live in
`actions/screen.py`.
A click is pinned to the window in front and the window under the point; `screen.point` re-checks both before it
clicks (F63). Typing outside a terminal is pasted, clipboard put back (F61); Ctrl+digit goes by physical key on
the uinput device (F62); `app.open` with a workspace moves and checks any app, after hiding a showing scratchpad (F64).
Privacy: `privacy.screen_agent` = ask (first look after each start asks) or allow; `screen_to_cloud = never` = off.
Try it: `python usertests/screen.py --look "click the Join now button"` (one look, no click), `--agent "…"` (real).

## 8b. Approved optimizations (2026-11-12, D42, D55, D62, D67)
- **Machine facts (D42):** `playerctl` is not installed here — `install.sh` adds it, and media control/state uses MPRIS over D-Bus in-process (events instead of polling). `mako` is not installed — Do-Not-Disturb goes through one notification abstraction that detects the available backend (here `omarchy-toggle-notification-silencing`; it is a toggle, so read the state first and record whether Jarvis changed it). `/dev/uinput` already carries an ACL on this machine; `doctor` tests by opening it, not by group name.
- **OCR quality (D55):** before recognition, crop to the focused window, upscale 2×, and invert when the theme is dark. RapidOCR (ONNX, CPU, same runtime as the speech stack) is compared with Tesseract on 30 of your own screenshots; the more accurate one becomes default.
- **The terminal (D334, replaces D62's allowlist):** each command of a line is judged by what it does (`actions/terminal.py`): read runs, change runs at task/free, loss is said first at free, sudo / system folders / downloads always ask, key files, disks, kill by name and hidden command lines never run; anything not recognised counts as loss. Pipes, `&&` and one redirect are chained by Jarvis, never a shell.
- **Dictation (D67, M2):** final STT segments typed into the focused app with `wtype`, long segments by clipboard paste; never into a field marked secret. *(As built, v1.13: each segment is an `input.type` action through the gate; secret-field detection is not built yet — Wayland gives no reliable way to see it.)*
- **Worker threads (D59):** OCR and screenshot processing run off the event loop.

---

## 9. Comparison — how to control a Linux desktop, why other tools fail on Wayland (added 2026-11-12)
Tags: **[doc]** your docs (Kayra `LINUX_AUTOMATION.md`) · **[judgment]** well-known Linux facts, not freshly searched · **[web]** none new here.

### 9.1 Why this matters
Most "desktop assistant" tutorials are written for X11 or Windows. On **Wayland** the compositor owns windows and input: apps cannot freely list windows, move the cursor or press keys. Tools that assume X11 silently do nothing — the same failure class as Kayra's Hyprland 0.55+ Lua change, where the old command returned an *error string* that looked like a reply **[doc]**.

### 9.2 Mechanisms compared
| Need | Options | Works on Hyprland/Wayland? | Chosen | Why |
|---|---|---|---|---|
| Window list/focus/move/close | `hyprctl` subprocess · **IPC socket client** · `xdotool`/`wmctrl` (X11) | socket ✅, hyprctl ✅ (slower), X11 tools ❌ (XWayland only) | **IPC socket + Lua dispatch wrapper** | no process spawn (~ms), exact window addresses [doc] |
| Type text / keys | `wtype` · `ydotool` · uinput · `xdotool` | wtype ✅ (needs compositor support), ydotool/uinput ✅ (needs permission), xdotool ❌ | **`wtype`, uinput fallback** | stdin text avoids shell quoting issues [doc] |
| Mouse click/scroll | uinput · `ydotool` · compositor dispatch | uinput ✅ (root-only by default) | **uinput via evdev + udev rule** | honest, one-time permission [doc] |
| Read UI text/controls | AT-SPI accessibility · OCR · app APIs | AT-SPI coverage uneven; OCR universal | **OCR (`grim`+`tesseract`) + browser AX tree** | works everywhere; AT-SPI later if needed [judgment] |
| Screenshots | `grim` · portal screenshot | grim ✅ (wlroots-style) | **`grim`/`slurp`** | fast, no dialog |
| Media | `playerctl` · MPRIS over D-Bus | ✅ | **`playerctl`, gdbus fallback** | per-app, excludes Jarvis's own audio [doc] |
| Volume/devices | `wpctl` (PipeWire) · `pactl` · `pamixer` | ✅ | **`wpctl`** | PipeWire-native [doc] |
| Launch apps | `gtk-launch` · `uwsm-app` · `xdg-open` | ✅ | **XDG entries + `uwsm-app`** | exact identity, then without spaces/hyphens/"app" and the first whole words of one name (F206); no fuzzy match (ended "open GitHub → Git GUI") [doc] |

### 9.3 Why other automation approaches fail
- **Fuzzy app matching** launches the wrong thing; exact XDG identity + ambiguity questions don't **[doc]**.
- **Concurrent actions** race (Kayra once sent keys to the wrong window); sequential mutating actions + verification don't **[doc]**.
- **Fixed sleeps** break on slow machines; readiness polling doesn't **[doc]**.
- **Reporting success on a reply** (Hyprland error strings) — count only a literal `ok` **[doc]**.
- **Unverified "Done"** erodes trust; every action re-reads state **[doc]**.

### 9.4 Best practices adopted
One injectable runner for every process start (testable with a recording runner) · compositor calls only through one wrapper · honest failure messages ("Install X") · power-target gate (Jarvis ≠ the computer) · undo stack for reversible actions only · never kill by name · see [automation-catalog](../planning/automation-catalog.md) for the full list.
