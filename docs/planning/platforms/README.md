# Jarvis on more platforms — the plan (P0 to P3)

**Start here.** This folder plans how Jarvis grows from one platform (Arch Linux with Hyprland, on Omarchy) to four,
without changing how it runs on the first one. Nothing here is built yet.

| | |
|---|---|
| **Last updated** | 2026-12-11 |
| **Status** | **P0 built as v1.44 (2026-12-11, D301)**; **P3 (macOS) being built as v1.45 (D303)**, on the branch `platforms-macos`; P1 and P2 planned, for later, each on its own |
| **Asked for** | the owner, 2026-12-11: grow Jarvis to Debian/Ubuntu with Hyprland, Debian/Ubuntu with GNOME and macOS; skip Windows; "my own Arch plus Hyprland code won't break". Order changed the same day (D303): macOS first, after P0; P1 and P2 later, each on its own |
| **Decision** | taken when P0 starts (the next free D-number in [decisions.md](../../overview/decisions.md)); this plan is the proposal |

## The four steps

| Step | Plan | What it delivers | Depends on |
|---|---|---|---|
| **P0** | [00-desktop-layer.md](00-desktop-layer.md) | One door for everything that touches the OS (windows, screen, typing, system, apps, keys), **shaped for all four platforms at once**, with today's Hyprland and Linux code behind every door, unchanged. Setup learns which system it is on. **Nothing changes for the user** | nothing |
| **P1** | [01-debian-hyprland.md](01-debian-hyprland.md) | Jarvis on Debian 13 and Ubuntu 26.04 LTS running Hyprland: `apt` in the installer, Hyprland's older config format, the extras Omarchy gave for free | P0 |
| **P2** | [02-gnome.md](02-gnome.md) | Jarvis on Ubuntu/Debian with GNOME (Ubuntu's own desktop): a small GNOME Shell extension, typing through Jarvis's own virtual keyboard, screenshots through the desktop portal | P0, P1 (the `apt` installer) |
| **P3** | [03-macos.md](03-macos.md) | Jarvis on macOS (Apple Silicon and Intel): a small signed launcher app (no paid Apple account), a Mac backend, Homebrew in the installer | P0 |

**How the work is split (owner, 2026-12-11):** the shared groundwork for every platform is done **once**, in P0:
every line of your code that calls the OS changes there, a single time, in the shape GNOME and the Mac need. Then
each platform is built **on its own**, one after the other, each tested on its own system before the next starts.
All platforms' code in one go was weighed and not picked: GNOME and Mac code can't be tested on Arch, it would sit
untested for weeks, each step teaches the next, and separate steps keep separate rollbacks (P0 §1).

**Order changed (D303, 2026-12-11):** P3 is built first, straight after P0, without P0's week of use (the owner:
P0 works well; the three steps don't depend on each other). P3 builds the shared pieces P1 and P2 would have made
first (P3 §0.1). The reasons below were the first order's.

Why the first order was P1, P2, P3:
- **P1 is the cheapest step after P0:** the Hyprland backend already works; only the installer and the parts Omarchy
  provided change. It also proves the P0 layer on a second system with almost no new code.
- **P2 reuses P1's `apt` installer** and Linux's shared tools (PipeWire, NetworkManager, BlueZ, MPRIS, the keyring),
  so only the desktop part is new.
- **P3 is the biggest step:** almost every tool is different on a Mac. By then the layer has been used by three
  desktops and its shape is settled.
- **Windows is skipped** (owner, 2026-12-11): Jarvis is built on Unix ideas (sockets, file permissions, shell tools),
  so Windows would change the most code for the fewest likely users. It stays under "v3 and later" in BUILD-ORDER.

---

## 1. The promise: Arch + Hyprland never breaks

This is the first rule of every step. Each plan repeats how it keeps it.

1. **Today's code is moved, never rewritten.** `jarvis/hands/hyprland.py` stays where it is and becomes the
   `hyprland` backend as it is. P0's change to it is only renames and new named functions in place of raw commands;
   its behaviour stays the same line for line.
2. **Detection picks Hyprland on your machine, always.** The backend is chosen once at start: Hyprland when
   `HYPRLAND_INSTANCE_SIGNATURE` is set (as today), then GNOME, then macOS. A setting `desktop.backend`
   (`auto` by default) can force one. A test pins "Hyprland's signature present → hyprland", whatever else is set.
3. **New backends load only when chosen.** `gnome.py` and `macos.py` are imported only when they are picked, so
   their libraries (for example PyObjC on a Mac) are never needed, loaded or installed on Arch.
4. **The Arch installer path doesn't change.** `install.sh` and `setup.py` keep the `pacman` and Omarchy path as it is;
   `apt` and `brew` are separate branches. A test compares `install.sh --dry-run` on Arch before and after: the same
   commands, in the same order.
5. **Every existing test keeps passing, untouched in meaning.** The ~2,150 tests run on Arch with the fake Hyprland
   socket as today. About 31 test files patch `hyprland.*`; they keep patching the same module (P0 keeps the names).
   P0 also records the exact commands Jarvis runs on Arch (typing, keys, screenshots, volume, Wi-Fi) and checks
   they stay the same.
6. **Your own usertests decide "done".** Each step ends with the hands, screen, share, WhatsApp, study-mode and
   companion usertests on your Arch machine (`usertests/hands.py`, `screen.py`, `whatsapp.py` …), and the voice-path
   timings compared with the last ones. A step that slows the voice path is not done.
7. **One branch per step and a backup.** Each step is built on its own branch; `update.py` keeps its rollback.
8. **CI checks the other systems; your machine checks yours.** GitHub Actions runs the tests on Ubuntu and macOS
   runners (added in P0), so a change for one system can't quietly break another.

## 2. Everything that is OS-bound today

What the plans have to cover, by area (from a read of the code on 2026-12-11):

| Area | Today (Arch + Hyprland + Omarchy) | Where |
|---|---|---|
| Windows, workspaces, focus, cursor | Hyprland's socket (`hyprland.py`, ~30 functions; ~230 calls in 37 files; raw `ask("monitors"/"clients"/"activewindow"/"layers"/"cursorpos"/"binds")` 23 times, raw Lua `dispatch` 4 times) | `hands/hyprland.py` and callers |
| Apps | XDG desktop entries, started detached, windows found through Hyprland | `hands/apps.py` |
| Typing, keys, clicks | `wtype` for text and keys, Jarvis's own `/dev/uinput` mouse, Hyprland for exact pointer position, `wl-copy`/`wl-paste` | `hands/keymouse.py` |
| Screen | `grim`/`slurp` screenshots, `tesseract` OCR, Hyprland for window boxes and the peek (workspace switch) | `hands/screen.py` |
| Volume, mic, media | PipeWire (`pactl`, `wpctl`, Omarchy's speaker script), MPRIS over `gdbus` | `hands/media.py`, `audio/devices.py` |
| Brightness, night light, do-not-disturb | Omarchy scripts (`omarchy-brightness-display`, `omarchy-toggle-nightlight`, `omarchy-shell notifications`), `brightnessctl` otherwise | `hands/media.py` |
| Wi-Fi, Bluetooth, power, battery, system numbers | `nmcli`, `bluetoothctl`, `powerprofilesctl`, `systemctl`, `loginctl`, `/sys` and `/proc` | `hands/system.py` |
| Sleep, lock, no-lock | logind over `gdbus`, `systemd-inhibit`, Omarchy's lock and its Stay awake (D321) | `hands/system.py`, `audio/devices.py` |
| Echo cancelling (hands-free on speakers) | PipeWire's `module-echo-cancel` | `audio/devices.py` |
| Keys to talk (Super+Z …) | written into Hyprland's `bindings.lua` | `setup.py`, `hands/shortcuts.py` |
| Companion, bar panel, answer reader | Quickshell (`qs`, a Wayland layer-shell overlay) and Omarchy's bar plugin | `ui/quickshell/`, `main.py`, `ipc/reader.py` |
| Screen share in Meet | Jarvis's own picker for `xdg-desktop-portal-hyprland` | `browser/share.py`, `extension/jarvis-share-picker` |
| Browser bridge (OBU) | the `open-browser-use` program, Linux build, sockets in `/tmp` | `browser/obu.py`, `setup.py` |
| WhatsApp and bridge hosts | Chrome's native-messaging manifests in `~/.config/google-chrome` | `setup.py`, `whatsapp/channel.py` |
| Keys and secrets | `secret-tool` (libsecret), or `secrets.env` 0600 | `core/config.py` |
| Sockets and runtime files | `$XDG_RUNTIME_DIR/jarvis` | `core/paths.py` |
| Start at login | a systemd user service | `systemd/jarvis.service`, `setup.py --service` |
| Install | `install.sh` with `pacman`, a udev rule for `/dev/uinput`, the `input` group | `install.sh` |

**Not OS-bound** (works anywhere Python 3.13 runs): the brain and Claude, the safety gate, memory, speech-to-text
(AssemblyAI and Groq, in the cloud), the voices (Supertonic and Phonon, ONNX), the web UI, the phone app and its
pairing, WhatsApp's logic, the calendar, the update checker. That is most of the ~45,000 lines.

## 3. The four platforms side by side

### What works where (after all four steps)

| Feature | Arch + Hyprland (today) | Debian/Ubuntu + Hyprland (P1) | Debian/Ubuntu + GNOME (P2) | macOS (P3) |
|---|---|---|---|---|
| Voice, brain, memory, web UI, phone app | ✅ | ✅ | ✅ | ✅ |
| WhatsApp assistant | ✅ | ✅ | ✅ | ✅ (WhatsApp kept minimised, not on a far workspace) |
| Open, close, focus apps and windows | ✅ | ✅ | ✅ (GNOME extension) | ✅ (Accessibility permission) |
| Workspaces: switch, move a window, "out of sight" | ✅ | ✅ | ✅ (extension) | ⚠️ switching only, through Mission Control's shortcuts; moving windows is impossible |
| Typing, key presses, clicks | ✅ | ✅ | ✅ (Jarvis's own virtual keyboard) | ✅ (Accessibility) |
| Screenshots, "what's on my screen", screen peek | ✅ | ✅ | ✅ (portal; asks once) | ✅ (Screen Recording; Apple asks again about monthly) |
| Volume, mic, media players | ✅ | ✅ | ✅ | ✅ play/pause/next for any player; "what's playing" for some |
| Brightness | ✅ | ✅ (`brightnessctl`) | ✅ | ⚠️ brighter/dimmer in steps, built-in screen only |
| Night light, do-not-disturb | ✅ (Omarchy) | ⚠️ night light through `hyprsunset` if installed; DND depends on the notification daemon | ✅ (GNOME settings) | ⚠️ only through two Shortcuts you make once (no API) |
| Wi-Fi, Bluetooth, battery, system numbers | ✅ | ✅ | ✅ | ✅ (two small Homebrew tools) |
| Power profiles | ✅ | ✅ | ✅ | ❌ (Low Power Mode needs an admin password) |
| Lock, sleep, shut down, restart | ✅ | ✅ | ✅ | ✅ (shut down asks macOS, which may ask to save documents) |
| No-lock mode | ✅ | ✅ (`hypridle`) | ✅ (GNOME's own idle settings) | ✅ (`caffeinate`) |
| Echo cancelling, hands-free on speakers | ✅ | ✅ | ✅ | ⚠️ macOS's own voice processing or headphones (see P3) |
| Keys to talk (Super+Z …) | ✅ | ✅ (`hyprland.conf`) | ✅ (GNOME custom shortcuts) | ✅ (the launcher app's global hotkeys) |
| Companion character, bar panel | ✅ | ⚠️ companion if Quickshell is installed; no Omarchy bar | ⚠️ no companion (no overlay layer); a top-bar indicator from the extension | ⚠️ no companion; a menu-bar icon from the launcher |
| Answer reader | ✅ Quickshell or web | ✅ web (Quickshell if installed) | ✅ web | ✅ web |
| Automatic screen share in Meet | ✅ | ✅ (same Hyprland portal) | ⚠️ Jarvis clicks Share, you pick in GNOME's dialog | ⚠️ Jarvis clicks Share, you pick in Chrome's dialog |
| Browser bridge, Chrome profiles | ✅ | ✅ (Google Chrome .deb, not the Chromium snap) | ✅ (same) | ✅ if the bridge program ships a Mac build (checked in P3) |
| Hand gestures | ✅ | ✅ | ✅ (pointer through the virtual mouse) | ✅ (Accessibility) |
| Coding agents, Claude Desktop | ✅ | ✅ | ✅ | ✅ |
| Start at login | ✅ systemd | ✅ systemd | ✅ systemd | ✅ the launcher app, as a Login Item |

✅ works as on Arch, ⚠️ works with a limit, ❌ not possible there.

### Size and effort (estimates)

| Step | New lines | Changed lines | New files | New dependencies | Risk to Arch |
|---|---|---|---|---|---|
| **P0** desktop layer, every platform's doors | ~450-550 | ~1,300-1,600 (mostly renames and named helpers) | `hands/desktop.py`, CI workflow | none | **the only step that touches your code paths**: guarded by §1 |
| **P1** Debian/Ubuntu + Hyprland | ~600-800 | ~100 | none in `jarvis/` (installer, setup) | none | very low: separate installer branch |
| **P2** GNOME | ~1,500-2,000 (incl. ~400 JavaScript) | ~50 | `hands/gnome.py`, the extension folder | none (Python); the GNOME extension | very low: new backend, loaded only on GNOME |
| **P3** macOS | ~2,700-3,300 (incl. ~250 Swift) | ~100 | `hands/macos.py`, `hands/macos_system.py`, `macos/launcher/` | PyObjC (Mac only), two Homebrew tools | very low: new backend, loaded only on a Mac |
| Docs and website (all steps) | ~400-600 lines of text | | | | none |

Today Jarvis is ~45,000 lines; all four steps add about 11-15 %. "Changed" for P1-P3 is lines changed in existing
files: small, because P0 already made the doors they fill.

**Work, in sessions (estimates):** P0 about 3-4, then a week of use on your machine; P1 about 2-3 (plus a VM);
P2 about 4-5 (a VM); P3 about 6-8 (friends' Macs).

### Pros, cons and what each step costs you

| | P0 | P1 | P2 | P3 |
|---|---|---|---|---|
| **You get** | one door per OS job, so your code changes once for all platforms; CI; nothing visible | Jarvis for Hyprland users on the two biggest Linux families | Jarvis on Ubuntu's default desktop: by far the most Linux desktop users | Jarvis on Mac: the largest group of likely users after Windows |
| **Pros** | every later step gets cheaper; tests and code read the same as today | almost free after P0; tests on a free VM on your PC | most of Linux works as on Arch; free VM testing | fast Apple Silicon; a polished, app-like start (menu-bar icon, Login Item) |
| **Cons** | a large, mostly mechanical diff in ~40 files, in one step | Debian's Hyprland is older than Arch's (no Lua config); no Omarchy extras | a GNOME extension to keep up with GNOME releases (about once a year); typing needs a one-time group change | needs a real Mac to test; no Spaces control; permissions to switch on by hand once; many small tools differ |
| **What is lost** | nothing | Omarchy's bar panel, its lock/brightness meter scripts (plain tools instead) | the companion and Quickshell reader, automatic screen-share picking | moving windows between workspaces, the companion overlay, exact brightness, power profiles, CPU temperature, clearing notifications, automatic screen-share picking, echo cancelling on speakers (first version) |
| **Alternatives to get the same** | — | install Quickshell from source for the companion; `hyprsunset` for night light; a Waybar module for a bar icon | the extension's top-bar indicator (KDE Plasma would allow overlays, but it is not planned, §5) | minimise in place of a far workspace; a menu-bar icon in place of the overlay; Shortcuts for Night Shift and Focus; Apple's voice processing for echo cancelling |

## 4. Alternatives that were weighed for the whole plan

| Choice | Picked | Not picked, and why |
|---|---|---|
| How the work is split | P0 makes every platform's doors once; P1, P2, P3 one at a time | each step changing the lines it needs (your code edited three times); all platforms in one go (untestable on Arch) |
| How the backends are chosen | one `hands/desktop.py` with plain functions that forward to the backend module picked once at start | a class hierarchy with an abstract base class: more code and harder to read (AGENTS §1); a plugin system: not needed for three backends |
| Where the Hyprland code lives | stays in `hands/hyprland.py` | moving it to `hands/desktop/hyprland.py`: churn for nothing, and 31 test files would change |
| One installer or several | one `install.sh` that branches on `pacman` / `apt` / `brew` | three scripts: three copies of the same steps to keep in step |
| Testing other systems | GitHub Actions runners (Ubuntu, macOS) plus a VM (Ubuntu) and a real Mac (P3) | Docker only: no desktop, no audio, no Wayland; useful for the installer's dry run only |
| Mac permissions | a small launcher app signed with a certificate made on the user's own Mac | run from Terminal (Terminal gets every permission, no start at login); ad-hoc signing (permissions reset after updates); a paid Apple Developer account (the owner won't buy one) |
| GNOME window control | a small GNOME Shell extension (D-Bus) | `wmctrl`/`xdotool` (X11 only, not Wayland); the GNOME "Eval" D-Bus call (switched off since GNOME 41 for safety) |

## 5. Questions for the owner before P0 starts

1. ~~Debian 13 and Ubuntu 26.04 LTS only, or Ubuntu 24.04 LTS too?~~ Answered 2026-12-11: **Ubuntu 26.04 LTS only**
   (no 24.04, no interim releases such as 26.10), with Debian 13. Both ship Python 3.13, so uv never has to bring
   its own Python there.
2. ~~Is a Mac available for P3's live tests?~~ Answered 2026-12-11: friends with Macs test it from a branch on GitHub
   ([P3 §8](03-macos.md#8-testing-without-your-own-mac-owner-2026-12-11-friends-with-macs-test-it)).
3. ~~KDE Plasma as an optional step after P2 (P2b)?~~ Answered 2026-12-11: **not planned.** It stays an idea only:
   it would allow what GNOME blocks (overlays, window scripts), but nothing is planned or built for it.
