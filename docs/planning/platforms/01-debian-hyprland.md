# P1 — Debian and Ubuntu with Hyprland

Part of [the platforms plan](README.md). **Status: planned, for later.** Needs [P0](00-desktop-layer.md) first.

**In one sentence:** Jarvis installs and runs on Debian 13 and Ubuntu 26.04 LTS (the owner, 2026-12-11: 26.04 LTS only, no 24.04 and no
interim releases) when the desktop is
Hyprland, using the same Hyprland backend as Arch, with an `apt` installer and plain-tool stand-ins for what Omarchy
gave for free.

| | |
|---|---|
| **Size** | ~600-800 new lines, ~100 changed (P0 already made the doors this step fills: the key writer, the browser folders, the package names) |
| **New files** | none in `jarvis/` (the work is in `install.sh`, `setup.py`, `hands/shortcuts.py`, small fallbacks) |
| **New dependencies** | none in Python; system packages through `apt` |
| **Visible change on Arch** | none |
| **Tested on** | a Debian 13 VM and an Ubuntu 26.04 VM with Hyprland, plus GitHub's Ubuntu runner for the tests |

---

## 1. What is different from Arch + Omarchy

| Area | Arch + Omarchy | Debian/Ubuntu + Hyprland | Plan |
|---|---|---|---|
| Packages | `pacman` | `apt` | a second branch in `install.sh` (§3) |
| Hyprland version | the newest (Lua config, `bindings.lua`, Lua `dispatch`) | the distro's, usually older: the classic `hyprland.conf` format | `dispatch()` already falls back to the old form; keys and the share rule get a classic-format writer (§4) |
| Python | 3.13/3.14 from `pacman` | Debian 13: 3.13 ✓; Ubuntu 26.04: 3.13+ ✓ | the system's Python is used; uv still installs 3.13 if it were ever missing (it already can) |
| uv | `pacman -S uv` | not in the archives | uv's release archive for this CPU, downloaded and checked against a pinned SHA-256 (the same way `setup.py` gets the OBU program) |
| Node.js for the web UI | current | Debian 13: 20.19 ✓ (Vite 8 needs 20.19+ or 22.12+); Ubuntu 26.04: checked when P1 starts | build when the system's Node is new enough; else download the pre-built web UI for this version (§5) |
| Omarchy's scripts (brightness meter, night light, DND, lock, idle plugin, speaker finder) | present | absent | the plain fallbacks the code already has, plus three new ones (§6) |
| Bar panel | Omarchy's bar plugin | none (Waybar is common) | not provided; an optional Waybar module is listed as an alternative (§7) |
| Companion, Quickshell reader | `qs` from Omarchy | Quickshell isn't in the archives | runs if you build Quickshell yourself; otherwise the web reader (already exists, `ui.reader = web`) |
| Chrome | Google Chrome | Google Chrome `.deb` (x86-64 only); Ubuntu's Chromium is a **snap**, which can't start Jarvis's native-messaging hosts | the installer asks for Google Chrome on x86-64; Debian's Chromium `.deb` on ARM; the snap is detected and refused with a clear message |
| Keyring | gnome-keyring through Omarchy | may be none on a bare Hyprland | `secrets.env` (0600) when `secret-tool` finds no keyring: already the fallback |
| Screen-share picker | `xdg-desktop-portal-hyprland` | the same package from `apt` (version checked for `custom_picker_binary`) | same as Arch when the portal is new enough; otherwise you pick in the portal's own dialog |

## 2. The order of work

1. **Installer** (§3), so a clean VM can get Jarvis at all.
2. **Classic Hyprland config** (§4), so the talk keys work.
3. **Web UI without a new Node** (§5).
4. **Omarchy stand-ins** (§6).
5. **Browsers and native-messaging hosts** (§8).
6. **Docs, website Install page, usertests, CI.**

## 3. `install.sh`: the `apt` branch

Today step 1 stops on anything but Arch. After P1:

```
1. checks: pacman → the Arch path (unchanged, byte for byte)
           apt-get → the Debian path (new)
           anything else → stop, as today, naming the supported systems
```

