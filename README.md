<div align="center">

# Jarvis

**Talk to your Linux PC or Mac. It hears you, does the job, and answers out loud.**

A voice assistant for Arch Linux ([Omarchy](https://omarchy.org) · Hyprland · Wayland) and, in beta, **macOS**, with a
desktop character, a web UI and an Android app. Every action goes through one safety gate you control.

[![Release](https://img.shields.io/github/v/release/lucifer046/JARVIS?label=release)](https://github.com/lucifer046/JARVIS/releases/latest)
[![License: MIT or GPL-3.0](https://img.shields.io/badge/license-MIT%20or%20GPL--3.0-blue)](#license)
[![Python 3.13 | 3.14](https://img.shields.io/badge/python-3.13%20%7C%203.14-3776AB)](pyproject.toml)
[![Platform: Arch Linux | macOS beta](https://img.shields.io/badge/platform-Arch%20Linux%20(Omarchy%2C%20Hyprland)%20%7C%20macOS%20beta-1793D1)](#setup)
[![Android app](https://img.shields.io/badge/Android-download%20APK-3DDC84)](https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk)

**[Website](https://lucifer046.github.io/JARVIS/)** · [Setup](#setup) · [Everyday use](#everyday-use) ·
[Troubleshooting](#troubleshooting) · [Documentation](#documentation) · [User manual](docs/USER-MANUAL.md)

</div>

---

## What it does

Press **Super+Z**, speak, press **Super+Z** again. Known commands run instantly with no AI at all; everything else
goes to Claude through your own Claude Code login. Jarvis answers with a voice that runs on your own CPU.

It runs your desktop (apps, windows, media, volume, Wi-Fi, power, timers), works in your real Chrome, minds your
WhatsApp groups, answers hard questions in a reader, looks after your day, drives coding agents, and goes in your
pocket as an Android app. Everything, area by area: **[FEATURES](docs/FEATURES.md)**.

## Setup

About 15 minutes to talk to Jarvis; the full guide with every detail is the
**[User manual → Getting started](docs/USER-MANUAL.md#1-getting-started)** (and the
[website's install page](https://lucifer046.github.io/JARVIS/install/)).

**You'll need:** an Omarchy (Arch Linux, Hyprland) laptop or a Mac with macOS 13+, a microphone and internet; a
Claude account on a paid plan (Pro or Max); free accounts at [AssemblyAI](https://www.assemblyai.com/dashboard) and
[Groq](https://console.groq.com/keys); Google Chrome for the browser and WhatsApp; an Android phone for the app.

**1. Claude Code (the brain).** Jarvis has no AI account of its own: it runs Claude Code signed in with yours.

```bash
curl -fsSL https://claude.ai/install.sh | bash   # then run `claude`, sign in in the browser, and type /exit
```

**2. Two speech keys.** Copy your API key from the [AssemblyAI dashboard](https://www.assemblyai.com/dashboard) and
create one at [Groq → API Keys](https://console.groq.com/keys). Keep both at hand for step 4; they are stored in your
keyring (or `~/.jarvis/config/secrets.env`, readable by you only).

**3. Install Jarvis** (Arch and Mac; on a Mac install [Homebrew](https://brew.sh) first):

```bash
curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
```

It installs what is missing (asking for your password once), adds the shortcuts, the bar icon and a `jarvis`
command, and makes Jarvis start at every login. It is safe to run again. **Check:** `jarvis doctor`.

**4. The first-run wizard** starts by itself (later: `jarvis first-run`): your two keys, a microphone test, and your
name if needed. On a Mac it also opens **Accessibility** and **Screen Recording**: switch Jarvis on in each.
**Check:** press **Super+Z** (Mac: **Cmd+Option+Z**), say *"what's my battery?"*, press it again.

**Then, when you want them:**

| | What | Guide |
|---|---|---|
| 5 | **The browser** *(recommended)*: add the Open Browser Use extension to your Chrome profiles (web UI → Browser → Setup) | [manual §1 step 5](docs/USER-MANUAL.md#step-5-set-up-the-browser) |
| 6 | **WhatsApp** *(optional)*: link WhatsApp Web, load Jarvis's extension, pick your groups (web UI → WhatsApp → Setup) | [manual §1 step 6](docs/USER-MANUAL.md#step-6-connect-whatsapp), [§7](docs/USER-MANUAL.md#7-whatsapp) |
| 7 | **The phone app** *(optional)*: install the [APK](https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk), turn on phone access, pair; Tailscale only to use it away from home | [manual §13](docs/USER-MANUAL.md#13-the-phone-app) |
| | **macOS beta** details: permissions, the menu-bar app, Mac fixes | [manual: On a Mac](docs/USER-MANUAL.md#on-a-mac-beta) |

## Everyday use

| Key | Does |
|---|---|
| **Super+Z** | talk (press again to send) |
| **Super+A** | stop everything |
| **Super+Y** | yes to Jarvis's question |
| **Super+Shift+J** | open the web UI |
| **Super+Shift+R** | open or close the answer reader |

On a Mac, Super is Cmd+Option. Try *"open Files"* then *"close it"*, *"volume 20"* then *"undo"*, or *"explain how a
transformer works"*. What to say, area by area: the **[User manual](docs/USER-MANUAL.md)**.

Jarvis starts at login and restarts itself if it freezes. Turn it off, on or restart it from the bar panel, or with
`systemctl --user stop|start|restart jarvis`; its log is `~/.jarvis/logs/jarvis.log`.

### Updating

Jarvis checks for a new release every 6 hours. Press **Check for updates** in the web UI's sidebar (then
**Install**), or run `jarvis update`. A version that doesn't start is rolled back by itself
(`jarvis update --rollback` by hand). The phone app shows **Update** on Home. More: [manual §15](docs/USER-MANUAL.md#15-updates).

### Uninstalling

```bash
jarvis uninstall
```

It removes Jarvis and keeps your data in `~/.jarvis` (delete that yourself to remove it too). Only you can run it,
in your own terminal; `--dry-run` shows what it would do.

## Troubleshooting

| Problem | Fix |
|---|---|
| Jarvis doesn't answer | `jarvis doctor`, then `systemctl --user status jarvis` and the log. |
| "I can't answer that right now" | Claude is signed out or at its limit: run `claude` and sign in. |
| A key shows **not working** | Make a new key on that service's site and paste it in the web UI → You → API keys. |
| "I can't control Chrome" | Browser → Setup: add Open Browser Use to that profile. |
| The phone can't pair or connect | Phone access must be on; scan within 2 minutes; away from home it needs Tailscale. |

Everything else: **[User manual → Troubleshooting](docs/USER-MANUAL.md#18-troubleshooting)**.

## Your data and privacy

Everything Jarvis keeps is in `~/.jarvis/`. Your voice goes to AssemblyAI and Groq while you talk, and requests the
instant rules can't handle go to Claude; the voice, your memories and the safety gate stay local. The phone talks
only to your own PC. Details: **[SECURITY.md](SECURITY.md)** and [manual §17](docs/USER-MANUAL.md#17-settings-and-your-data).

## Documentation

| If you want to … | Read |
|---|---|
| see everything Jarvis can do | [FEATURES](docs/FEATURES.md) |
| learn to use it, or fix a problem | [USER-MANUAL](docs/USER-MANUAL.md) |
| see what changed | [CHANGELOG](CHANGELOG.md) · [phone app](mobile/CHANGELOG.md) · [updates/v1](updates/v1/README.md) |
| understand the design | [BLUEPRINT](docs/overview/BLUEPRINT.md) · [decisions](docs/overview/decisions.md) · [subsystems](docs/subsystems/) |
| work on the code | [CONTRIBUTING](CONTRIBUTING.md) (run from a clone, tests, releases) · [AGENTS.md](AGENTS.md) (the rules) · [known bugs](docs/fixes/BUGS.md) |

**Security:** [SECURITY.md](SECURITY.md) · **Code of conduct:** [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md)

## License

Jarvis is dual licensed: use it under the **[MIT License](LICENSE-MIT)** or the
**[GNU General Public License v3.0](LICENSE-GPL-3.0)**, whichever you choose. The code ported from Auren keeps its own
MIT licence ([ui/quickshell/LICENSE-AUREN](ui/quickshell/LICENSE-AUREN)).
