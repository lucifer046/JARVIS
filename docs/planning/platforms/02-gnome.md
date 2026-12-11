# P2 — Debian and Ubuntu with GNOME

Part of [the platforms plan](README.md). **Status: planned, for later.** Needs [P0](00-desktop-layer.md) and the
`apt` installer from [P1](01-debian-hyprland.md).

**In one sentence:** Jarvis runs on GNOME, Ubuntu's and Debian's default desktop, through a small GNOME Shell
extension that gives Jarvis what Hyprland's socket gives it today (windows, workspaces, screenshots, the pointer),
plus Jarvis's own virtual keyboard for typing.

| | |
|---|---|
| **Size** | ~1,500-2,000 new lines (about 400 of them JavaScript for the extension), ~50 changed (only inside P0's doors: `keymouse`'s helpers, `shortcuts._writer()`, `media.py`'s choice point) |
| **New files** | `jarvis/hands/gnome.py`, `extension/jarvis-gnome/` (`metadata.json`, `extension.js`, `indicator.js`) |
| **New dependencies** | none in Python. The extension uses only GNOME Shell's own libraries |
| **GNOME versions** | 48 (Debian 13), 50 (Ubuntu 26.04 LTS; the only Ubuntu supported, owner 2026-12-11); newer ones added as they come |
| **Visible change on Arch** | none: `gnome.py` is never imported when Hyprland runs |
| **Tested on** | Ubuntu 26.04 and Debian 13 VMs (GNOME runs well in a VM), plus GitHub's Ubuntu runner |

---

## 1. The problem GNOME poses

GNOME on Wayland protects the desktop from programs: a normal program can't list other windows, focus or move
them, switch workspaces, take a screenshot without asking, or type into another window. That is good for security
and is exactly what Jarvis needs to do. The tools Jarvis uses on Hyprland don't work on GNOME:

| Tool | Why it fails on GNOME |
|---|---|
| Hyprland's socket | not Hyprland |
| `wtype` (typing) | needs a Wayland protocol (virtual keyboard) that GNOME doesn't offer |
| `grim` / `slurp` (screenshots) | need a protocol (wlr-screencopy) that GNOME doesn't offer |
| `org.gnome.Shell.Eval` (run code in the shell) | switched off since GNOME 41 |
| `org.gnome.Shell.Screenshot` over D-Bus | allowed only for GNOME's own screenshot tools since GNOME 41 |
| `wmctrl`, `xdotool` | X11 only |

What does work, unchanged from Arch: PipeWire (volume, mic, echo cancelling), MPRIS (media), NetworkManager,
BlueZ, power profiles, logind (lock, sleep, shut down), the keyring, XDG app entries, `/dev/uinput` (Jarvis's own
virtual mouse, already used on Arch), and `wl-copy` / `wl-paste`.

## 2. The answer: a small GNOME Shell extension

A GNOME Shell extension runs inside GNOME itself, so it may do what outside programs may not. Jarvis's extension
does only what Jarvis needs and offers it on the session D-Bus as `org.jarvis.Desktop`:

| Method | What it does | Hyprland equivalent today |
|---|---|---|
| `Windows() → JSON` | every normal window: id, app id, title, workspace, minimised, maximised/fullscreen, box, pid, focus order | `ask("clients")` |
| `Active() → JSON` | the focused window | `ask("activewindow")` |
| `Focus(id)`, `Close(id)`, `Minimise(id)`, `Restore(id)` | as named (close asks the app to close, like Hyprland's `closewindow`) | dispatchers |
| `SetState(id, op)` | maximise, fullscreen, keep on top | `window_state` |
| `MoveResize(id, x, y, w, h)` | place a window | Lua `window.move/resize` |
| `Workspaces() → JSON`, `GoTo(n)`, `MoveTo(id, n, follow)` | list, switch, move a window without following | workspace dispatchers |
| `Monitors() → JSON` | name, box, scale, focused | `ask("monitors")` |
| `Screenshot(x, y, w, h, path)`, `ScreenshotWindow(id, path)` | a PNG to a file Jarvis owns (0600, runtime folder) | `grim` |
| `Pointer() → (x, y)`, `WarpPointer(x, y)` | where the pointer is; move it exactly | `cursorpos`, Lua cursor move |
| `WindowAt(x, y) → id` | the window under a point | `window_at` |
| `ClearNotifications()` | dismiss the notifications on screen | `omarchy-shell notifications dismissAll` |
| `Version() → string` | the extension's version, so Jarvis knows it matches | — |

Plus a small **top-bar indicator** (`indicator.js`, ~120 lines): Jarvis's state (idle, listening, speaking, muted)
as a dot, and a menu: Talk, Mute, Open the web UI, Open the reader. It stands in for Omarchy's bar panel.

**Size:** ~300 lines for `extension.js` (the D-Bus interface written in XML inside it, each method a few lines of
GNOME's `Meta`/`Shell` API), ~120 for the indicator, ~20 for `metadata.json`.

**Safety:** the extension acts only when asked over the session bus, which only your own user's programs can use;
that is the same reach Hyprland's socket gives any of your programs today. It refuses to act while the screen is
locked, never touches the lock screen or GNOME's own dialogs, and writes screenshots only into Jarvis's private
runtime folder. Every machine-changing call still goes through Jarvis's safety gate first. SECURITY.md gets a
paragraph on this.

**How it is installed:** `setup.py --desktop` on GNOME copies it to
`~/.local/share/gnome-shell/extensions/jarvis@jarvis.local/` and runs `gnome-extensions enable`. **On Wayland GNOME
loads a new extension only at the next login**, so the first-run wizard says "log out and back in once", and
`jarvis doctor` shows "GNOME extension: installed, waiting for a new login" until then. Updates of the extension go
the same way (`update.py` copies the new files; the new version loads at the next login; until then Jarvis keeps
using the old version's methods, checked through `Version()`).

### Alternatives weighed

| Option | Verdict |
|---|---|
| **A. Jarvis's own extension, installed from the repository** | **picked**: does exactly what Jarvis needs, nothing more; no outside party |
| B. Publish it on extensions.gnome.org | possible later; adds a review wait for every change. Not needed to work |
| C. An existing extension (for example "Window Calls") | covers windows only (no workspaces without following, screenshots, pointer); depends on another project's choices |
| D. The xdg-desktop-portal RemoteDesktop/ScreenCast portals only | they ask you to allow each session, can't list or focus windows; usable for typing and screenshots only |
| E. Ask the owner to use an X11 session | Ubuntu has dropped its X11 session; not a long-term answer |

## 3. `hands/gnome.py`: the backend (~350 lines)

The same functions as `hyprland.py` (P0's interface), each one D-Bus call to the extension through `gdbus call`
(already used by Jarvis for MPRIS and logind, so no new library). Differences it handles:
- **Window ids:** GNOME's own window id (stable while the window lives) becomes `Window.address`.
- **Workspaces:** GNOME numbers them from 0 and, with dynamic workspaces on, keeps one empty one at the end.
  `gnome.py` speaks in Hyprland's 1-based numbers, so "workspace 2" means the same on both. `empty_workspace()` is the
  last (always empty) one; moving WhatsApp "out of sight to workspace 5" creates workspaces up to 5 if needed.
- **`can()`:** `workspaces` yes; `overlay` no; `share_picker` no; `night_light`, `dnd`, `power_profiles` yes.
- **`locked()`:** `org.gnome.ScreenSaver.GetActive` (works without the extension).
- **`pause_animations()`:** `gsettings set org.gnome.desktop.interface enable-animations false` and back.
- **Without the extension** (not installed yet, or waiting for login): every window call raises
  `tools.Unavailable("the Jarvis GNOME extension isn't active yet: log out and in once")`, and Jarvis still runs.

## 4. Typing, keys and the pointer

| Need | Plan | Alternatives |
|---|---|---|
| Key combinations (Ctrl+L, Ctrl+2 …) | Jarvis's own `/dev/uinput` keyboard: **already used on Arch** for physical key presses (`keymouse._press_physical`) | `ydotool` (also uinput, plus a daemon); the RemoteDesktop portal (asks each session) |
| Typing text | short plain ASCII text: the uinput keyboard, key by key; anything else (Hindi, emoji, long text): the clipboard and a paste key (Ctrl+V, Ctrl+Shift+V in terminals), then the old clipboard put back. Jarvis already pastes this way when `wtype` can't (`keymouse._paste`) | the RemoteDesktop portal's keysym typing |
| Clicks and scrolling | the uinput mouse (already on Arch) | — |
| Moving the pointer to an exact spot | the extension's `WarpPointer` | a uinput absolute device (needs per-screen scaling; less exact) |

All of this goes behind `keymouse`'s helpers from P0 (`_send_text`, `_send_keys`, `_pointer_*`); `type_text`,
`press_keys` and their callers don't change. The uinput keyboard follows the keyboard layout GNOME has set: for a non-US layout, text goes through the clipboard
path so letters are never wrong.

## 5. Screenshots and reading the screen

`hands/screen.py` asks `desktop.screenshot(box, file)`: on Hyprland `grim` as today; on GNOME the extension's
`Screenshot`. OCR stays `tesseract`. The screen peek ("what's on workspace 3") works the same way: switch, grab,
switch back, with animations paused. **Alternative:** the Screenshot portal: no extension needed, but GNOME may show a
dialog, and it's slower (~300 ms more).

## 6. The talk keys

GNOME's own custom shortcuts (`org.gnome.settings-daemon.plugins.media-keys custom-keybindings`, set with `gsettings`)
run `jarvis ctl talk` and the others, exactly like the Hyprland binds. `hands/shortcuts.py` gains a GNOME writer
(~120 lines, behind P0's `_writer()`) next to the Lua one and P1's classic one, and `taken_keys()` reads GNOME's window-manager, shell and
media-key settings to warn about clashes (GNOME uses Super for its overview; Super+Z, Super+Y and Super+Shift+J are
free by default). **Alternative:** the extension grabs the keys itself (`Main.wm.addKeybinding`): would give key
release events too, but needs the extension active before the keys work.

## 7. The rest of the hands

| Feature | GNOME plan |
|---|---|
| Night light (behind `media.py`'s P0 choice point, like DND) | `gsettings org.gnome.settings-daemon.plugins.color night-light-enabled` |
| Do not disturb | `gsettings org.gnome.desktop.notifications show-banners` |
| Clear notifications | the extension's `ClearNotifications` |
| Brightness | `brightnessctl` (works through logind without extra groups) |
| No-lock mode | `gnome-session-inhibit --inhibit idle:suspend` for the chosen time (GNOME ignores Omarchy's flag file) |
| Lock, sleep, shut down | `loginctl lock-session`, `systemctl` (as today) |
| Presence ("away" when locked) | `locked()` above |
| Volume, mic, media, Wi-Fi, Bluetooth, power profiles, battery | unchanged Linux code |
| Apps | unchanged: XDG entries; windows found through the extension |
| WhatsApp out of sight | `desktop.out_of_sight()` (P0): open, wait for its window, `MoveTo(id, 5, follow=false)`. A short flash on your current workspace is possible (GNOME places new windows where you are); the alternative is opening it minimised |
| Study mode | works (windows and closing through the extension) |
| Hand gestures | the uinput mouse; exact moves through `WarpPointer` |

## 8. What GNOME can't have, and the alternatives

| Lost | Why | Alternative |
|---|---|---|
| The companion character and its speech bubble | GNOME has no overlay layer for outside programs (no layer-shell) | later, optional: draw it inside the extension with GNOME's own widgets (~600 more lines of JavaScript), (KDE Plasma has layer-shell, but it is not planned) |
| The Quickshell answer reader | same reason | the web reader (exists today, `ui.reader = web`) |
| Omarchy's bar panel | not Omarchy | the extension's top-bar indicator (§2) |
| Automatic window choice in a Meet screen share | GNOME's portal always shows its own picker | Jarvis clicks Share in Meet and says "pick the screen in the dialog"; you click once |
| Hiding Jarvis from screen shares | needs the compositor's help | not needed without the companion overlay |

## 9. Installer changes (on top of P1)

`install.sh`'s `apt` path checks the session: Hyprland → P1's packages; GNOME → the same minus `wtype grim slurp`
(useless on GNOME), plus `gnome-session-bin` if missing. `setup.py --desktop` installs the extension, the GNOME
shortcuts and a `.desktop` launcher entry. `uninstall.sh` removes the extension folder and Jarvis's custom shortcuts
(and nothing else of GNOME's settings).

## 10. Tests

- `gnome.py` against a fake `gdbus` (the tests already fake subprocess calls): every interface function, the
  0/1-based workspace mapping, "extension not active" saying unavailable.
- The extension's JavaScript: a small set of checks with `gjs` in CI (the D-Bus XML parses; each method answers on a
  fake window list). Live checks in the VMs: `usertests/hands.py --gnome`.
- `shortcuts.py`'s GNOME writer: the exact `gsettings` commands, and clashes found.
- **Arch guard:** the backend-choice test from P0 (Hyprland wins), and the whole suite green on Arch.

## 11. Pros, cons, what is lost, alternatives

| | |
|---|---|
| **Pros** | Jarvis on the most used Linux desktop; most of Linux's hands work as on Arch; screenshots without prompts; free VM testing; the extension also works in GNOME's X11 session where one still exists |
| **Cons** | the extension must be checked with each GNOME release (about every 6 months, a version line in `metadata.json`, sometimes an API change); a log-out-and-in after installing; JavaScript is a second language in the repository (rules §1b apply to it too) |
| **What is lost vs Arch** | the companion and its bubble, the Quickshell reader, automatic screen-share picking, Omarchy's bar panel (an indicator instead) |
| **Alternatives** | the companion inside the extension as P2c. KDE Plasma (KWin scripts, layer-shell) was weighed and is not planned (owner, 2026-12-11) |

## 12. Docs to update when built (§7c)

README and `site/src/pages/Install.vue` (GNOME: the log-out-once step), USER-MANUAL (what differs on GNOME), FEATURES,
CHANGELOG, SECURITY.md (the extension's D-Bus interface and its limits), `docs/subsystems/hands.md`, the website's
`Features.vue` and `Help.vue` (the "extension not active yet" fix), decisions.md, and the update log.
