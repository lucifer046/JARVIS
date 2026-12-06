<div align="center">

# Jarvis

**Talk to your Linux PC. It hears you, does the job, and answers out loud.**

A voice assistant for [Omarchy](https://omarchy.org) (Arch Linux · Hyprland · Wayland), with a desktop character,
a web UI and an Android app. Every action goes through one safety gate you control.

[![Release](https://img.shields.io/github/v/release/lucifer046/JARVIS?label=release)](https://github.com/lucifer046/JARVIS/releases/latest)
[![License: MIT or GPL-3.0](https://img.shields.io/badge/license-MIT%20or%20GPL--3.0-blue)](#license)
[![Python 3.13 | 3.14](https://img.shields.io/badge/python-3.13%20%7C%203.14-3776AB)](pyproject.toml)
[![Platform: Omarchy](https://img.shields.io/badge/platform-Omarchy%20%7C%20Hyprland-1793D1)](https://omarchy.org)
[![Android app](https://img.shields.io/badge/Android-download%20APK-3DDC84)](https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk)

[Set up](#set-up-in-six-steps) · [What it can do](#what-it-can-do) · [Android app](#the-android-app) ·
[First five minutes](#your-first-five-minutes) · [Privacy](#your-data-and-privacy) · [Docs](#documentation) ·
[Developers](#for-developers) · [License](#license)

</div>

---

## What it feels like

Press **Super+Z**, speak, press **Super+Z** again.

```
You     open Chrome in my work profile and search for flight prices
Jarvis  Opened. Here are the results.

You     close everything and shut down
Jarvis  Close 6 windows on 3 workspaces, then shut down? (yes / no)

You     solve the question on my screen
Jarvis  Let me think about that. The answer is (b), 42 m/s. The full working is in the reader.

You     what are my agents doing?
Jarvis  Claude Code in site is waiting for you: it asks whether to run npm install.
```

Known commands run in under a millisecond with no AI at all. Everything else goes to Claude, through your own
Claude Code login. Jarvis replies with a local voice that runs on your CPU.

## What it can do

| | |
|---|---|
| **Hears you right** | Two speech engines hear every turn. English, Hindi and Hinglish all work, and names you teach it come out right. |
| **Runs your desktop** | Apps, windows, workspaces, media, volume, brightness, Wi-Fi, Bluetooth, power, timers, keys and mouse. |
| **Sees your screen** | Reads and clicks what is on screen. When words aren't enough, it moves the real pointer itself. |
| **Uses your real Chrome** | The right profile every time; acts on any site step by step; fast skills for YouTube, Gmail, Calendar, Meet. |
| **Minds WhatsApp** | Reads your community's groups, tells you what needs you, sends what you dictate after your yes. |
| **Answers hard questions** | Sonnet works them out; the full answer opens in a reader with formulas, code and tables. |
| **Looks after your day** | Work limit, study time, focus sessions, a study mode, and gentle reminders when it matters. |
| **Drives coding agents** | Starts and prompts Claude Code, Codex and Antigravity by voice, and tells you when they finish. |
| **Goes in your pocket** | An Android app: talk, type, files, screenshots and approvals with your fingerprint. |
| **Stays safe** | One safety gate for every change: you pick how careful it is, and you can undo, stop and audit. |

Everything, area by area: **[FEATURES](docs/FEATURES.md)**.

## Set up in six steps

About 20 minutes. Every step is explained in full, with checks, in the
**[User manual → Getting started](docs/USER-MANUAL.md#1-getting-started)**.

**1. Claude Code, signed in.** Jarvis thinks with Claude Code on your own Claude plan (Pro or Max); it has no AI
account of its own.

```bash
curl -fsSL https://claude.ai/install.sh | bash   # or: npm install -g @anthropic-ai/claude-code
claude                                           # sign in once in the browser, then /exit
```

**2. Two free speech keys.** One from [AssemblyAI](https://www.assemblyai.com/dashboard) and one from
[Groq](https://console.groq.com/keys). Jarvis hears every request with both.

**3. Install Jarvis** on your Omarchy laptop:

```bash
curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
```

It installs what is missing (asking for your password once), puts Jarvis in `~/.local/share/jarvis`, picks the
voice model that suits your CPU, adds the keyboard shortcuts, the bar icon and a `jarvis` command, and makes Jarvis
start at every login.

**4. The first-run wizard** starts by itself (later: `jarvis first-run`). It asks only a few questions: your two
keys and a microphone test (your name too, if your account has none). The voice and the safety level keep their
defaults; change them in Settings, or run `jarvis first-run --full`. Then Jarvis starts.

**5. The browser** *(for websites, Gmail, Meet, research)*. Jarvis works in your own Google Chrome through the
**Open Browser Use** extension. Open the **Browser setup** checklist: in the bar panel (click the Jarvis icon →
**Browser**, or key **7**), or in the web UI (**Super+Shift+J** → Browser → **Setup**). Click **Add** next to each Chrome profile, then **Add to Chrome** on the page that opens.

**6. WhatsApp** *(optional)*. Sign in to WhatsApp Web in Chrome, then in the web UI's WhatsApp → **Setup**: **Allow**,
**Open extensions**, and drag the folder **Show folder** opens onto that page. Then pick your community in
WhatsApp → Community & groups. [The full steps](docs/USER-MANUAL.md#step-6-connect-whatsapp).

| You'll need | Why | Cost |
|---|---|---|
| An Omarchy laptop with a microphone | Jarvis runs on Arch Linux with Hyprland | your own |
| A Claude account | the brain (Claude Code, `claude -p`) | your Claude plan |
| AssemblyAI and Groq keys | the two speech engines | free tiers |
| Google Chrome | the browser and WhatsApp (optional) | free |

**Updates** come from GitHub by themselves: Jarvis checks every 6 hours and asks before installing. You can also
press **Check for update** in the bar panel or **Update** in the web UI, say *"update Jarvis"*, or run
`jarvis update`. If a new version doesn't start, the old one comes back on its own.

## The Android app

Talk to Jarvis from your phone, type, browse your PC's files, get screenshots, and approve risky actions with your
fingerprint. It reaches your PC over your home Wi-Fi, or anywhere through [Tailscale](https://tailscale.com); never
over the open internet.

**[Download the APK](https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk)**
(Android 11 or newer, 64-bit phones, about 39 MB) · [all releases](https://github.com/lucifer046/JARVIS/releases)

1. Open the downloaded file on your phone. Android asks to allow installs from your browser or file manager: allow it
   once.
2. On the PC, turn on phone access and pair: the bar panel's **Phone** page, or the web UI's Settings, Devices.
   Scan the QR code with the app, check that both screens show the same 6 digits, and confirm on the PC.

The full guide: [User manual, The phone app](docs/USER-MANUAL.md#13-the-phone-app).

## Your first five minutes

1. **Talk:** press **Super+Z**, say *"what's my battery?"*, press **Super+Z** again.
2. **Do something:** *"open Files"*, then *"close it"*. Jarvis remembers what "it" was.
3. **Ask something hard:** *"explain how a transformer works, step by step"*.
4. **Take it back:** *"volume 20"*, then *"undo"*.
5. **Look around:** **Super+Shift+J** opens the web UI. Click the Jarvis icon in the bar for the quick panel.

The rest is in the **[User manual](docs/USER-MANUAL.md)**, including a full list of things to say.

| Key | Does |
|---|---|
| **Super+Z** | talk (press again to send) |
| **Super+A** | stop everything |
| **Super+Y** | yes to Jarvis's question |
| **Super+Shift+J** | open the web UI |
| **Super+Shift+R** | open or close the answer reader |

Change any of them in the web UI: Jarvis → Shortcuts.

## Your data and privacy

- **Everything Jarvis keeps is in `~/.jarvis/`**: settings, keys, history, memories, logs and models. The code
  folder holds only code, so deleting or re-cloning it never loses anything.
- **What leaves your PC:** your voice while you talk (to AssemblyAI and Groq), requests the rules can't handle
  (to Claude), and a picture of your screen only when you allow it.
- **What stays local:** the instant rules, the voice, the screen reading (OCR), your memories and the safety gate.
- API keys go in your keyring or `~/.jarvis/config/secrets.env` (readable by you only). They are never logged.

## Documentation

| If you want to … | Read |
|---|---|
| see everything Jarvis can do | [FEATURES](docs/FEATURES.md) |
| learn to use it, or fix a problem | [USER-MANUAL](docs/USER-MANUAL.md) |
| understand the whole design | [BLUEPRINT](docs/overview/BLUEPRINT.md) · [decisions](docs/overview/decisions.md) |
| see what was built, step by step | [BUILD-ORDER](docs/overview/BUILD-ORDER.md) · [updates/v1](updates/v1/README.md) |
| change the code | [AGENTS.md](AGENTS.md) (the rules) · [subsystems](docs/subsystems/) · [known bugs](docs/fixes/BUGS.md) |
| work on the phone app | [mobile/README.md](mobile/README.md) |

## For developers

<details>
<summary><strong>Run from a clone</strong></summary>

Python 3.13 or 3.14 on Linux. `uv` is used when installed.

```bash
python setup.py             # once: .venv, libraries, browser control, ~/.jarvis, speech and voice models, web UI
python setup.py --desktop   # once: keyboard shortcuts, the bar panel, "Jarvis" in the app launcher
python run.py               # start Jarvis (on a fresh clone it runs setup first)
python run.py doctor        # check the machine
python run.py ui            # open the web UI, logged in
```

Optional: `python setup.py --gesture` (hand gestures), `python setup.py --voice phonon|supertonic|auto` (change
the voice model), `python setup.py --service` (start at login).

</details>

<details>
<summary><strong>How it works</strong></summary>

```
 mic ─▶ speech-to-text ─▶ brain ─────────────▶ safety gate ─▶ hands ─▶ verify ─▶ voice
        AssemblyAI +       ├─ instant rules      one place for     desktop          Supertonic 3
        Groq Whisper       ├─ learned shortcuts  every change      or browser       or Phonon
                           ├─ Claude Haiku
                           └─ Claude Sonnet (questions)
```

Jarvis combines two earlier projects: Auren's accurate hearing, cloud brain and browser control, and Kayra's
local fast path and automations.

</details>

<details>
<summary><strong>Project layout</strong></summary>

```
setup.py  run.py  main.py   set up · start · wire the parts together
update.py  install.sh       updates from GitHub with rollback · the one-command install
jarvis/
  core/                     paths, config, log, events (used by everything)
  audio/ stt/ tts/          microphone, speech-to-text, the voice
  hands/ browser/ whatsapp/ desktop control, Chrome, the WhatsApp assistant
  actions/                  the safety gate and every action
  brain/                    the orchestrator, router, rules, Claude
  services/                 one turn: listen → decide → act → speak; day, study, proactive
  ipc/                      jarvis.sock, the web server, the phone listener
  cli.py  firstrun.py       commands, doctor and the first-run wizard
ui/quickshell/              desktop character, bar panel, answer reader (QML)
ui/web/                     web UI (Vue 3)
mobile/                     Android app (Flutter)
tests/  usertests/          automated tests · run-by-hand checks, one per feature
docs/  updates/             design docs · build log
```

Imports only go one way: `core` → `audio` → `stt`, `tts` → `hands`, `browser`, `whatsapp` → `actions` → `brain`
→ `services` → `ipc` → `cli` (enforced by `tests/test_layering.py`).

</details>

<details>
<summary><strong>Tests and checks</strong></summary>

```bash
uv run pytest               # automated tests
uv run ruff check .         # lint
python usertests/<name>.py --help   # run-by-hand checks (stt, tts, hands, screen, brain, companion …)
python run.py ctl watch     # every event live, in another terminal
python privacy_check.py --all   # nothing personal in the project (it also runs before every commit and push)
```

</details>

<details>
<summary><strong>Container image</strong></summary>

Jarvis installed in a clean Arch Linux, from the repository's
[Packages](https://github.com/lucifer046/JARVIS/pkgs/container/jarvis): run the tests or try the commands without
touching your own system. It isn't a working assistant: a container has no microphone, desktop or screen.

```bash
podman run --rm ghcr.io/lucifer046/jarvis                    # jarvis doctor
podman run --rm ghcr.io/lucifer046/jarvis uv run pytest -q    # the automated tests
podman run --rm -it ghcr.io/lucifer046/jarvis bash            # look around
```

Docker works the same way. The image is built from [Containerfile](Containerfile).

</details>

<details>
<summary><strong>Shipping an update</strong></summary>

Merge into `main`, raise `__version__` in `jarvis/__init__.py`, push. Every install sees it within 6 hours. For a
release: tag it on `main`, attach `jarvis-android-arm64.apk` (and its SHA-256), and publish the container image
(`podman build -f Containerfile`, then push `ghcr.io/lucifer046/jarvis` with the version and `latest` tags).

</details>

**Changes:** see the [changelog](CHANGELOG.md) and the [releases](https://github.com/lucifer046/JARVIS/releases).
**Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) · **Code of conduct:** [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · **Security:** [SECURITY.md](SECURITY.md)

**Status:** version 1 is built (steps v1.1 to v1.38, see [updates/v1](updates/v1/README.md)). Hands-free listening
and the Groq backup brain are paused for now. A fresh install on a second laptop is still to be tried. Version 2
starts after that.

## License

Jarvis is dual licensed: you may use it under the **[MIT License](LICENSE-MIT)** or the
**[GNU General Public License v3.0](LICENSE-GPL-3.0)**, whichever you choose. The code ported from Auren keeps its own
MIT licence ([ui/quickshell/LICENSE-AUREN](ui/quickshell/LICENSE-AUREN)).
