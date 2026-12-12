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

**[Website](https://lucifer046.github.io/JARVIS/)** · [What it does](#what-it-does) · [Setup guide](#setup-guide) · [Phone and Tailscale](#step-7-the-phone-app-and-tailscale-optional) ·
[macOS beta (testers only)](#macos-beta-for-testers-only) · [Starting, updating and uninstalling](#starting-stopping-updating-and-uninstalling) · [Troubleshooting](#troubleshooting) ·
[First five minutes](#your-first-five-minutes) · [Privacy](#your-data-and-privacy) · [Developers](#for-developers)

</div>

---

## What it does

Press **Super+Z**, speak, press **Super+Z** again. Known commands run instantly with no AI at all; everything else
goes to Claude through your own Claude Code login. Jarvis answers with a voice that runs on your own CPU.

| | |
|---|---|
| **Hears you right** | Two speech engines hear every turn. English, Hindi and Hinglish work, and names you teach it come out right. |
| **Runs your desktop** | Apps, windows, workspaces, media, volume, brightness, Wi-Fi, Bluetooth, power, timers, keys and mouse. |
| **Uses your real Chrome** | The right profile every time; acts on any site step by step; quick skills for YouTube, Gmail, Calendar, Meet. |
| **Minds WhatsApp** | Reads your community's groups, tells you what needs you, sends what you dictate after your yes. |
| **Answers hard questions** | Claude works them out; the full answer opens in a reader with formulas, code and tables. |
| **Looks after your day** | Work limit, study time, focus sessions and gentle reminders. |
| **Drives coding agents** | Starts and prompts Claude Code, Codex and Antigravity by voice, and tells you when they finish. |
| **Goes in your pocket** | An Android app: talk, type, files, screenshots, and approvals with your fingerprint. |
| **Stays safe** | One safety gate for every change: you choose how careful it is, and you can undo, stop and audit. |

Everything, area by area: **[FEATURES](docs/FEATURES.md)**.

## Setup guide

About 30 minutes for everything; steps 1 to 4 (about 15 minutes) are enough to talk to Jarvis. Each step ends with
a **Check**. More detail on every step: the **[User manual → Getting started](docs/USER-MANUAL.md#1-getting-started)**.

| Step | What | Needed for |
|---|---|---|
| [1](#step-1-claude-code-the-brain) | Claude Code, signed in | everything Jarvis thinks about |
| [2](#step-2-the-assemblyai-and-groq-keys) | The AssemblyAI and Groq keys | hearing you |
| [3](#step-3-install-jarvis) | Install Jarvis | everything |
| [4](#step-4-the-first-run-wizard) | The first-run wizard | your keys and a microphone test |
| [5](#step-5-the-browser) | The browser *(recommended)* | websites, Gmail, Meet, research |
| [6](#step-6-whatsapp-optional) | WhatsApp *(optional)* | the WhatsApp assistant |
| [7](#step-7-the-phone-app-and-tailscale-optional) | The phone app and Tailscale *(optional)* | Jarvis on your phone; Tailscale only to use it away from home |

**You'll need:** an Omarchy laptop with a microphone and internet; a Claude account on a paid plan (Pro or Max);
free accounts at AssemblyAI and Groq; Google Chrome (for steps 5 and 6); an Android phone (for step 7).

### Step 1: Claude Code (the brain)

Jarvis has no AI account of its own: it runs **Claude Code** (`claude -p`) signed in with your Claude account.

```bash
curl -fsSL https://claude.ai/install.sh | bash   # or: npm install -g @anthropic-ai/claude-code
claude                                           # your browser opens: sign in and allow access, then type /exit
```

**Check:** `claude -p "say hello"` prints an answer.

### Step 2: The AssemblyAI and Groq keys

Jarvis hears every request with two speech engines at once: **AssemblyAI** (live, very good with names and an
Indian English accent) and **Groq Whisper** (Hindi and Hinglish). Both have free tiers.

1. **AssemblyAI:** sign up at [assemblyai.com](https://www.assemblyai.com/dashboard). Your API key is on the
   dashboard's first page: copy it.
2. **Groq:** sign up at [console.groq.com](https://console.groq.com/keys), open **API Keys**, click **Create API
   Key**, give it any name and copy it (Groq shows it only once).
3. Keep both at hand: the wizard in step 4 asks for them.

You can add or change them later in the web UI → **You → API keys**. Keys are kept in your keyring, or in
`~/.jarvis/config/secrets.env` readable by you only; they are never shown again or written to a log.

### Step 3: Install Jarvis

One command in a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
```

It installs the missing system packages (asking for your password once), lets Jarvis use the keyboard and mouse,
puts Jarvis in `~/.local/share/jarvis` with its libraries, voice model (Supertonic 3 on a strong CPU, the lighter
Phonon on a weak one) and web UI, adds the keyboard shortcuts, the bar icon, "Jarvis" in the app launcher and a
`jarvis` command, and makes Jarvis **start at every login**. Then it starts the wizard (step 4). It is safe to run
again: it only does what is missing.

**Check:** `jarvis doctor` shows every check with a tick, or what to do about it.

### Step 4: The first-run wizard

It starts by itself after the install (any time later: `jarvis first-run`). It asks only what Jarvis can't work
without:

1. **Claude:** only if it isn't installed or signed in yet (step 1).
2. **Keys:** paste the AssemblyAI key, then the Groq key (step 2).
3. **Microphone:** press Enter, say a sentence, and see what was heard.
4. **Your name:** only if your computer account has none.

The voice and the safety level keep their defaults; `jarvis first-run --full` asks about everything (the names
Jarvis must hear right, the voice and its speed, the safety level). Then Jarvis starts: the character appears
bottom-right and the Jarvis icon in the bar.

**Check:** press **Super+Z**, say *"what's my battery?"*, press **Super+Z** again. Jarvis answers out loud.

### Step 5: The browser

Jarvis works in **your own Google Chrome**, with your logins, through the **Open Browser Use** extension. It acts
only in the Chrome profiles where you add it, and only in tabs it opened itself.

1. Open the **Browser setup** checklist: the web UI (**Super+Shift+J** → **Browser → Setup**), or the bar panel
   (click the Jarvis icon in the bar → **Browser**, or press **7**).
2. Go down the list; each step lights up when it is done:
   - **Google Chrome is installed** (if not: `yay -S google-chrome`);
   - **Browser control is installed and linked** (the install did this; if not, run `python setup.py` in
     `~/.local/share/jarvis`);
   - **Open Browser Use in each profile:** click **Add** next to a profile, then **Add to Chrome** and **Add
     extension** on the page that opens. Repeat for each profile Jarvis may use (Personal, Work …);
   - **The default profile:** pick the profile Jarvis uses when you name none.

A profile shows **connected** while one of its Chrome windows is open; Jarvis opens one by itself when it needs it.

**Check:** say *"list my browser profiles"*, then *"open example.com"*. To use another profile, name it:
*"open github.com in work profile"*.

### Step 6: WhatsApp *(optional)*

The WhatsApp assistant reads the groups of **one community** you choose, tells you what needs you, and sends
replies only after your yes. It runs in **WhatsApp Web inside Chrome** with Jarvis's own small extension, so it
needs step 5. Open the web UI → **WhatsApp → Setup**; it walks you through these steps and lights each one up:

1. **Pick the Chrome profile** WhatsApp will live in (its switch is at the top of the checklist).
2. **Sign in to WhatsApp Web:** click **Open WhatsApp Web**; on your phone open WhatsApp → Settings → **Linked
   devices → Link a device** and scan the QR code. Tip: Chrome's ⋮ menu → **Cast, save and share → Install page as
   app** keeps WhatsApp in its own window.
3. **Let Chrome talk to Jarvis:** click **Allow** (once).
4. **Load the extension:** click **Open extensions** and turn on **Developer mode** (top right). Click **Show
   folder** and drag the `jarvis-whatsapp` folder onto the extensions page. (Or click **Load unpacked**, press
   **Ctrl+L**, paste the path that **Copy** put on the clipboard, and press Enter.)
5. **Reload the WhatsApp tab.** The checklist shows **connected** within a few seconds.
6. **Choose your community:** web UI → **WhatsApp → Community & groups**. Type its name and press **Switch**,
   press **1. Find my community**, then **2. Find all its groups**, tick the groups Jarvis may read and press
   **Confirm these groups**. Each group starts in **read only** mode: Jarvis reads and suggests, and sends nothing
   by itself.

**Check:** say *"check my WhatsApp"*. Later, if you like: **Watch my groups** (Jarvis checks every few minutes and
speaks only when something needs you), and each group's mode (read only, drafts or auto) with its limits.
The community's name and your groups stay on this PC, in `~/.jarvis/config/whatsapp.toml`.

### Step 7: The phone app and Tailscale *(optional)*

The Android app talks to Jarvis, types, browses your PC's files, takes screenshots and approves risky actions with
your fingerprint. It reaches the PC over your **home Wi-Fi**, or from anywhere through **Tailscale** (a private
network between your own devices). It never goes over the open internet.

**Do you need Tailscale?** Only if you want to use Jarvis from your phone away from the PC's network.

| Where you use the phone | What to install | Steps |
|---|---|---|
| **On the same Wi-Fi as the PC** (at home, in the same office) | The Jarvis app only | 7a and 7b |
| **Anywhere else** (mobile data, another Wi-Fi, travelling) | The Jarvis app **and** Tailscale, on the PC and the phone | 7a, 7b, 7c and 7d |

You can start with the same Wi-Fi and add Tailscale later without pairing again: once both have Tailscale, open
the app once on the same Wi-Fi as the PC and it learns the PC's Tailscale address by itself.

#### 7a. Install the app

On the phone (Android 11 or newer, 64-bit, with a fingerprint set up), download
**[jarvis-android-arm64.apk](https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk)**
(about 39 MB) and open it. Android asks to allow installs from your browser or file manager: allow it once.

#### 7b. Turn on phone access and pair

Phone access is **off** until you turn it on. On the PC:

1. Web UI → **Phone** → **Phone access: On** (or run `jarvis phone on`, or say *"turn on phone access"*).
2. Press **Pair a phone** (or `jarvis phone pair`). A QR code shows, valid for 2 minutes.
3. In the app, scan the QR code. Both screens show the **same 6 digits**: if they match, press **Same number, let it
   in** on the PC.

**Check:** the phone is listed under **Paired phones** with a lit light, and the app shows Jarvis's state. This
works on your home Wi-Fi straight away. **Only using it on the same Wi-Fi? You're done:** skip 7c and 7d. To use it
on mobile data or another Wi-Fi, set up Tailscale (7c and 7d).

**Updates:** the app updates itself. When a new release is out, it shows **Update** on Home (and in Settings → App →
Updates); **Changelog** beside it shows what the new version changes. Tap Update and Android asks you to confirm. Your
pairing and settings stay.

#### 7c. Tailscale on the PC

```bash
sudo pacman -S --needed tailscale            # install it
sudo systemctl enable --now tailscaled       # start it now and at every boot
sudo tailscale up                            # prints a link: open it and sign in (Google, GitHub, Microsoft …)
tailscale ip -4                              # your PC's Tailscale address, 100.x.y.z
```

- **It starts by itself:** `enable --now` makes `tailscaled` start at every boot, and it stays signed in, so
  there is nothing to do after a restart. Check with `systemctl is-enabled tailscaled` (it says `enabled`).
- **Stay signed in for good:** Tailscale signs a device out after about 180 days. In the
  [Tailscale admin console](https://login.tailscale.com/admin/machines), open your PC's **⋯** menu and choose
  **Disable key expiry**.
- **Optional:** `sudo tailscale set --operator=$USER` lets you run `tailscale` commands without `sudo`.

#### 7d. Tailscale on the phone

1. Install **Tailscale** from the Google Play Store.
2. Open it and sign in with the **same account** as the PC; allow the VPN connection when Android asks.
3. **Keep it on by itself:** Android Settings → Network & internet → **VPN** → Tailscale (the gear) → turn on
   **Always-on VPN**. The phone then stays on Tailscale after a restart too.

**Check:** on the PC, `tailscale status` lists your phone. Turn off the phone's Wi-Fi and open the app on mobile
data: it connects. The web UI's Phone page shows the Tailscale address, and warns **Only the home Wi-Fi works**
while no phone is on this PC's Tailscale.

#### 7e. If a firewall blocks the phone

If you use `ufw`, the web UI's **Phone** page (and `jarvis phone list`) shows **Phones can't get through the
firewall** with the two commands for your network. They look like this; run them once:

```bash
sudo ufw allow from 192.168.1.0/24 to any port 8766 proto tcp     # the home Wi-Fi
sudo ufw allow in on tailscale0 to any port 8766 proto tcp        # Tailscale
```

*"turn off phone access"* stops it at once; *"forget my phone"* removes every paired phone. Full guide:
[User manual → The phone app](docs/USER-MANUAL.md#13-the-phone-app).

## macOS beta *(for testers only)*

> [!WARNING]
> **Beta, under testing, not for daily use.** Jarvis on macOS is being built now (step v1.45) and has **not been
> tested on a real Mac yet**: everything so far was checked only on a fake Mac in the automated tests and on
> GitHub's Mac. Jarvis can now run on a Mac through its own menu-bar app, but nobody has started it there yet: the
> first tester's run is the first real one, and failures are expected. Use a Mac you don't mind testing on. There
> are two tests: **A**, a 20-minute check of the Mac parts that changes nothing it doesn't put back, and **B**,
> running Jarvis itself.

### A. Check the Mac parts (about 20 minutes)

**What is tested now:** the Mac's own folders and tools, windows (focus, move, maximize, minimise), typing in any
language, the pointer, pictures of the screen, volume, music players, brightness, Wi-Fi, Bluetooth, the screen lock
and the battery, memory and other numbers; opening and quitting apps, Jarvis's own window in Chrome, and a screenshot
of an area you drag. About 20 minutes, all from Terminal.

**You'll need:** a Mac with macOS 13 or newer and [Homebrew](https://brew.sh).

1. The tools (four small Homebrew packages):
   ```bash
   brew install uv git blueutil switchaudio-osx
   ```
2. The test code, from its own branch (never the release):
   ```bash
   git clone https://github.com/lucifer046/JARVIS.git jarvis-test && cd jarvis-test && uv sync
   ```
3. The read-only report (it changes nothing on the Mac; the first run installs the libraries):
   ```bash
   uv run python usertests/macos.py --report
   ```
4. Give Terminal two permissions: System Settings → Privacy & Security → **Accessibility** and **Screen Recording**:
   switch **Terminal** on. Quit Terminal, open it again, `cd jarvis-test`, and run the report again.
5. The live steps: each says what it will do and asks first, checks itself, asks what you saw, and puts everything
   back. Wi-Fi off, Bluetooth off and the screen lock ask twice; skip any you don't want. When macOS asks whether
   Terminal may control Calculator or TextEdit, allow it. The last step needs Google Chrome. Type `q` to stop.
   ```bash
   uv run python usertests/macos.py --live
   ```
6. Send back `macos-report.txt` (in `jarvis-test`) as a [GitHub issue](https://github.com/lucifer046/JARVIS/issues)
   with the title "macOS test". It holds the macOS version, the chip and each check's result, never a name, window
   title, network or picture: read it first.
7. Clean up: `cd .. && rm -rf jarvis-test`; switch Terminal off again under Privacy & Security if you like.

**Check:** the report's lines say PASS, or SKIP for a permission you didn't give. A FAIL is a real finding: its line
has the error. The full plan and what works where:
[macOS plan](https://github.com/lucifer046/JARVIS/blob/main/docs/planning/platforms/03-macos.md#88-testing-parts-1-4-now-before-the-installer-2026-12-12).

### B. Run Jarvis itself (about 30 minutes, plus downloads)

This is a real install: Jarvis keeps its data in `~/.jarvis` until you remove it (step 8). You'll also need Google
Chrome, a microphone (headphones are best), your own [Claude Code](#step-1-claude-code-the-brain) sign-in and the
two free [hearing keys](#step-2-the-assemblyai-and-groq-keys).

**New, not yet tried on a real Mac: one command** does steps 1 and 3 to 6 (it needs [Homebrew](https://brew.sh) and
Claude Code first, step 2), puts Jarvis in `~/.local/share/jarvis`, and its first run opens each permission's page:
```bash
curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
```
If it stops, the same steps by hand:

1. The tools (the first line is Apple's Command Line Tools, which build the Jarvis app):
   ```bash
   xcode-select --install
   ```
   ```bash
   brew install uv git node tesseract blueutil switchaudio-osx
   ```
2. Claude Code, signed in (check: `claude -p "say hello"` answers):
   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```
3. The code (already cloned for A: `cd jarvis-test && git pull` instead):
   ```bash
   git clone https://github.com/lucifer046/JARVIS.git jarvis-test && cd jarvis-test
   ```
4. Set up: libraries (with Qt for the hover bot, about 250 MB), the web UI, the voice and the **Jarvis app** in
   `~/Applications`. macOS asks for your login
   password once (to trust Jarvis's own signing certificate) and may ask whether codesign may use its key: click
   **Always Allow**.
   ```bash
   uv run python setup.py
   ```
5. Your keys, your name, the voice and the safety level (keep it at **ask**); the last step opens Jarvis:
   ```bash
   uv run python run.py first-run
   ```
6. Jarvis is a round icon in the menu bar, and its character (the hover bot) floats at the bottom right: click it
   to talk, drag it anywhere. It starts at every login (untick "Start at login" in its menu to stop that). The first
   run (step 5) opens **Accessibility** and **Screen Recording** in System Settings in turn: switch **Jarvis** on in
   each (add it with **+** if it isn't listed), and it restarts Jarvis for you. `jarvis doctor` (or
   `uv run python run.py doctor`) shows both later. The microphone is asked the first time you talk.
7. Try it: the menu's **Open the web UI** → Chat: *"what time is it"*, *"open calculator"*, *"close calculator"*,
   *"volume 30"*, *"what's on my screen"*, *"remind me in 1 minute to stretch"*. Then talk: **Cmd+Option+Z**,
   speak, Cmd+Option+Z again (on a Mac, "Super" in Jarvis's shortcuts is Cmd+Option).
8. Report and clean up: run `uv run python usertests/macos.py --report` and open a
   [GitHub issue](https://github.com/lucifer046/JARVIS/issues) titled "macOS test" with `macos-report.txt` and
   which of step 7 worked. Every step, the logs to look at and how to remove everything:
   [running Jarvis on a Mac](https://github.com/lucifer046/JARVIS/blob/main/docs/planning/platforms/03-macos.md#89-running-jarvis-itself-on-a-mac-beta-testers-from-part-5-2026-12-12).

**Check:** the menu says *Jarvis: idle* once it has started, and a typed *"what time is it"* gets a spoken answer.

**If something is off on the Mac:** slow speech with pauses means Low Power Mode is on (turn it off in System
Settings → Battery); *"Open Browser Use isn't installed there"* means the Chrome profile Jarvis uses has no
extension (`uv run python run.py doctor` names the profiles that have it: install it there too, or set
`browser.profile` to one of those).

## Starting, stopping, updating and uninstalling

Jarvis **starts by itself when you log in** (a systemd user service) and restarts itself if it ever freezes;
Tailscale starts at boot (step 7c).

| To … | Do |
|---|---|
| turn Jarvis off or on | the bar panel's **Turn off / Turn on**, or `systemctl --user stop jarvis` / `start jarvis` |
| restart it | the bar panel's **Restart**, or `systemctl --user restart jarvis` |
| see if it runs | `systemctl --user status jarvis` |
| stop it starting at login | `systemctl --user disable --now jarvis` (`enable --now` brings it back) |
| read its log | the bar panel's **Log**, or `~/.jarvis/logs/jarvis.log` |
| check the whole machine | `jarvis doctor` |

### Updating

Updates come from GitHub's Releases; Jarvis checks every 6 hours and tells you when one is ready. To update yourself:

- press **Check for updates** at the bottom of the web UI's sidebar (or in the bar panel). When an update is ready it
  turns into **Install**: one click installs it and **restarts Jarvis by itself**, no second question. The page
  reconnects in a minute or two;
- or in a terminal:

```bash
jarvis update
```

(`jarvis update --check` only says whether there is one.) Saying *"update Jarvis"* works too; then Jarvis asks first.
If a new version doesn't start, the old one comes back by itself; `jarvis update --rollback` goes back by hand.

### Uninstalling

```bash
jarvis uninstall
```

(or `bash ~/.local/share/jarvis/uninstall.sh`; `jarvis doctor` shows the command too.) It removes the Jarvis
service, the `jarvis` command, the keys, the bar widget and the launcher entry, Chrome's links to Jarvis's helpers,
the `/dev/uinput` rule and the code folder. It **keeps your data**: `~/.jarvis` (settings, memories, chats, history,
logs, models) and your API keys, so installing again picks up where you left off. Delete `~/.jarvis` yourself to
remove that too.

Only you can uninstall: it runs only in your own terminal, asks you to type `uninstall jarvis`, then asks for your
password (sudo). Jarvis itself can't run it, not even when asked. `jarvis uninstall --dry-run` shows what it would do.

## Troubleshooting

| Problem | Fix |
|---|---|
| Jarvis doesn't answer | `jarvis doctor`; then `systemctl --user status jarvis` and the log in `~/.jarvis/logs/jarvis.log`. |
| "I can't answer that right now" | Claude is signed out or at its usage limit: run `claude`, sign in. Instant commands keep working. |
| It heard nothing | check the two keys (You → API keys) and the microphone (`jarvis first-run` repeats the mic test). |
| "I can't control Chrome" | Browser → Setup: add Open Browser Use to that profile. |
| "Chrome's link to Open Browser Use…" | run `python setup.py` in the Jarvis folder; an open Chrome connects in a moment. |
| WhatsApp isn't connected | WhatsApp → Setup: reload the WhatsApp tab; check the extension is on in `chrome://extensions`. |
| **Load unpacked** opens no window | `jarvis doctor`: its file picker line says what is missing. Dragging the folder works too. |
| The phone can't pair | phone access must be on; scan within 2 minutes; check the firewall (7e). |
| The phone works only at home | Tailscale on both, same account, both on (`tailscale status` lists the phone). |

More: [User manual → Troubleshooting](docs/USER-MANUAL.md#18-troubleshooting).

## Your first five minutes

1. **Talk:** press **Super+Z**, say *"what's my battery?"*, press **Super+Z** again.
2. **Do something:** *"open Files"*, then *"close it"*. Jarvis remembers what "it" was.
3. **Ask something hard:** *"explain how a transformer works, step by step"*.
4. **Take it back:** *"volume 20"*, then *"undo"*.
5. **Look around:** **Super+Shift+J** (or saying *"open the control panel"*) opens the web UI. Click the Jarvis icon in the bar for the quick panel.

| Key | Does |
|---|---|
| **Super+Z** | talk (press again to send) |
| **Super+A** | stop everything |
| **Super+Y** | yes to Jarvis's question |
| **Super+Shift+J** | open the web UI (by voice: *"open the control panel"*) |
| **Super+Shift+R** | open or close the answer reader |

Change any of them in the web UI → **Jarvis → Shortcuts**. Everything else, with a list of things to say: the
**[User manual](docs/USER-MANUAL.md)**.

## Your data and privacy

- **Everything Jarvis keeps is in `~/.jarvis/`**: settings, keys, history, memories, logs and models. The code
  folder holds only code, so reinstalling never loses anything.
- **What leaves your PC:** your voice while you talk (to AssemblyAI and Groq), requests the instant rules can't
  handle (to Claude), and a picture of your screen only when you allow it (Safety → Privacy).
- **What stays local:** the instant rules, the voice, reading the screen, your memories and the safety gate.
- **The phone** talks only to your own PC, over your Wi-Fi or your own Tailscale network, after you paired it.

## Documentation

| If you want to … | Read |
|---|---|
| see everything Jarvis can do | [FEATURES](docs/FEATURES.md) |
| learn to use it, or fix a problem | [USER-MANUAL](docs/USER-MANUAL.md) |
| understand the design | [BLUEPRINT](docs/overview/BLUEPRINT.md) · [decisions](docs/overview/decisions.md) · [subsystems](docs/subsystems/) |
| see what was built | [BUILD-ORDER](docs/overview/BUILD-ORDER.md) · [updates/v1](updates/v1/README.md) · [changelog](CHANGELOG.md) |
| change the code | [AGENTS.md](AGENTS.md) (the rules) · [known bugs](docs/fixes/BUGS.md) · [mobile/README.md](mobile/README.md) |

## For developers

<details>
<summary><strong>Run from a clone</strong></summary>

Python 3.13 or 3.14 on Linux; `uv` is used when installed.

```bash
python setup.py             # once: .venv, libraries, browser control, ~/.jarvis, speech and voice models, web UI
python setup.py --desktop   # once: keyboard shortcuts, the bar panel, "Jarvis" in the app launcher
python run.py               # start Jarvis (on a fresh clone it runs setup first)
python run.py doctor        # check the machine
python run.py ui            # open the web UI, logged in
```

Optional: `python setup.py --gesture` (hand gestures), `python setup.py --voice phonon|supertonic|auto` (the voice
model), `python setup.py --service` (start at login), `python setup.py --whatsapp` (let Chrome talk to Jarvis).

</details>

<details>
<summary><strong>Tests and checks</strong></summary>

```bash
uv run pytest                       # automated tests
uv run ruff check .                 # lint
python usertests/<name>.py --help   # run-by-hand checks, one per feature
python run.py ctl watch             # every event live, in another terminal
python privacy_check.py --all       # nothing personal in the project (also runs before every commit and push)
```

The rules for changing the code, the folder layout and the import order are in [AGENTS.md](AGENTS.md).

</details>

<details>
<summary><strong>Container image</strong></summary>

Jarvis installed in a clean Arch Linux ([Packages](https://github.com/lucifer046/JARVIS/pkgs/container/jarvis)), for
running the tests or trying the commands without touching your system. A container has no microphone or desktop, so
it isn't a working assistant.

```bash
podman run --rm ghcr.io/lucifer046/jarvis                    # jarvis doctor
podman run --rm ghcr.io/lucifer046/jarvis uv run pytest -q    # the automated tests
```

Docker works the same way; the image is built from [Containerfile](Containerfile).

</details>

<details>
<summary><strong>Shipping an update</strong></summary>

Merge into `main` and raise `__version__` in `jarvis/__init__.py` as often as you like: a push alone updates nobody.
Installs (and the phone app) update only to a **published release**: tag it on `main` (`v0.1.41`), publish the
release, attach `jarvis-android-arm64.apk` (and its SHA-256), and push the container image (`ghcr.io/lucifer046/jarvis`,
the version and `latest` tags). Every install sees it within 6 hours and updates to exactly that commit; drafts and
pre-releases never count. Build the APK with `python usertests/phone_app.py
--build`: it carries the new version, so phones see the release on Home and update from inside the app. Build it on
the same PC (its signing key): Android installs an update only over an app signed with the same key.

</details>

**Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) · **Code of conduct:** [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) ·
**Security:** [SECURITY.md](SECURITY.md)

**Status:** version 1 is built (steps v1.1 to v1.40, see [updates/v1](updates/v1/README.md)). Hands-free listening
and the Groq backup brain are paused for now.

## License

Jarvis is dual licensed: use it under the **[MIT License](LICENSE-MIT)** or the
**[GNU General Public License v3.0](LICENSE-GPL-3.0)**, whichever you choose. The code ported from Auren keeps its own
MIT licence ([ui/quickshell/LICENSE-AUREN](ui/quickshell/LICENSE-AUREN)).