The Debian path, in the same 7 steps as Arch:
1. Checks: `/etc/os-release` says Debian 13+ or Ubuntu 26.04 LTS (any other Ubuntu: stop and say which are supported); not root; Hyprland running or installed (else: "Jarvis
   needs Hyprland or GNOME on Debian/Ubuntu" with a link to the docs; GNOME arrives in P2).
2. Packages with `sudo apt-get install --no-install-recommends` (only missing ones):
   `git nodejs npm libsecret-tools pipewire pipewire-pulse wireplumber pulseaudio-utils libglib2.0-bin
   power-profiles-daemon network-manager bluez brightnessctl wtype wl-clipboard grim slurp tesseract-ocr
   tesseract-ocr-eng`. (`pulseaudio-utils` gives `pactl`; `libglib2.0-bin` gives `gdbus`.)
3. uv: from its release archive (pinned version and SHA-256), into `~/.local/bin`, if `uv` isn't on PATH.
4. `/dev/uinput`: the same udev rule, modules file and `input` group as Arch (these are the same on every Linux).
5. The code: the same git clone.
6. `python setup.py`: the same, with the Debian-aware steps below.
7. The `jarvis` command and the first-run wizard: the same.

`--dry-run` works on both paths. **Arch guard:** a test runs `install.sh --dry-run` with a fake `pacman` on PATH and
compares the printed commands with a saved copy from before P1.

`uninstall.sh`: the same file removal on both (it never removes system packages, as today).

## 4. Hyprland's classic config format

Three things write Hyprland config today, all in the Lua format:

| What | Today (Lua) | Classic format (P1) |
|---|---|---|
| The talk keys (Super+Z …) | `~/.jarvis/config/keys.lua`, loaded by one line in `bindings.lua` | `~/.jarvis/config/keys.conf` with `bind = SUPER, Z, exec, …`, loaded by `source = ~/.jarvis/config/keys.conf` in `hyprland.conf` |
| Reload after a change | `hyprctl reload`, then `configerrors` | the same |
| Hide Jarvis from screen shares | the Lua rule `JARVIS_NO_SHARE` | `layerrule = noscreenshare, jarvis` (where the Hyprland version has it); else `can("share_rule")` is no and the setting says so |
| Pause the workspace slide (screen peek) | Lua `set_workspace_slide` | `hyprctl keyword animation workspaces,0` and back |

How the format is chosen: by Hyprland's version (`j/version` on the socket) and by which file exists
(`bindings.lua` / `hyprland.lua` → Lua, `hyprland.conf` only → classic). The choice lives in `hyprland.py`
(`config_style()`), so `shortcuts.py` and `setup.py` ask one place; the classic writer sits behind P0's
`shortcuts._writer()`, so nothing that calls `shortcuts.py` changes. **Arch guard:** on Lua Hyprland every path is
today's; a test runs `shortcuts.apply()` against a Lua setup and expects today's exact `keys.lua`.

## 5. The web UI without a new enough Node.js

The web UI is built with Vite 8, which needs Node.js 20.19+ or 22.12+. Options:

| Option | Verdict |
|---|---|
| **A. Build when Node is new enough, else download the pre-built UI** (a `web-ui-<version>.tar.gz` attached to each GitHub release by a workflow, checked against a SHA-256 in the release notes file) | **picked**: works on every system, and the same file serves macOS later |
| B. Add NodeSource's apt repository | a third-party package source added to the user's system: more to trust, more to undo |
| C. Commit `ui/web/dist` to the repository | every UI change becomes a large binary-ish diff; the repo is public and stays readable |

`setup.py build_web_ui()` tries A's first half (as today), then the download. On Arch nothing changes: Node is new,
so it builds as today.

## 6. Stand-ins for Omarchy's tools

The code already falls back for brightness (`brightnessctl`), lock (`loginctl lock-session`) and the speaker
(`wpctl`'s default). New fallbacks, each chosen by what is installed, else "unavailable on this desktop":

| Feature | Omarchy | Fallback 1 | Fallback 2 |
|---|---|---|---|
| Night light | `omarchy-toggle-nightlight` | `hyprsunset` through `hyprctl hyprsunset temperature 4000` / `identity` | unavailable |
| Do not disturb, clear notifications | `omarchy-shell notifications` | `makoctl mode -a/-r do-not-disturb`, `makoctl dismiss --all` (mako) | `swaync-client -dn/-df`, `-C` (SwayNC) |
| No-lock mode | Omarchy's idle plugin reads Jarvis's flag | `systemd-inhibit --what=idle:sleep` (hypridle honours it by default) | unavailable |
| Lock | `omarchy-system-lock` | `loginctl lock-session` (hypridle's `lock_cmd` runs hyprlock) | — |
| The screensaver counts as "away" (presence, F198) | Omarchy's screensaver window | the lock state from `loginctl` | — |
| System update by voice | `omarchy-update` | `sudo apt update && sudo apt upgrade` through the gate (risk: high, asks every time) | — |
| Default coding agent | Omarchy's `defaults/agent` | the setting `agents.default` (already exists as the fallback) | — |

`hands/media.py` (248 lines) gains ~60, `hands/system.py` (356) ~40, `actions/sysadmin.py` ~15. All stay under 400.

## 7. The bar panel and the companion

- **Bar panel:** Omarchy-only. **Alternative:** a tiny Waybar custom module (a JSON line from
  `jarvis status --waybar`, ~40 lines) that shows the state and opens the web UI on click. Optional; only if asked.
- **Companion and Quickshell reader:** run when `qs` is installed (Quickshell built from source); `doctor` says how.
  Otherwise the web reader opens, as `ui.reader = web` does today.

## 8. Browsers and native-messaging hosts

`setup.py` writes the WhatsApp and bridge host manifests to `~/.config/google-chrome/NativeMessagingHosts` only.
P1 fills P0's `native_hosts_dirs()` with every Chromium-family browser `browser/profiles.py` knows and finds installed (`google-chrome`,
`chromium`, `BraveSoftware/Brave-Browser`). A snap Chromium (`/snap/bin/chromium`) is detected and reported: "Ubuntu's
Chromium snap can't talk to Jarvis; install Google Chrome (or Chromium as a .deb)". The OBU program already has
Linux x86-64 and ARM64 builds.

## 9. Tests

- `install.sh --dry-run` on a fake `apt-get` system: the expected commands; on a fake `pacman` system: today's.
- `shortcuts.apply()` in both formats; `config_style()` choice from version and files.
- Each fallback in §6 with fake tools on PATH (the tests already replace `tools.read` / `tools.change`).
- The manifest writer: one manifest per browser found; the snap refused.
- CI: the Ubuntu runner already runs the suite (P0).
- Live: `usertests/hands.py`, `screen.py`, `whatsapp.py`, `share.py`, `no_lock.py`, `system.py` in each VM.

## 10. Pros, cons, what is lost, alternatives

| | |
|---|---|
| **Pros** | the cheapest step: the Hyprland backend runs as is; the `apt` installer is reused by P2; free to test in a VM |
| **Cons** | Debian's Hyprland lags behind Arch's, so two config formats must be kept working; Hyprland inside a VM is slow without GPU passthrough (testing on a spare partition or USB install is faster) |
| **What is lost vs Arch** | Omarchy's bar panel; Omarchy's on-screen meters; the companion and Quickshell reader unless you build Quickshell; night light and DND only with hyprsunset / mako / SwayNC |
| **Alternatives** | Hyprland from a newer source (a PPA or building it) gives the Lua format, so only one writer is needed, but adds a third-party source; the Waybar module for a bar icon; Quickshell from source for the companion |

## 11. Docs to update when built (§7c)

README (a "Debian and Ubuntu" install part), `site/src/pages/Install.vue` (a second tab), USER-MANUAL (what differs
without Omarchy), FEATURES, CHANGELOG, `docs/subsystems/hands.md`, `core/platform.py`'s `apt` names, SECURITY.md (the
uv download and its checksum; the pre-built web UI download and its checksum), and the update log.
