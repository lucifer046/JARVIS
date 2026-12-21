# Jarvis user manual

How to set up Jarvis and use it every day. Each section starts with what you need to know, then sentences you can
try. Jarvis understands other wordings too: anything the instant rules don't know goes to Claude.

- **New here?** Read [1. Getting started](#1-getting-started) and [2. Talking to Jarvis](#2-talking-to-jarvis),
  then skim [3. Safety](#3-safety).
- **Looking for something specific?** Use the contents below, or the full feature list in [FEATURES](FEATURES.md).
- **Something wrong?** Go to [18. Troubleshooting](#18-troubleshooting).

*(asks)* after a sentence means Jarvis asks yes or no first at the default safety level.

## Contents

**Start**
1. [Getting started](#1-getting-started): Claude Code, speech keys, install, the wizard, browser setup, WhatsApp
2. [Talking to Jarvis](#2-talking-to-jarvis): keys, typing, languages, good hearing, control words
3. [Safety](#3-safety): levels, questions, undo, stop everything

**Everyday use**
4. [Your desktop](#4-your-desktop): apps, windows, sound, power, timers, keys
5. [Your screen](#5-your-screen): read, click, screenshots, the screen agent
6. [The browser](#6-the-browser): your Chrome, any site, site skills, recipes, screen sharing
7. [WhatsApp](#7-whatsapp): your communities' and other groups
8. [Questions and the answer reader](#8-questions-and-the-answer-reader): who answers, the reader
9. [Your day](#9-your-day): work limit, study time, focus, study mode, speaking up
10. [Memory, notes, files and research](#10-memory-notes-files-and-research)
11. [Your PC's health](#11-your-pcs-health): diagnosis, updates, security, backups
12. [Coding agents](#12-coding-agents): Claude Code, Codex, Antigravity, Claude Desktop
13. [The phone app](#13-the-phone-app): setup, pairing, the tabs

**Around Jarvis**
14. [The character, the bar panel and the web UI](#14-the-character-the-bar-panel-and-the-web-ui)
15. [Updates](#15-updates)
16. [Hand gestures and hands-free](#16-hand-gestures-and-hands-free)
17. [Settings and your data](#17-settings-and-your-data)
18. [Troubleshooting](#18-troubleshooting)
19. [Command reference](#19-command-reference)

---

## 1. Getting started

Setting up Jarvis takes about 20 minutes. Do the steps in this order; each one ends with a way to check it worked.

Jarvis runs on **Arch Linux** (Omarchy with Hyprland), the steps below, and in beta on **macOS 13 or newer**: there
install [Homebrew](https://brew.sh), then the same one command (step 3) installs every tool, Claude Code, Jarvis
and its menu-bar app; the wizard opens the two permissions it needs (Accessibility, Screen Recording). The talk key
on a Mac is **Cmd+Option+Z** (Super is Cmd+Option there). The full Mac guide:
[On a Mac (beta)](#on-a-mac-beta) below.

| Step | What | Needed for |
|---|---|---|
| [1](#step-1-install-claude-code-and-sign-in) | Install Claude Code and sign in | everything Jarvis thinks about |
| [2](#step-2-get-the-two-speech-keys) | Get the two speech keys | hearing you |
| [3](#step-3-install-jarvis) | Install Jarvis | everything |
| [4](#step-4-the-first-run-wizard) | Run the first-run wizard | your keys and a mic test (`--full`: everything) |
| [5](#step-5-set-up-the-browser) | Set up the browser | websites, Gmail, Meet, research |
| [6](#step-6-connect-whatsapp) | Connect WhatsApp *(optional)* | the WhatsApp assistant |
| [7](#step-7-optional-extras) | Optional extras | the phone app, hand gestures, voice lock |

### What you need

- An **Omarchy** laptop (Arch Linux with Hyprland) with a microphone and an internet connection.
- A **Claude** account with a paid plan (Pro or Max): Jarvis thinks with Claude Code, on your own plan.
- Free accounts at **AssemblyAI** and **Groq**, for the two speech engines.
- **Google Chrome**, for anything in the browser and for WhatsApp.

### Step 1: Install Claude Code and sign in

Jarvis doesn't have its own AI account. It runs **Claude Code** (`claude -p`) on your computer, signed in with your
own Claude account, so every answer uses your plan and nothing else needs a key.

1. Install Claude Code. Either Anthropic's installer:

   ```bash
   curl -fsSL https://claude.ai/install.sh | bash
   ```

   or, if you use Node.js: `npm install -g @anthropic-ai/claude-code`.
2. Start it once and sign in:

   ```bash
   claude
   ```

   It opens your browser; sign in with your Claude account and allow access. Then type `/exit`.
3. **Check:** `claude -p "say hello"` prints an answer. (`jarvis doctor` later shows *Claude (the brain): installed
   and signed in*.)

If Claude is signed out or its usage limit is reached, Jarvis says so; instant commands keep working.

### Step 2: Get the two speech keys

Jarvis hears every request with two speech engines at once: **AssemblyAI** (live, very good with names and an Indian
English accent) and **Groq Whisper** (Hindi and Hinglish). Both have free tiers.

1. **AssemblyAI:** sign up at [assemblyai.com](https://www.assemblyai.com/dashboard), open the dashboard and copy
   your API key.
2. **Groq:** sign up at [console.groq.com](https://console.groq.com/keys), click **Create API Key** and copy it.
3. Keep both at hand: the wizard in step 4 asks for them.

You can add or change them later in the web UI → You → **API keys** (the boxes are write-only: a saved key
is never shown again). Keys are kept in your keyring, or in `~/.jarvis/config/secrets.env` readable by you only.
A saved key is checked at once, and **Test** checks it again; a key its service refuses shows **not working** with
the reason, and Jarvis stops asking that service for half an hour so your turns don't wait on it.

### Step 3: Install Jarvis

**On a new laptop**, one command in a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
```

It:
1. installs the missing system packages with `sudo pacman` (it asks for your password once);
2. lets Jarvis use the keyboard and mouse (a udev rule for `/dev/uinput`);
3. downloads Jarvis into `~/.local/share/jarvis` and sets it up: libraries, browser control, the speech and voice
   models (it picks **Supertonic 3** on a strong CPU, the lighter **Phonon** on a weak one), the web UI;
4. adds the keyboard shortcuts, the bar icon and "Jarvis" in the app launcher;
5. adds the `jarvis` command and makes Jarvis start at every login;
6. starts the first-run wizard (step 4).

It is safe to run again: it only does what is missing. If it stops, it says why; fix that and run it again.

**From a clone of the code** (for developers), in the folder:

```bash
python setup.py             # libraries, browser control, ~/.jarvis, models, the web UI
python setup.py --desktop   # keyboard shortcuts, the bar panel, "Jarvis" in the app launcher
python setup.py --service   # start at login (then: systemctl --user enable --now jarvis)
python run.py first-run     # the wizard
```

**Check:** `jarvis doctor` lists every check with a tick, or what to do.

### Step 4: The first-run wizard

`jarvis first-run` (install.sh starts it for you). It asks only what Jarvis can't work without:

1. **Checking this computer**: the doctor's checks, with fixes for anything missing (no question).
2. **Claude**: asked only when Claude isn't installed or signed in yet (step 1).
3. **Keys**: paste the AssemblyAI and Groq keys (step 2). Enter skips one; with neither, Jarvis can't hear you.
4. **Microphone**: press Enter, say a sentence, and see what was heard.
5. **Your name**: taken from your computer account; asked only when the account has none. Your gender is set later
   in You → Profile & look, beside your name (v1.39): Jarvis calls a man "sir" and a woman "ma'am" (not set: "sir").
6. **Voice and safety level**: they keep their defaults (the voice chosen for this computer, and **task**: Jarvis
   asks only for risky steps). One line says so; change them in Settings.
7. **Start**: Jarvis starts, the character appears bottom-right, and the Jarvis icon appears in the bar.

Run it again any time: steps done before are passed over. **`jarvis first-run --full`** asks about everything,
step by step (each can be skipped or done again): also the names Jarvis must hear right, the voice (hear each of
the 10) and its speed, and the safety level (ask, task or free; see [3. Safety](#3-safety)).

**Check:** press **Super+Z**, say *"what's my battery?"*, press **Super+Z** again. Jarvis answers out loud.

### Step 5: Set up the browser

Jarvis works in **your own Google Chrome**, with your logins, through a small extension called **Open Browser
Use**. It only acts in the Chrome profiles where you add the extension, and only in tabs it opened itself.

**The easy way: the Browser setup checklist.** It is in three places; use whichever is closest:

- **The bar panel:** click the Jarvis icon in the bar → the **Browser** page (or press **7** in the panel).
- **The web UI:** **Super+Shift+J** → **Browser** → **Setup** in the sidebar. The Browser page's **Setup** button (top
  right) goes there too; it has a coral dot, and the page a warning line, while something is missing.

Each step has a light (lit = done):

| Step | When it's not done |
|---|---|
| **Google Chrome is installed** | install it: `yay -S google-chrome` (Copy button) |
| **Browser control is installed and linked to Chrome** | run `python setup.py` in the Jarvis folder (install.sh already did) |
| **Open Browser Use is added to the profiles Jarvis may use** | every Chrome profile is listed. Click **Add** next to a profile: a Chrome window of that profile opens on the extension's page. Click **Add to Chrome**, then **Add extension**. Do this for each profile Jarvis may use (Personal, Work …) |
| **The profile Jarvis uses when you name none** | click the profile Jarvis should use by default (it starts as Chrome's first profile) |
| **WhatsApp** *(optional)* | see step 6 |

Press **Refresh** after each step. A profile shows **connected** while one of its Chrome windows is open; Jarvis
opens a window by itself when it needs one.

**By hand instead:** open Chrome in the profile you want, go to the
[Open Browser Use page](https://chromewebstore.google.com/detail/bgjoihaepiejlfjinojjfgokghnodnhd) in the Chrome Web
Store and click **Add to Chrome**. Repeat in each profile.

**Check:** say *"list my browser profiles"* (each one with or without the extension), then *"open example.com"*.
A new tab opens in your default profile.

Good to know:
- Name a profile in a request to use it: *"open github.com in work profile"*.
- A profile without the extension can still get a plain window (*"open Chrome in my study profile"*), but Jarvis
  can't read or click in it.
- Your own tabs are listed but never changed or closed.

### Step 6: Connect WhatsApp

*(Optional.)* The WhatsApp assistant reads the groups of the **communities** (and other groups) you choose, tells you what needs you, and
sends replies only after your yes. It works in **WhatsApp Web inside Google Chrome**, through Jarvis's own extension,
so it needs the browser from step 5.

1. **Pick the Chrome profile WhatsApp will live in** (a profile called *Profile 1* is used by default; the
   web UI's WhatsApp → **Setup** checklist has a switch for it). Open WhatsApp Web in that profile (the checklist's **Open WhatsApp
   Web** button, or [web.whatsapp.com](https://web.whatsapp.com)) and sign in: on your phone, WhatsApp → Settings →
   Linked devices → Link a device, and scan the QR code. Keeping WhatsApp as an app window helps: Chrome's ⋮ menu →
   **Cast, save and share → Install page as app**.
2. **Let Chrome talk to Jarvis** (once): in WhatsApp → **Setup**, click **Allow** (the
   bar panel does it when you press **Extensions page**). Or, in the Jarvis folder: `python setup.py --whatsapp`.
3. **Load the extension** into that profile. Click **Open extensions** (in the bar panel: **Extensions page**): a
   window of that profile opens on `chrome://extensions`. Then:
   - turn on **Developer mode** (top right);
   - click **Show folder**: the `jarvis-whatsapp` folder opens in your file manager. Drag it onto the extensions
     page. Jarvis's code lives in a hidden folder (`~/.local/share/jarvis`), so you don't have to look for it;
   - or, if dragging doesn't work: click **Load unpacked**, press **Ctrl+L**, paste the path (**Show folder** and
     **Copy** put it on the clipboard) and press Enter;
   - reload the WhatsApp tab. The checklist turns green by itself within a few seconds.
   - If **Load unpacked** shows no window at all, run `jarvis doctor`: its **file picker** line says what is wrong
     and how to fix it.
4. **Check the connection:** the web UI → WhatsApp → **Setup** shows **connected**. Or run
   `python usertests/whatsapp.py --health`.
5. **Choose your chats** in WhatsApp → Community & groups:
   - type a community's name (fancy fonts are fine) and press **Add**; add as many communities as you like;
   - each community is a row in the **Chats** card, with how many of its groups you have chosen. **Check name** looks
     for it in WhatsApp and saves WhatsApp's own spelling; if several match, or none, pick yours from the list WhatsApp
     shows;
   - press **Find groups** on its row: the card shows the groups it found, all ticked (**All** and **None** help). Untick
     the ones Jarvis may not read and press **Confirm**; **Back** returns to the list. Each group starts in **read**
     mode: Jarvis reads and suggests, and sends nothing by itself;
   - for groups that are in no community, press **Find groups** on the **Other groups** row, tick them and press
     **Add**. Only groups are listed, never a private chat;
   - the chosen groups are the tiles in the **Groups** card below, where each one's mode is set. The **x** on a
     community's row, or on a group's tile, takes it out (Jarvis asks first); a community's groups go with it.
     A chat's name can be used only once: a second one with the same name is refused. Two groups with one name in
     two different communities are fine: Jarvis tells them apart by their community.
6. **Try it:** *"check my WhatsApp"*.
7. **Then, if you like:** switch on **Watch my groups** (Jarvis checks every few minutes and speaks only when
   something needs you), and set each group's mode (read, draft or auto) and the limits. See [7. WhatsApp](#7-whatsapp).

Good to know:
- The communities' names and your groups are kept in `~/.jarvis/config/whatsapp.toml` only.
- Jarvis can only touch the groups you confirmed, in your communities or under Other groups.
- WhatsApp may stay on another workspace: Jarvis never pulls it to the front.
- After a Jarvis update, the extension reloads its own files by itself.

### Step 7: Optional extras

| Extra | How |
|---|---|
| **The phone app** | install it, turn on phone access and pair: [13. The phone app](#13-the-phone-app) |
| **Hand gestures** | `python setup.py --gesture`, then *"turn on hand gestures"*: [16](#16-hand-gestures-and-hands-free) |
| **Your voice only** | `python run.py enrol` (read 6 sentences), for hands-free when it returns |
| **Screen sharing** | *"set up screen sharing"* once, so Jarvis answers the screen picker itself |
| **Speaking up by itself** | Settings → Day → Looking after you by itself: On |
| **Phone notifications (ntfy)** | install ntfy on the phone, subscribe to a private topic, put it in You → API keys |

### On a Mac (beta)

Jarvis runs on a Mac through its own menu-bar app, with the same hover bot, voice and web UI as on Linux. It is newer
there than on Arch, so please [report](https://github.com/lucifer046/JARVIS/issues) anything that goes wrong.

**You need:** macOS 13 or newer (Apple silicon or Intel), a microphone and internet, [Homebrew](https://brew.sh), a
Claude account on a paid plan, the two keys of step 2, Google Chrome for the browser and WhatsApp.

1. **Homebrew** (skip if you have it; it asks for your password and installs Apple's Command Line Tools too):
   `/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"`.
   **Check:** `brew --version` prints a version.
2. **Install Jarvis** with the same one command as on Linux (step 3). It installs every tool Jarvis uses with
   Homebrew (`qrencode` for the phone's pairing code among them), Claude Code with npm when it is missing, Jarvis in
   `~/.local/share/jarvis`, the **Jarvis app** in `~/Applications` and a `jarvis` command; then it starts the
   wizard. macOS asks for your login password once (to trust Jarvis's own signing certificate) and may ask whether
   codesign may use its key: click **Always Allow**. If Apple's Command Line Tools are missing, their installer
   opens: run the command again when it finishes. To type `jarvis` anywhere:
   `echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc`, then open a new Terminal.
3. **The wizard and two permissions:** the Claude sign-in (only if needed), your two keys and a microphone test, then
   it opens **Accessibility** and **Screen Recording** in System Settings in turn: switch **Jarvis** on in each (add
   it with **+** if it isn't listed); it restarts Jarvis for you. The microphone is asked the first time you talk.
   **Check:** `jarvis doctor` shows both with a tick.
4. **Talk:** Jarvis is a round icon in the menu bar and a character at the bottom right: click it to talk, drag it
   anywhere. Or press **Cmd+Option+Z**, speak, and press it again. It starts at every login (untick "Start at login"
   in its menu to stop that). **Check:** the menu says *Jarvis: idle*, and *"what time is it"* gets a spoken answer.
5. **The browser, WhatsApp and the phone:** the same as on Linux, steps 5 to 7 (Chrome from
   [google.com/chrome](https://www.google.com/chrome/); Tailscale, optional, from the Mac App Store). When you ask
   Jarvis to start or type into Claude Code, macOS asks once whether Jarvis may control **Terminal**: allow it.

**If something is off on the Mac:** slow speech with pauses means Low Power Mode is on (System Settings → Battery);
*"Open Browser Use isn't installed there"* means the Chrome profile Jarvis uses has no extension (`jarvis doctor`
names the profiles that have it); *"qrencode isn't installed"*: `brew install qrencode`. Developers testing the Mac
parts by hand: `usertests/macos.py`.

### Starting and stopping

Jarvis **starts by itself when you log in** (a systemd user service), and restarts itself if it ever freezes. The
character appears bottom-right; the Jarvis icon appears in the bar.

| To … | Do |
|---|---|
| turn it off or on | the bar panel's **Turn off / Turn on**, or `systemctl --user stop jarvis` / `start jarvis` |
| restart it | the bar panel's **Restart**, say *"restart yourself"* *(asks)*, or `systemctl --user restart jarvis` |
| see if it runs | `systemctl --user status jarvis`, or `python run.py ctl status` |
| stop it starting at login | `systemctl --user disable --now jarvis` (`enable --now` brings it back) |
| run it in a terminal to watch it | stop the service, then `python run.py` (Ctrl+C stops it) |
| read its log | the bar panel's **Log**, or `~/.jarvis/logs/jarvis.log` |
| check the machine | `jarvis doctor` |

When newer code is on disk, the web UI shows **Restart to update**; a running request is never cut short.

---

## 2. Talking to Jarvis

### Keys

Press **Super+Z**, speak, press **Super+Z** again. The character shows *listening*, then *thinking*, then speaks.

| Key | Does |
|---|---|
| **Super+Z** | talk; press again to send; while Jarvis talks, interrupts it |
| **Super+A** | stop everything at once: speech, Claude, the request, open questions, the mic |
| **Super+Y** | yes to Jarvis's question |
| **Super+Shift+J** | open the web UI (or say *"open the control panel"*, *"open the dashboard on settings"*; *"close the control panel"* closes it) |
| **Super+Shift+R** | open or close the answer reader |

Change them in the web UI → Jarvis → **Shortcuts**: click Change and press the new keys (or type them, like
"Super + Alt + R"). A shortcut needs Super, Ctrl or Alt, and one already used by Omarchy or another Jarvis key is
refused with what uses it. A new key works at once.

### Typing

Type in the web UI's top bar or its Chat page, in the phone app, or in a terminal:
`python run.py ctl ask "volume 40"`. Typed requests are handled exactly like spoken ones.

### English, Hindi and Hinglish

Speak the way you talk. Two speech engines hear every turn (AssemblyAI and Groq Whisper); Groq's Hindi always wins,
and Jarvis also gets the words in Hindi script, so song and film names are right. Jarvis answers in English, but
Hindi it quotes (a song name, a WhatsApp message) is spoken by the Hindi voice. AssemblyAI knows only English, so
a sentence with Hindi in it is heard by Groq alone: keep the Groq key set if you speak Hindi or Hinglish. Text you dictate is sent exactly as
spoken.

Try: *"WhatsApp kholo"*, *"Chrome band karo"*, *"awaaz badhao"*, *"workspace 5 pe jao aur wahan WhatsApp open
karo"*.

### Good hearing

- Speak right after pressing the key. Pauses are fine: the key ends the turn, not silence. The mic stays open
  0.3 s after the second press, so your last word isn't cut.
- Add names you use often to your **name list** (Jarvis → Hearing, or `~/.jarvis/config/vocab.txt`).
- If a name comes out wrong, say *"no, I said Rekha"*. It is remembered.
- If Jarvis isn't sure what it heard, it asks *"Did you say …?"* before doing anything. A few unsure words that
  match no command are checked the same way before they go to Claude.

### Words that control Jarvis

| Say | Does |
|---|---|
| *"stop"*, *"cancel"*, *"never mind"* | stop speaking, or the current request (and says no to an open question) |
| *"stop everything"* | the same as Super+A |
| *"yes"*, *"go ahead"* / *"no"*, *"don't"* | answer Jarvis's question |
| *"undo"*, *"put it back"* | undo the last change |
| *"say that again"* | repeat the last answer |
| *"text only"* / *"voice on"* | answer on screen only / speak again |
| *"go to sleep"* / *"wake up"* | standby: quiet unless asked; timers only notify |
| *"set safety to ask / task / free"* | change the safety level |
| *"start dictation"* / *"stop dictation"* | type what you say, with "comma", "full stop", "new line" |
| *"why did you do that?"* | which brain answered and why |
| *"that was wrong"* | note a mistake, block that shortcut, offer undo |
| *"what can you do"*, *"status"* | Jarvis's skills and settings |
| *"shut yourself down"* | stop Jarvis *(asks)*; *"shut down the computer"* is the PC |
| *"restart yourself"* | restart Jarvis *(asks)* |

---

## 3. Safety

Every action that changes your PC goes through **one safety gate**, whoever suggested it: a rule, a learned
shortcut or Claude. It checks the action, runs it, verifies it worked and logs it.

### Safety levels

Change it in the web UI (Safety → Level & audit), by voice, or with
`python run.py ctl level task`. Only you can change it, and it stays after a restart.

| Level | What happens |
|---|---|
| **ask** | every change asks first (questions about your PC, switching windows, volume and brightness never ask) |
| **task** *(default)* | ordinary changes just happen; closing an app or window, sleep, Wi-Fi off and the like ask |
| **free** | nothing asks: risky things are said first ("Closing VS Code. Say stop to cancel.") and happen after 3 seconds unless you say stop or press Super+Z. Switching to free asks first. |

**Always asks, at every level:** deleting or moving your files, and clicking anything that spends money (Pay, Buy,
Order, Checkout); in the terminal, `sudo`, system folders and downloads. Sending a picture of your screen to Claude
is its own setting.

**Never done:** buying; in the terminal, reading your key files, wiping a disk, stopping a program by its name, and
commands hidden inside another (`sh -c`, `$(…)`).

### The terminal

For anything a terminal can do that the other tools don't cover (which apps use your memory, what the log says,
copying files), the AI works like Claude Code: it runs a command, reads what it printed, decides the next step and
checks the result before it says "done". It only reads without asking first. Each command is judged by what it does:

| The command | What happens |
|---|---|
| only reads (`ps`, `free`, `df`, `grep`, the system log) | runs at once |
| an ordinary change (copy, a new folder, a move to a new name, `git commit`) | runs at **task** and **free**, asks at **ask** |
| could lose something (deleting, overwriting a file, stopping a program, closing a window, anything Jarvis doesn't know) | said first at **free** ("stop" cancels), asked at **task** and **ask** |
| `sudo`, a change in a system folder or in Jarvis's own data, a download or anything sent out | asks at every level |

It is only for your own requests (voice, typed, or the paired phone): never for Jarvis's own ideas, WhatsApp or a
voice it doesn't recognise. One request may run up to 20 commands in about 3 minutes; bigger jobs (installing
software, fixing a project) go to a Claude Code session you can watch. `sudo` never waits for a password: Jarvis
says one is needed.

### Answering a question

Say yes or no, press **Super+Y**, or click Yes / No on the character's bubble, the bar panel, the web UI or the
phone (with your fingerprint). A question lasts 5 minutes and approves exactly what it asked, nothing else.

### Undo, stop, the log

- **Undo:** *"undo"* reverses the last change (up to 10, from the last 5 minutes): volume, brightness, window moves,
  settings, Wi-Fi, files. If the last thing can't be undone (a closed window, typed text), Jarvis says so instead of
  undoing something older.
- **Stop everything:** Super+A or *"stop everything"*. What already happened stays done.
- **Audit log:** web UI → Safety → Level & audit. What was done, who asked, the decision and why; never the contents of
  what was typed.
- **Dry run:** *"dry run on"* and Jarvis only says what each request would do. *"dry run off"* to act again.

---

## 4. Your desktop

These are instant (no AI).

**Apps and windows**
- *"open Chrome"*, *"switch to Obsidian"*, *"close Chrome"* *(asks)*. Only apps that are installed, never a guess. *"Close"*
  on its own gets *"Close what?"*.
- *"close this window"* *(asks)*, *"minimize"*, *"maximize this"*, *"fullscreen"*, *"float this"*, *"pin this"*,
  *"what windows are open"*
- *"close everything"*, *"close everything except Spotify and restart"*, *"close all the apps except the app in
  workspace 2"*, *"… except this app"*: one question for the whole plan, saying what stays open. An exception Jarvis
  doesn't know closes nothing. Minimized windows are closed too. *"Quit all the apps"* does
  the same. On a Mac the apps still running in the Dock are quit too (never Finder), and *"close
  Music"* quits an app that has no window. While you are in a call it always asks yes or no, even at "free". If an app
  still asks you to save, Jarvis tells you and does **not** shut down. An app that keeps running after its window
  closes (Chrome) is asked to quit after a second, so the shutdown follows in a few seconds.
- After Jarvis opens or moves something: *"close it"*, *"move it to workspace 3"*.

**Workspaces:** *"workspace 3"*, *"go to an empty workspace"*, *"move this to workspace 2"*,
*"open Chrome in workspace 4 with my work profile"*.

**Media and sound:** *"play"*, *"pause"*, *"next song"*, *"what's playing"*, *"volume 40"*, *"mute"*,
*"mute the mic"*.

**Display:** *"brightness 60"*, *"night light on"*, *"do not disturb on"*, *"clear notifications"*.

**Wi-Fi and Bluetooth:** *"turn off wifi"* *(asks)*, *"turn on wifi"*, *"bluetooth on"*.

**Power**
- *"lock the screen"*, *"put the computer to sleep"*, *"shut down the computer"* *(asks)*, *"restart the computer"*
  *(asks)*, *"performance mode"*, *"power saver mode"*. *"Shut down"* alone asks: Jarvis or the computer?
- **No-lock mode:** *"turn on no lock"* / *"no lock off"*. For when you are away and want Jarvis to keep working: the
  PC never locks or sleeps by itself. On Omarchy it turns on Omarchy's own *Stay awake* (so the screensaver doesn't
  start either) and needs nothing set up by hand, also on a new system; if you had Stay awake on already, it stays
  yours. It turns itself off after 4 hours (`no_lock.hours`), even if Jarvis stops. `python usertests/no_lock.py`
  checks it.

**Timers and reminders:** *"set a timer for 10 minutes"*, *"remind me in 20 minutes to check the oven"*,
*"remind me to call Rahul at 9 pm"*, *"wake me up at 7"*, *"what timers do I have"*, *"cancel all timers"*. They
survive a restart; one missed while Jarvis was off fires when it starts.

**About your PC:** *"what time is it"*, *"battery"*, *"CPU temperature"*, *"how much RAM am I using"*, *"how much
disk space is left"*, *"what's my IP address"*, *"which Wi-Fi am I on"*, *"what's using my CPU"*.

**Keys and mouse:** *"copy"*, *"paste"*, *"select all"*, *"save"*, *"new tab"*, *"reopen tab"*, *"go back"*,
*"press ctrl shift t"*, *"type hello world"*, *"click"*, *"right click"*, *"scroll down"*.

**Several at once:** *"switch to workspace 5 and open WhatsApp"* runs both, in order. A request cut off after "and"
(*"close Chrome and…"*) gets "And then?", and your next words are joined to it.

---

## 5. Your screen

- *"what's on my screen"*, *"read this"*, *"copy the text on the screen"*: the window in front, read on your laptop.
- *"click Save"*, *"click the second Next"*, *"double click Report"*. Send, Delete, Pay and similar words always ask.
- *"take a screenshot"*, *"screenshot of this window"*, *"screenshot of a region"* (drag a box). Saved in
  `~/.jarvis/data/screenshots` and copied.

**The screen agent.** When there are no words to find (an icon, an empty search box, a dialog, another app), Jarvis
looks at the screen, glides the real pointer there so you can see it, clicks and checks, up to 20 steps. It works
in any app (VS Code, a terminal, a site), presses any key it needs and can write text itself: *"write the answer in
the code box"*, *"delete the second function"*. Text it wrote itself, and its own close or quit shortcuts, are said
first (say "stop" to cancel) at Free and asked at the other levels. Try: *"click on the search bar"*, *"click on the
search button and search lofi beats"*, *"join this meet"*. The first time
after each start it asks *"May I send pictures of your screen to Claude?"* (Safety → Privacy to stop asking).
Password and bank windows are never sent.

**Screen peek.** *"What's happening on workspace 2?"* is answered in words. *"Send me a screenshot of workspace 2"*
(or *"of the Chrome window"*) sends the picture to your phone. A workspace that isn't on screen flashes for about
0.2 s while Jarvis looks. It never asks; it refuses on a locked PC, a minimized window, or switching workspaces during
a screen share.

**A question about your screen.** *"Solve the question on my screen"* sends one picture of your window to Claude,
only after your yes (Safety → Privacy → *Pictures of your screen*: ask, always or never).

---

## 6. The browser

Jarvis uses **your real Chrome** and its profiles. It changes only the tabs it opened; your own tabs are listed,
never touched, unless you ask it to close a whole profile. Setting it up: [Step 5: Set up the browser](#step-5-set-up-the-browser) (the web UI's **Browser
setup** button).

**Open, search, read**
- *"open github.com"*, *"open docs.python.org in work profile"*, *"google weather in Delhi"*. No profile named means
  **Personal** (setting `browser.profile`).
- *"what tabs are open"*, *"list my browser profiles"*, *"close the tabs you opened"*
- *"close my work profile"*, *"close Chrome in my work profile"*: every tab of that profile, one by one, so its
  window closes. WhatsApp Web stays open (the WhatsApp assistant reads through it).
- *"close YouTube"* *(asks)*: a site that is also a web app (YouTube, YouTube Music) is closed in its Chrome tabs,
  in every profile, when its own app window isn't open. YouTube means youtube.com only, never YouTube Music.
  *"close the YouTube tab"*: its tabs, even with its app window open. *"switch to the YouTube tab"* picks YouTube's own
  tab when YouTube Music's title says YouTube too.
- *"what's the temperature in Delhi"*, *"how hot is it outside"*: the weather now (Open-Meteo; only the city's name is
  sent; with no city, the last one you asked about).
- *"what does this page say"*, *"read that page to me"*

**Act on any site.** *"Open the first result"*, *"click the third link"* are instant. Anything else (*"sign in with
Google"*, *"fill the search with my roll number"*) goes to Claude, which reads the page and clicks and types one step
at a time, looking at a screenshot when the page doesn't react. A click on Send, Pay, Buy or Delete always asks;
Jarvis never types passwords, card numbers or codes. Shopping stops at search and sort: never cart, buy or pay.

**Search any site.** *"search lofi beats on YouTube"*, *"search Claude on Twitter and open the first one"*, *"find
earbuds on Flipkart, cheapest first"*: Jarvis searches inside that site, whichever it is, never a Google search of
your sentence. The first time on a site it uses the site's own search box and remembers its search address, so the
next search there is one step. A site with no search box is searched on Google for that site only, and Jarvis says
so. Sorting is done with the site's own sort.

**Your usual sites** (checked)
- *"check my email"*, *"read my unread emails"*, *"read the third mail"*, *"what's on my calendar today"*
- *"write a mail to Rahul about tomorrow's class"*: Gmail's compose is filled and read back; sending always asks.
- A song by name: *"play Kesariya song"*, *"open YouTube Music and play Kesariya"*, *"play Believer on YouTube"*:
  Jarvis finds it, opens it in its own tab and starts it (it says so only when it is really playing). *"Open
  YouTube Music"* opens the site.
- On a YouTube or YouTube Music video: *"play at 1.5x speed"*, *"skip forward 10 seconds"*, *"skip the ad"*
- In a call: *"mute me"*, *"turn off my camera"*, *"admit them"*, *"raise my hand"*, *"leave the call"* *(asks)*,
  *"end the call for everyone"* *(asks; only as host)*, *"read the chat box of this meet"*, *"check the Meet chat and
  reply to them"*, *"in the Meet chat write I'll start soon"*. Jarvis works in your call's tab itself (borrowed for
  the request, then given back), writes as you in a few clean words, never promises anything for you, and says it
  is sent only once the message shows in the chat. When Meet doesn't
  react to the page's Leave press, the screen agent brings the call on screen and clicks *Leave call* and your
  choice with the real pointer; Jarvis says it is done only when the call is over. A plain *"leave the call"* never
  ends it for everyone without asking.

**Recipes.** After doing something on a site, *"remember this as attendance"*; later *"run recipe attendance"*
repeats it with no AI, step by step. *"What recipes do I have?"*

**Screen sharing** (the call open in Chrome: Meet, Zoom, Teams, Discord)
- *"share my screen"* *(asks, and names private apps that would be visible)*, *"share my screen with sound"*,
  *"stop sharing"*, *"am I sharing?"*
- Only your entire screen for now: a window or tab gets "For now I can only share your entire screen".
- Once: *"set up screen sharing"* (or `python run.py share setup`) so Jarvis answers the screen picker itself.
  `python run.py share trace` shows what happened in the last attempt.

The web UI's **Browser** page shows your profiles, Jarvis's tabs (with a screenshot), the last share attempt and your
recipes.

---

## 7. WhatsApp

A community assistant for the WhatsApp groups you choose.

**Setting it up:** [Step 6: Connect WhatsApp](#step-6-connect-whatsapp). Check it any time with
`python usertests/whatsapp.py --health`.

**Reading**
- *"check my WhatsApp"*: everything new, with what needs you and a suggested reply for each.
- *"what's new in PR team"*: one group. Groups can be named by their initials; two matches get "which one?".
- *"open the Canva link from the design group in Chrome"*: a link shared there today.

**Replying**
- Dictate a reply, or *"send what's on my clipboard to the PR team group"*. Jarvis reads it back word for word and
  sends only after your yes.
- **Say it the way you'd tell a person.** When Jarvis asks about a message, your answer goes to Claude with the
  message and the chat, and Claude works out what you mean: your words are the reply; *"… just reframe it"* or
  *"frame it properly"* turns what you said into a clean message (correct grammar, nothing said twice, nothing
  added); *"yes"*, *"write it"* or *"frame something yourself"* has Jarvis write one from the chat; *"make it
  shorter"* or *"say ma'am, not sir"* changes the one just read out; *"no, don't send this"* sends nothing. What
  is read out is exactly what will be sent, and Jarvis remembers it if you ask about it later. A plain *"yes"*,
  *"no"*, *"skip"* or *"stop"* works at once.
- *"edit my last message, it's Rahul not Hush"*: WhatsApp's own Edit, read back and asked first, within about 15
  minutes of sending.
- *"tag Rahul and say make the reel today"*, *"tag everyone and say …"*: real @mentions from the members list.
- *"tell Events Team and Tech Wing that we start at 6"*: one message to several groups, as ONE step: one question
  that names every group and the words once (at the "free" level, one line you can stop). A group that is switched
  off, or a name that fits none of your chats, is named and left out; the rest still go out. Jarvis then says which
  groups it sent to, which failed (and why) and which it left out. It sends your words only: it does not write one
  message for several groups.
- *"at 6 tell Events Team we start"*, *"in 30 minutes tell Tech Wing …"*: a message sent later, to one group. Jarvis
  reads back the words, the group and the time and asks once, now; at the time it sends without asking and then says
  what it sent. It is checked again then: the group must still be one of your chats and not switched off, and the
  words are exactly the ones you said yes to; the announcements group is asked about again at its time. If Jarvis was
  off and the time passed by more than 30 minutes, it does not send by itself: it tells you once, and you say *"send
  it now"* (asked like any send) or *"cancel it"*. *"What is scheduled?"*, *"cancel the next one"*, *"cancel all
  scheduled messages"*.
- *"react with a thumbs up to Asha's message"*: Jarvis reacts to Asha's newest message from the last check with one
  of 👍 ❤️ 😂 🙏 (nothing else: the four in WhatsApp's quick picker), after reading it back and asking, like a message. *"Undo that"* takes the
  reaction back. In an auto group a pure thanks or "noted" gets such a reaction instead of a reply, within the same
  limits as an auto reply (it still says afterwards what it did). If WhatsApp's reaction button can't be found,
  Jarvis says so and clicks nothing else.
- *"mute Events Team for a week"*, *"unmute it"*, *"pin Tech Wing"*, *"archive Study Circle"*, *"mark Events Team as
  unread"*: Jarvis does it through the chat's own menu in WhatsApp and checks that the chat's row shows the change.
  Mute lasts 8 hours, a week or always (8 hours if you say nothing). This rearranges only your own list, so
  it follows your safety level like any other change and *"undo that"* reverses it (unmute, unpin, unarchive, mark
  unread). A community group may be archived in any mode: Jarvis looks for it in the Archived folder
  (below). A group in no community that Jarvis checks (read, draft or auto) is not archived, because Jarvis does not look there:
  it says *"Switch Study Circle off first: I don't check archived groups outside a community"*. Jarvis opens the group first to check it is a group, which marks its messages read, and the people in
  the group can see that. If the menu or its item can't be found on WhatsApp's page (it has not been checked yet), Jarvis says so and
  clicks nothing.
- **Groups you keep in Archived.** If a community's group sits in WhatsApp's Archived folder, Jarvis works there without
  you moving it: *Find groups* lists it marked "archived", *"check my WhatsApp"* reads its news, and a reply or a
  reaction leaves it archived (if WhatsApp moves it out when a message is sent, Jarvis archives it again at once; if
  it can't, it says so). Jarvis opens the Archived folder in the WhatsApp tab by itself and puts the page back as it was;
  in the background it only reads the number on the Archived entry, and a rise starts a check. Groups in no community are
  not looked for in Archived (ask for one by name and it still works). Reading a group opens its chat, as always, so
  others can see blue ticks. If the folder can't be found Jarvis says *"I couldn't find WhatsApp's Archived folder"*
  and skips it.
- *"what are the poll results in Tech Wing?"*, *"who hasn't voted?"*, *"who hasn't answered my question?"*: Jarvis
  reads the group's newest poll (each option and its votes) and, to say who is silent, the group's member list from
  its info panel, which it opens and closes again. *Who hasn't voted* needs WhatsApp to show who voted; if it doesn't,
  Jarvis says so. *Who hasn't answered* looks at today's messages after your last message with a question mark. Nothing
  is sent and nothing is asked. If the poll card or the member list can't be found on WhatsApp's page, Jarvis says
  so and guesses nothing.
- **Voice notes, pictures and documents** (WhatsApp settings → *Read voice notes and pictures*, on the web page or on
  the phone; off at first). On, a check writes out the voice notes of your groups, describes their pictures and
  summarises PDFs under 20 pages, and sorts the message with those words: *"Asha sent a voice note: 'the hall is
  booked from 4'"*. A voice note's sound goes to Groq (the service that hears your voice) and a picture or PDF goes to
  Claude, only from groups Jarvis reads, at most 5 files a group and check, and nothing over 8 MB. A Word file or a
  long PDF is only named. Off, or when a file can't be read, the message says so (*"a voice note (not transcribed)"*)
  and nothing is guessed; with no Groq key voice notes are only named (they stay on the PC) but pictures and PDFs still
  go to Claude. To get a voice note's file Jarvis presses its play button and stops it at once, at every check for
  new voice notes: its sender sees it marked played and you may hear it for a moment. WhatsApp's pages for these files have not been checked yet: if a
  part can't be found Jarvis says the file couldn't be read.
- *"what did we decide about the fest budget?"*: Jarvis keeps a short note of what your groups decided (what, who,
  when) as it sorts new messages, for 90 days, and answers from those notes without opening WhatsApp. If nothing
  matches it says it found nothing. The same question asked in several groups ("what time is the meeting?") gets one
  draft, offered in each of those groups as its own draft (a group that is off or read-only gets none); "send all"
  still covers them in one step, and such a draft is never sent by itself, even in an auto group.
- *"what did you reply today?"*: everything Jarvis sent, by itself or with your yes.
- **In your own style.** Replies Jarvis writes sound like you: it learns from the messages you type yourself (your
  capitals, the dots at the end, your emojis, how you spell Hinglish words). They come in the language of the
  message they answer: English for English, Hinglish for Hindi or Hinglish. Say *"in English"* or *"in Hindi"* to
  choose (*"reply that we start at 5, in hindi"*; just *"in hindi"* after a draft rewrites it). Your own dictated
  words stay in the language you spoke, with only misheard words fixed; ask for a rewrite to have them cleaned up.
  Your style guides the tone only: Jarvis never adds a "sir", a greeting or a word you didn't say.
- **It learns by itself:** a few minutes after Jarvis starts with WhatsApp open, it reads back through each of your
  groups once (the last 100 messages) and keeps the lines you typed. Groups with unread messages wait until you've
  seen them. `python run.py style learn` does it again now; keep WhatsApp on screen while it runs, since a hidden
  WhatsApp shows Jarvis only a few messages.
- **Teach it faster:** export a casual chat from your phone (WhatsApp → the chat → ⋮ → More → Export chat →
  Without media), copy the `.txt` to the PC and run `python run.py style import chat.txt` (add `--me "Your Name"`
  if it asks which one is you). Only your lines are kept, on this PC. `python run.py style show` shows what Jarvis
  learned; `python run.py style forget` deletes it.

**How much Jarvis takes part.** Each group in **Auto** has **Takes part** on its tile (WhatsApp → Community &
groups):
- **Quiet:** only what is for you (a tag, a reply to you, a question to you).
- **Normal** (the default): also what is for the whole group (questions to everyone, "@all"), thanks and greetings.
- **Active:** also the general chat, the way a friend reading along joins in, with a short message or an emoji.

The announcements group is always Quiet. One model reads each group once per check and decides, with a reason for
every new message: reply, react, ask you, or leave it. Staying silent when a reply was due counts as a mistake, the
same as replying when none was. It learns from you: a message it left alone that you then answered, and a reply it
sent that you deleted, go with its next decisions as examples. It never answers a question meant for someone else in
their place. On exams and marks it is warm, polite and
motivating; on health, caring, never about medicine. Money, promises and decisions still come to you. Politics,
religion and offensive talk are never joined, only mentioned in that group's summary. Its replies go out within the auto limits, the same as
any other reply. "Undo that" works as usual.

**Auto limits** (Settings › WhatsApp › Limits) are a cap, not a judge: Jarvis decides, the limits only count. At
most per hour goes up to 200 (120 unless you change it), replies and reactions together, and at most a sixth of it
in any ten minutes (20 of 120), so a busy group can never use the whole hour in one burst and your account never
sends faster than a busy person would. There is no limit per check or per group. Each reply waits about as long as
typing it takes (a reaction about 2 seconds), so a busy check never sends many at once. A restart doesn't start the
count again. Before a written reply goes out by itself, Claude reads it once more beside the chat: is it for the
right person and the right message, and is nothing invented (a plan, a link, a number)? If not, the reply waits for
you as a draft, and when Jarvis offers it, it says why ("I didn't send it by itself: …"). If Claude can't run that
check, nothing goes out by itself. While you are typing in a chat (the last minute), replies there wait. Quiet hours,
the announcements group, safety level "ask", party politics and "stop WhatsApp" still stop every reply by itself.
Ask *"why didn't you reply to Asha?"* or *"how many did you answer today?"*: Jarvis keeps each decision and its
reason for two days, on this PC.

**While you are busy.** Jarvis keeps checking WhatsApp when it can't talk; only how it tells you changes. In a call
a line shows on the screen, in the companion's bubble and in the phone app ("WhatsApp: 3 new in Tech Wing; 1 needs
you"): group names and counts only, never who wrote or what, since others in the call may see your screen, and
nothing while Jarvis is sharing your screen. A message only you can answer also sends your phone "WhatsApp needs
you". Right after the call Jarvis says what came in. In quiet hours it keeps reading in silence and sends nothing by
itself; the first round-up after them tells you. What Jarvis is holding for you survives a restart. The Hud page
shows "In a call on Meet since 22:19" while Jarvis thinks you are in one.

**Reactions and tags.** In an Auto group Jarvis also reacts the way a friend taps: 😂 on a joke or meme, ❤️ on
good news, 👍 on a done update, 🙏 on thanks. A message that tags you is answered by Jarvis itself when it can
(a greeting, thanks, light talk, or a question your facts or the chat answer); it asks you only when the answer
needs you: something real-time (today's plan, a booking, a room), the council's own details, or a decision.
Jarvis sorts every message as **most important**, **important** or **not so important**. Only the most important
ones wait for you, and it tells you about them straight away: money, a real decision only you can make, a complaint
or a conflict, something personal or urgent, your always-ask topics and people. Everything else it answers for you,
including a routine yes, a time already agreed in the chat or a small promise you'd make anyway. If WhatsApp can't
add a reaction, Jarvis sends its written reply instead.
It replies the way you really do, learned from your own chats: mostly a few words ("ok", "okok", "haha", a joke back,
"kab?"). It acknowledges an update or a plan once, keeps a chat someone is having with you going, answers a bare
tag of you with "haan?", reacts to photos, videos and links people share, and sends caring words when someone is ill.
A message to everyone ("@all", "hey everyone") counts as meant for you too.

**How Jarvis reads a chat.** Claude Sonnet reads each group with news as a transcript: everyone in it named once,
and for every message who wrote it, who it is for and which message it answers. Then it decides, from a short brief
rather than a list of rules, and writes the replies. If Sonnet can't answer (a usage limit, a pause after a failure),
Haiku reads that group instead. Under *How you text* on the WhatsApp page you can pick Haiku to use less of your
Claude plan.

**Watching.** With **Watch my groups** on (WhatsApp → Community & groups), Auto groups are looked at every 30
seconds: a chat is checked once it has been quiet for 20 seconds, or at most a minute after its news began if it
stays busy. Groups with news lower in your chat list are found too: when you aren't using the WhatsApp tab, Jarvis
switches it to WhatsApp's *Unread* filter for a moment and back to *All*. Checks also run while Jarvis is asking you about a reply (it sends what it may and keeps the rest until you've answered),
and also when you've already read the chat on your phone. Besides that, Jarvis checks every 5 minutes; pick 15 or 30 minutes or every hour in the list beside the switch (or on the phone's WhatsApp page). A message older than 48 hours never gets a reply, a draft or an offer (it stays in the summary). If one group can't be opened, the others are still checked: Jarvis leaves that group out of its own checks for 15 minutes, and a check you ask for tries it again and says if it still can't. It speaks at once
when something only you can answer is most important, or tags or replies to you; everything else comes as one
round-up at most once an hour. During focus, a call or standby it waits and tells you afterwards. What you (or Jarvis, or
anyone in the group) answered in the meantime is left out, even a reply you typed on your phone.

**Modes per group** (WhatsApp → Community & groups):

| Mode | Jarvis may … |
|---|---|
| off | nothing |
| read *(the start)* | read, summarise, say what needs you, suggest replies. Right after you add groups, Jarvis asks once whether to reply in the new ones by itself: *Auto*, or *Keep read only* |
| draft | also prepare replies to everyday messages and ask *"send all, or one by one?"* (one or two replies are read out first, with what they answer); nothing is sent until you approve. At the "free" safety level, *"send it"* or *"send all"* sends them after one line you can stop with *"stop"*; at "task" and "ask" you get one yes-or-no for all of them |
| auto | send replies by itself within the limits, the way you write, then tell you what it sent; only the most important (money, real decisions, anything sensitive or urgent) and a question it can't answer come to you. It reads the conversation first (the earlier messages and the thread a message belongs to), never answers a message meant for someone else, and stays quiet in a chat where you wrote in the last 10 minutes |

**A rule for each person.** Under *Always ask me about*, add a name as WhatsApp shows it and pick what Jarvis does with
their messages: *Always ask me* (it never answers them and writes no draft), *Draft, never send* (a draft is fine, but you
send it) or *Leave out of summaries* (Jarvis still reads them for context, but they are not in the digest or in what needs
you, and get no reply; a message from them that tags you still reaches you). A part of a name is enough ("Asha" fits "Asha Rao"); if two rules fit, the strictest wins. The
phone has the same list (Settings, WhatsApp) and asks for your fingerprint when you change it. An older list of
"always ask" people becomes *Always ask me* rules by itself.

**Replies waiting, and sends scheduled for later.** On the WhatsApp page, *Waiting* lists the replies Jarvis has ready (the
group, who asked and the reply) and *Later* the sends you scheduled. *Send* goes through the safety gate like any send
(at *ask* and *task* it asks, at *free* it is the usual short countdown); *Skip* drops a reply and *Cancel* a scheduled
send. A reply you send or skip there is not offered again when you answer by voice. If you answered one by voice since
you opened the list, Jarvis refuses with *"The waiting replies changed"* and sends nothing: open the list again. The
phone has the same two lists in the *Waiting* section of its WhatsApp page. The page has four sections, *Waiting*,
*Groups* (watching, each group's mode and how much Jarvis takes part), *Rules* (limits and people) and *Sent*, and
one tap on WhatsApp in Settings or on the PC tab opens it at *Waiting* (the row also says how many replies wait). Reading needs nothing;
*Send*, *Skip*, *Cancel* and every change ask for your fingerprint, which is also the yes to the gate's question, so
there is no second prompt.

*"Undo that"* takes a reply back (within the undo time set under the limits); *"stop WhatsApp"* puts every auto group back to
draft.

**Good to know.** WhatsApp can stay on another workspace: Jarvis never pulls it to the front. When Jarvis starts with
Watch my groups on, it opens WhatsApp out of sight on the first empty workspace from 5 (`whatsapp.open_at_start`).
If you close WhatsApp while Watch my groups is on, Jarvis opens it there again after about 5 minutes, so the checks
go on. To keep it closed, switch Watch my groups off.
After reading or sending, Jarvis closes the chat it opened, so new messages there stay unread for you.
Jarvis works only in groups: if a person's chat has exactly the name of one of your groups, it opens it, sees it
isn't a group, closes it again and says *"that chat isn't a group, so I won't touch it"* (that chat then shows as
read). If two chats in WhatsApp have one of your groups' names, it opens neither: rename one in WhatsApp.

---

## 8. Questions and the answer reader

### Who answers

Jarvis picks the fastest brain that can answer:

1. **Instant rules and control words**: under 1 ms.
2. **Learned shortcuts**: sentences Claude answered the same way 3 times (listed on the Memory page).
3. **Claude Haiku**: everything else, through your `claude` login; about a second to the first words.
4. **Questions** (assignments, quizzes, concepts, *"think step by step"*, *"solve this"*): the model you choose in
   Jarvis → Brain → **Questions**: Haiku or Sonnet, effort low, medium or high (Sonnet and medium by default).

In version 1 only Claude answers. If Claude can't (a usage limit, no internet), Jarvis says why, and rules and
shortcuts keep working. *"Why did you do that?"* tells you which brain answered.

### The answer reader

For a question, Jarvis says *"Let me think about that."*, speaks a short answer (for a multiple-choice question,
which option is right), and opens the full worked answer in the **answer reader**, beside the character.

- It is formatted like a chat app's answer: headings, numbered steps, tables, coloured code boxes and real formulas.
- It moves with the character. Drag its bottom-right corner to resize it; the size is remembered.
- **‹ ›** step back through your last 20 answers; **Copy** puts the text on the clipboard.
- Ask a **follow-up** in its own box, typed or spoken (the mic in the box), like a chat.
- Open or close it with **Super+Shift+R**, *"show the answer"*, or `python run.py ctl reader`. Opened again, it
  shows the answer you were reading, scrolled where you left it; a new answer shows from its top.
- Every answer is also on the web UI's Chat page and in `~/.jarvis/data/answers/`.

The reader is drawn by Quickshell, like the character. To use the older Chrome window instead:
`python run.py ctl set ui.reader web`.

### Your own instructions

Write how Jarvis should talk in `~/.jarvis/config/instructions.md` ("answer in one sentence"), and pick its manner
(Jarvis or Plain) in Jarvis → Brain. Safety rules can't be changed this way.

---

## 9. Your day

Jarvis counts your **work** (your **Work** Chrome profile; WhatsApp never counts) and your **study** (your **Study**
profiles, lectures, PDFs, notes, Obsidian, Anki, and any window whose title has a study word). Anything unclear is
judged by its app and title. **Your day** in the web UI (or the phone's Work and study) holds all of it.

### Work limit

- *"turn on the work limit"*. At the limit (3 hours by default) Jarvis says *"Sir, your work time is up. Now you have
  to study."*, again every 10 minutes while work is in front, with a heads-up 15 minutes before.
- Half an hour past the limit it offers to put your work tabs away; *"put my work away"* does it any time and
  *"reopen my work tabs"* brings them back.
- *"give me twenty more minutes"* (twice a day), *"turn off the work limit for today"*, *"set my work limit to 4
  hours"*.
- **No cheating:** once the time is used up, loosening the limit asks yes or no at every level (your fingerprint on
  the phone).

### Your time

*"how long have I worked today?"*, *"how much did I study today?"*, *"how much did I study this week?"*, *"how long
did I work yesterday?"*. The last 7 days are also on the web Overview (**Your day**) and the phone's PC tab.

A lecture playing behind another window counts too, if its title or YouTube channel has a study word: add the
course or channel name to the study words.

### Focus

*"focus for 45 minutes"*, *"how long is left on my focus"*, *"stop focus"*. Jarvis holds everything except urgent
things (a timer, an agent waiting for you, a dying battery, an urgent message, a WhatsApp tag only you can answer),
turns banners off, and at the end says what it held. It never stops you doing anything.

### Study mode

*"study mode for 2 hours"* (or *"study mode until 6"*) is a focus session that keeps you on study:

- something that isn't study in front for 2 minutes gets a warning, then another every 3 minutes;
- at 10 minutes it is **put away**: a browser tab is saved and emptied (*"reopen my study tabs"* brings it back),
  another app is hidden until the session ends, and your study window comes back. WhatsApp is only warned about.
- *"give me a 10 minute break"*, *"am I in study mode"*, *"stop study mode"* (it asks why first).
- *"this is for study"* / *"this is a lecture"* counts what is in front as study; for a lecture video it remembers
  the course for good (*"undo that"* forgets it).

`python usertests/study_mode.py --watch 20` shows what it would do, changing nothing.

### Your study goal

Set a daily goal (Settings → Day; 2 hours by 22:00 by default). When you are behind it, Jarvis's own judgement (see
Speaking up by itself) decides whether and how to bring it up: it knows how far behind you are and how you took
its last word. *"no study today"* tells it to leave study alone until midnight (an exam day).

### Speaking up by itself

Off until you turn it on (Settings → Day → **Looking after you by itself**, or `routines.proactive`). Then Jarvis
keeps an eye on your day the way an assistant would, and **decides by itself** what is worth saying. There is no list
of reminders and no timers behind it: a Claude brain of its own (Sonnet unless you pick Haiku) is given a short
report of the moment (what is in front, how long you have been at it, your study goal, the battery, coding agents,
new messages, what is coming up, your usual habits) whenever something happens, and chooses to say something, offer
something, or stay quiet. Most of the time it stays quiet.

- **It does small things itself.** Things that can be undone (pausing music, starting a focus session, going to a
  workspace) it may just do, then tell you. Anything that could lose work is a yes-or-no question first, at every
  safety level. It never types, clicks, shares your screen, sends or changes a message, or answers a coding agent.
- **It learns from you.** *"Not now"*, no answer, a no, or what you say next are kept as your reaction to what it
  said, and it adjusts. It keeps a few notes about what you like in `~/.jarvis/data/mind.json` (`python
  usertests/mind.py --notes` shows them).
- **Tell it what matters** in your own words, in **What matters to me**: *"Tell me at once when Rahul messages. Don't
  mention breaks before 6 PM."*
- **Read the start of new messages** (on): the first line of a new message goes to Claude so it can tell what
  matters. Off, it sees only who wrote and in which app.
- **Read errors in my terminal or editor** (off): with it on, an error shown there may bring an offer to start a
  coding agent on it.
- During a real call, a screen share or focus it stays quiet; only something urgent (the battery about to die)
  gets through focus or a film. When it can't think (no internet, a usage limit), urgent things are still said.
- Messages in the WhatsApp groups Jarvis watches don't make it think again by themselves: the WhatsApp assistant reads
  and answers those. A message from a person still does. At a usage limit it waits until the limit's reset time.
- What **you** set stays exactly as you set it: the work limit, timers, calendar reminders, the briefing and
  wrap-up, focus and study mode.

### Routines and scenes

- *"good morning"* / *"brief me"*: date, today's and tomorrow's saved events, timers, battery; today's calendar
  events and the important unread mail of the Chrome profiles you pick (Settings → Day). Only mail that matters is
  named; Meet updates, attendance sheets, recordings, newsletters and Gmail's Promotions and Social tabs are skipped.
  It also runs by itself at 09:00 (`routines.briefing_at`), within two hours of that time: missed by more (the PC
  was off), it waits for tomorrow, and a restart never says it twice. The calendar part says each event's time and
  title.
- *"wrap up my day"*: today's numbers and how tomorrow starts, by itself at 22:30 (`routines.wrapup_at`; `"off"` =
  only when asked).

### Its name

Call it what you like: You → Profile & look → "What you call me" → Rename (or the phone's Jarvis → Voice → Name, or say *"change your
name to Friday"*). It then answers to *"hi Friday, …"* and still to *"Jarvis, …"*, and says and shows the new name
everywhere. The badge in the web UI's top left, commands (`jarvis doctor`), folders (`~/.jarvis`) and the phone app's
icon keep the word Jarvis. *"Rename yourself to Jarvis"*, or Rename with the box empty, puts the old name back.

### Updating the phone app

When a new release is on GitHub, the app shows "Update … is ready" on Home. Tap Update: it downloads, checks the
file and opens Android's installer; the first time Android asks you to allow installs from Jarvis. Your pairing and
settings stay. If it can't, From GitHub opens the download in your browser with the steps. Settings › App › Updates
shows the app's version and has Check for updates.

**Changelog.** Before you update, the update card's **Changelog** shows what the new version changes in the app (and
in any version you skipped), read from the release on GitHub. After it is installed, Settings › App › Updates ›
**Changelog** shows the changes of the version you have and the ones before it; it works offline.

### Calendars and meeting reminders

Add each Google Calendar in Settings → Day → Calendars: pick its Chrome profile (Work, Study) and paste its secret
address (Google Calendar → Settings → your calendar → Integrate calendar → "Secret address in iCal format"). It is a
live link, read every five minutes, so new and moved events show up by themselves. Keep it private.
- Ten minutes before an event (you choose the minutes) Jarvis reminds you once; for a meeting with a link it asks
  *"Shall I join it in your Work profile?"*. When the meeting starts and you haven't joined, once more. Never during
  another call, and never for all-day, "free" or declined events.
- *"got it"* right after a reminder: no more about that event. *"remind me in 5 minutes"*: once more then.
  *"stop reminding me about standup"* / *"remind me about standup again"*.
- *"join my DBMS lecture"*, *"join my next meeting"*: opens it in its calendar's profile, mic and camera off, and
  presses Join (Google Meet; other links are only opened).
- *"what's on my calendar"*, *"what do I have tomorrow"*, *"what's next"*.
- **Scenes:** *"create a scene called lecture with do not disturb on, go to workspace 3 and open obsidian"*, then
  *"run the lecture scene"* runs it, each step through the safety gate. A scene may hold only instant commands.
  *"list my scenes"*, *"delete the lecture scene"*.

---

## 10. Memory, notes, files and research

**Memory**
- *"remember that my roll number is 21CS042"*, *"remember my exam is on Friday"*. A newer fact replaces the old one;
  if it's only similar, Jarvis asks.
- *"what do you remember about my exam?"*, *"forget what I said about my roll number"*.
- Dated things stop being used after their day. Edit everything on the web UI's Memory page. Only the few facts
  that fit a request go to Claude with it.

**Deadlines and quizzes**
- *"my DBMS exam is on 3 December"*, *"add a deadline physics lab report on Friday"*: in the briefing, and a reminder
  the day before at 6 PM.
- *"what's due this week"*, *"my deadlines"*, *"remove the deadline for DBMS exam"*
- *"quiz me on this pdf"* (the document in front) or *"quiz me on my operating systems notes"*: one question at a
  time, checked and scored. *"stop"* ends it.

**Notes:** *"search my notes for eigenvalues"*, *"what do my notes say about the exam"* (Markdown, text and Org notes
in Documents and ~/Notes; set `notes.folder` to choose), then *"open the first file"*.

**Files** (your home folder; hidden and tool folders are skipped)
- *"find my resume pdf"*, *"find all pdfs in documents"*, *"open my budget file"*, *"what did I work on today"*
- *"what's taking up space in downloads"*, *"find duplicate files"* (nothing is deleted)
- *"organize my downloads"* *(asks)*: loose files sorted into folders inside Downloads; *"undo"* puts every file back.
- *"move the second file to the trash"* *(asks)*, *"rename the budget file to budget 2026"*, *"make a folder called
  Semester 5"*, *"convert my report to pdf"*, *"summarize the lab plan"*. Trash is the desktop's Trash; nothing is
  overwritten; *"undo"* puts it back.
- Several files at once: *"find the old lecture videos and move all of them to the trash"*, or *"trash files 1 and
  3"*: one question for all of them, then it's done.
- *"delete them for good"* or *"permanently delete the second file"* *(asks once, and says it can't be undone)*:
  deleted, not put in the Trash, so there is no undo. Without "for good" or "permanently", Jarvis uses the Trash.

**Research:** *"research the best budget earbuds under 2000"*. Jarvis reads the top pages in a tab of its own and
writes a report with sources (web UI → Research), and tells you when it's ready.

**Everything that wrote to you:** *"who messaged me"*: WhatsApp's unread chats, Gmail's unread count and who wrote on
Telegram, Slack, Discord, Teams and others in the last 6 hours. It only reads, and never keeps the message text.

**To your phone:** *"send buy milk to my phone"* sends a notification through the **ntfy** app. Once: install ntfy,
subscribe to a topic only you know, and put it in You → API keys → ntfy topic.

---

## 11. Your PC's health

- *"which apps are using a lot of memory?"*, *"why is my PC so slow?"*, *"did anything crash today?"*: the AI looks
  with the terminal (memory per app, swap, the system log) and says what it found in a sentence or two (§3, The
  terminal). The full check of everything: web UI → Tasks → Check now.
- *"except Claude, close the rest"*: closes the other apps like clicking their X (said first at free), then says how
  much memory is free.
- Files by voice: *"copy the newest PDF in Downloads to Documents"*, *"make a folder called Taxes in Documents"*.
  Deleting is said first (free) or asked.
- When memory runs low or the system closes an app to free memory, the proactive Jarvis says so and names the
  heaviest apps.
- *"is my system up to date"*: how many updates wait (pacman and the AUR). *"update my system"* *(asks)* opens
  Omarchy's updater in a terminal, where you type your password. Jarvis never types it.
- *"is htop installed"*, *"install htop"* *(asks; a terminal opens)*
- *"docker status"*, *"what containers are running"*; *"git status"*, *"which projects have uncommitted changes"*
- *"run a security check"*: firewall, ports open to your network, SSH, failed logins, waiting updates, disk
  encryption, screen lock. Nothing is changed.
- *"what's listening on port 5173?"*, *"which ports are open"*
- *"back up my data"*: Jarvis's databases now (also once a day; 7 days kept in `~/.jarvis/backups/`).
- *"what's running"*, *"cancel the research"*: background tasks (also on the Tasks page).
- *"status report"*: how Jarvis itself is doing.
- **LM Studio:** *"which local model is loaded"*, *"load qwen model"*, *"unload the local model"*, *"how fast is my
  local model"*. This only manages LM Studio; it doesn't answer as Jarvis.

---

## 12. Coding agents

Jarvis is a voice remote control for **Claude Code**, **Codex** and **Antigravity's CLI**, each in its own terminal
window. Say the agent's name: plain "Claude" means the **Claude Desktop** app.

**See and read**
- *"what are my agents doing"*, *"is Codex done"*: each agent and its state.
- *"what did Claude Code say"*: its last answer (a long one goes to the Chat page; the start is spoken).
- *"show me Claude Code"*: its window comes up.

**Start and prompt**
- *"open Claude Code in Jarvis"*, *"start a new Codex session in my portfolio project"*: a new window and session.
  Projects are looked for in `~/Documents` and `~/Projects` (`agents.roots`). With no project, it opens in your home
  folder.
- *"have Claude Code add dark mode to my site"*: Claude works out the project.
- *"tell it to add tests"*, *"ask Codex what the error means"*: at **free** your words are shown for 3 seconds (say
  "stop" to cancel); at **task** or **ask** they are read back and sent on your yes.
- *"open Claude Code in an empty window and ask it to …"*: a new session on a free workspace, with your task.
- *"ask Claude Code to do what I asked you"*, *"… to check this issue"*: words that point back are sent with the
  request they mean (the file Jarvis found, the problem you described), not on their own.
- Jarvis has no action for some jobs (installing software, setting up a virtual machine). It says so and names what
  it found; then *"ask Claude Code to do that"* hands the whole job over.
- *"connect me to Claude Code"*: everything you say goes to it until *"back to Jarvis"*.
- *"stop Claude Code"* (keeps the session), *"close Claude Code"* or *"close that job"* (only jobs Jarvis started).

**When an agent waits.** Jarvis says when a job finishes, or reads you the agent's question with its numbered
choices. Say *"option 2"* and your pick is shown for 3 seconds, then pressed in its window. Jarvis never picks by
itself, and never answers an agent's permission requests for you.

**Claude Desktop:** *"what's in Claude Desktop"* reads its open chat; *"ask Claude Desktop to …"* types your words in
and sends them (read back first). It refuses while your whole screen is shared.

The web UI's **Coding agents** page (Work → Coding agents) shows a tile for each agent, lit with Read, Show and Stop
when it works or waits for you, and below it what you asked them: pick a prompt on the left to read its whole answer
on the right. The phone's Agents card shows each agent, its state and what it said last.

---

## 13. The phone app

An Android app (Android 11 or newer, with a fingerprint set up) that reaches Jarvis over your home Wi-Fi or
Tailscale, never the open internet.

### Set it up

1. **Install the app:** on the phone, download
   [jarvis-android-arm64.apk](https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk)
   from the latest release, open it, and allow installs from your browser or file manager once. (From the code
   instead: connect the phone by USB with USB debugging on, then `python usertests/phone_app.py --install`.)
2. **Turn on phone access** (off by default): the bar panel's **Phone** page, web UI → Phone,
   *"turn on phone access"*, or `python run.py phone on`.
3. **Pair:** **Pair a phone** on the same pages (or `python run.py phone pair`), scan the QR with the app within 2
   minutes, check both screens show the same 6 digits, and confirm on the PC.
4. **Away from home (optional):** on the same Wi-Fi as the PC nothing more is needed. Tailscale is optional, on Arch
   and on a Mac; to use the phone on mobile data or another Wi-Fi, put Tailscale on the PC and the phone, signed in
   to the same account, and keep it on:
   - **Mac:** install Tailscale from the Mac App Store and sign in from its menu-bar icon; Jarvis finds its command
     inside the app.
   - **PC:** `sudo pacman -S --needed tailscale`, `sudo systemctl enable --now tailscaled` (it then starts at every
     boot), `sudo tailscale up` and sign in at the link it prints. In the Tailscale admin console, **Disable key
     expiry** for the PC so it never signs out.
   - **Phone:** install Tailscale from the Play Store, sign in with the same account, and turn on Android's
     **Always-on VPN** for it (Settings → Network & internet → VPN → Tailscale).
   - **Check:** `tailscale status` on the PC lists the phone; the app connects on mobile data.
5. **Firewall:** if ufw is on, the web UI's Phone page and `python run.py phone list` show the two commands to let phones
   in.

*"turn off phone access"* stops it at once; *"forget my phone"* removes every paired phone.

### Using it

The bar at the bottom: **Home**, **Chat**, the round **talk knob**, **PC**, **Files**. The top bar shows Jarvis's
state, a light/dark switch, Settings and the inbox bell.

- **Talk:** hold the knob and speak, or tap, speak, tap. Type on the **Chat** page.
- **Questions:** a card *"Jarvis needs your yes"* with No and Yes; Yes needs your fingerprint.
- **Home:** your last exchange and a remote of round keys (Play/Pause, Mute, Mute mic, your quick buttons); **More**
  opens every quick button and **No-lock**.
- **PC:** battery, CPU, memory, heat and tasks as meters; a small player; your day (Today or Week); agents; your last
  screenshot with **New**; **Lock**, **Sleep**, **No-lock**.
- **Files:** Documents, Downloads, Pictures or Desktop. Tap a file to download it to the phone's Download/Jarvis;
  hold it to move it to the PC's trash (asks). The round key sends a phone file to the PC's Downloads/From phone.
- **Screenshots:** ask for one and it opens full screen; pinch to zoom, **Save**, **Share**.
- **Share to Jarvis:** in any app, Share → Jarvis: summarise a link, open it on the PC, save a note, or send a photo.
- **Widget and tile:** "Talk to Jarvis" on the home screen, or the Jarvis quick-settings tile, opens Jarvis
  listening.
- **Inbox (the bell):** what happened while the app was closed, grouped by day; a waiting question is on top.
- **WhatsApp (PC tab):** the replies waiting and the sends scheduled for later, with Send, Skip and Cancel (your
  fingerprint each time), then your groups and limits.
- **Settings (the gear):** Jarvis, Your day, Your PC and This phone. The safety level and WhatsApp modes need your
  fingerprint; API keys and phone access are changed at the PC only.
- **PC unreachable:** a banner with **Try again**. Nothing you say meanwhile is kept for later.

---

## 14. The character, the bar panel and the web UI

### The character

Jarvis, Panda, Owl or Penguin, bottom-right. It shows what Jarvis is doing: listening, thinking, typing on a
hologram keyboard, speaking, a question (head tilt and Yes/No in its bubble), dozing in standby, dizzy on an error.

- **Left-click** = talk (again = send; while busy = stop). **Right-click** = stop.
- Drag it anywhere; the place is remembered. Size: Small, Medium or Large.
- It fades after 12 s of quiet and sleeps after 4 minutes.
- In screen shares and recordings it is hidden unless you turn on **Show in screen shares**.

### The bar icon and panel

The tiny Jarvis in the Omarchy bar shows a dot while a question waits, a number when things were held for you, and a
thin line during focus. **Click** = the panel; **right-click** = the web UI.

| Page | What's on it |
|---|---|
| **Home** | the live character (click or **t** to talk), Yes/No, **Today** (work, study and your pace, focus, held things, the next deadline, agents), switches (Hands-free, Gestures, Text only, Standby, Fresh, Stop), the last exchange |
| **Speaking up** | on / off, which brain decides, what matters to you, what it may read, the daily study goal |
| **Character** | which character, bubble, animations, show in screen shares, fade, size, reset place |
| **Voice** | the 10 voices (click to hear), speed, quality, push-to-talk or hands-free, enrol your voice |
| **Brain** | model, effort, manner, window pictures, safety level, who can answer now |
| **Phone** | phone access, Pair a phone, the paired phones |
| **Browser** | the browser setup checklist: Chrome and browser control ready, **Add to …** for each Chrome profile without the extension, the profile used when you name none, WhatsApp (**WhatsApp Web**, **Extensions page**, **Copy folder**, **Community**), **Check again**, **Open in web UI** |

The **footer** on every page: Turn on/off, Restart, Web UI, Log, History, Memory, Settings and **Check for update**
(it becomes **Install update** when one is ready: see [15. Updates](#15-updates)).

**Keys in the panel:** arrows or hjkl to move, Enter, Esc; **t** talk, **f** focus on/off, **y** / **n** answer,
**s** stop, **m** say what was held, **1-7** the pages.

### The web UI

Open it with **Super+Shift+J**, "Jarvis" in the app launcher, a right-click on the bar icon, or `python run.py ui`.
It runs in its own Chrome window at `http://jarvis.localhost:28653`, already logged in.

Every page is in the sidebar on the left, in three groups. A section with several pages opens them under itself.

| Group | Section | Pages |
|---|---|---|
| Deck | **Overview** | **Command**: the core (parts ready, Jarvis's state and live words; click it to talk) with panels left and right, joined to it by lines: today, your day, pulse, reply speed, parts, activity, and what waits for you · **Full-screen HUD** (Esc returns) |
| | **Talk** | **Chat** (type, fix misheard words, full answers) · **History** (search everything, *Ask again*, *Wrong*, export) · **Speed** (how fast each turn was) |
| | **Work** | **Coding agents** · **Research** · **Tasks & diagnostics** |
| | **Memory** | what Jarvis remembers, learned shortcuts, corrected names |
| Connected | **Browser** | **Pages & profiles** (profiles, Jarvis's tabs, screen sharing, recipes) · **Setup** (the checklist) |
| | **WhatsApp** | **Community & groups** (communities, other groups, their modes, limits) · **Setup** (connecting WhatsApp Web) |
| | **Phone** | phone access, pairing, paired phones |
| Setup | **Safety** | **Level & audit** (the level, questions waiting, what Jarvis can do, the audit log) · **Privacy** (pictures of your screen) |
| | **Jarvis** | **Voice** · **Hearing** · **Brain** · **Shortcuts** |
| | **Your day** | the work limit, speaking up, briefing and wrap-up |
| | **You** | **Profile & look** (name, gender, desktop character, colours) · **API keys** · **About & updates** |

- **Top bar:** Jarvis's state, the **search bar** (while you or Jarvis speak it shows the live words, newest on the
  right, at the same size, so nothing in the bar moves), the **palette** switch (Cyan, Bamboo, Ember, Ice), **Stop**,
  **Undo**, **Modes** (Text only, Standby, Hands-free, Gestures) and **Talk**. **Install update** appears here when an
  update is ready.
- **Check for updates** at the bottom of the sidebar (it becomes **Install**): see [15. Updates](#15-updates).
- **Footer:** where you are, the uptime, the version, the reply speed and the level, after the end of each page.
- **Search** (the bar in the top bar, **Ctrl+K**, **/**, or **Search…** under the sections; v1.39): type any words
  you remember and open the page: a page's name, what is on it ("firewall" finds Phone, "gender" finds Profile & look,
  "work limit" finds Your day), any setting by its description ("how fast Jarvis speaks"), or a switch. Arrow keys
  and Enter pick; Enter on *Ask Jarvis* sends what you typed to Jarvis instead.
- **Cards:** hover one and brackets snap onto its corners (on the Overview its line into the core lights up too).
  A click on a card does nothing by itself.
- **Removing asks first:** removing a phone, deleting a memory or a learned shortcut, removing a name, cancelling a
  task, closing a coding agent or replacing a saved key shows a short "are you sure?" box. Cancel is the default.
- **Colours:** four palettes, dark only: Cyan (Jarvis's), Bamboo (Panda's green), Ember (Owl's warm amber) and Ice
  (Penguin's white-silver). They follow your character; the palette switch or You → Profile & look pins one. The
  switch changes only the colours: the character itself is chosen in You → Profile & look.
- **On a phone or a narrow window:** the sidebar is a drawer behind the menu button.
- Data updates live, and after an update the page reloads itself (not while you are typing).

---

## 15. Updates

Every install follows the `main` branch on GitHub. Jarvis checks every 6 hours and asks *"A Jarvis update is ready:
version 0.1.30, 3 changes. Shall I install it?"*

**To check or install yourself:**
- the bar panel's **Check for update** button, which turns into **Install update** when one is ready;
- the web UI's **Check for updates** at the bottom of the sidebar (it becomes **Install**), or **Install update** in the top bar;
- You → **About & updates**: Check now, the changes in the new version, Update now;
- *"is there a Jarvis update?"*, *"update Jarvis"*;
- `jarvis update` (`--check` only looks).

Opening the bar panel or the web UI shows **Install update** straight away if an update is already known.
A click on **Install** is your yes (v1.40): Jarvis installs the update and restarts by itself, with no second
question; the page reconnects in a minute or two. Saying *"update Jarvis"* still asks first at task and ask.

**What happens:** Jarvis gets the new code, sets it up, and restarts (the bar too, if its panel changed). If the new
version doesn't start, the old one comes back by itself; Jarvis tells you how it went.

**To go back:** *"undo the Jarvis update"*, About → Undo the last update, or `jarvis update --rollback`.

**To stop the checks:** About → "Look for updates by itself" → Off.

A copy on another branch or with your own changes (a developer's copy) is never updated: the button says
**Can't update** or **No update**, and the tooltip says why.

**To uninstall** (v1.40): `jarvis uninstall` in a terminal (`jarvis doctor` shows it too). It removes the program, its
service, keys, bar widget, launcher entry, Chrome links, the `/dev/uinput` rule and the code folder, and keeps your data
(`~/.jarvis`) and your API keys. You type `uninstall jarvis` and then your password; it refuses to run without a
terminal or from inside Jarvis, and Jarvis's own commands can never start it. `--dry-run` shows what it would do.

---

## 16. Hand gestures and hands-free

### Hand gestures

Off unless you turn them on. Once: `python setup.py --gesture`.

- *"turn on hand gestures"*: the camera follows your hand (its light and a notification show it). Point to move the
  pointer, pinch to click, pinch with the middle finger to right-click, two fingers up or down to scroll, a fist to
  pause. *"gestures off"* turns them and the camera off.
- While Jarvis asks you something, or while you share your screen, the hand moves nothing.
- Calmer or snappier: `gesture.spring_hz` (lower = smoother). Trackpad style: `gesture.pointer_mode = "relative"`.
- Check: `python usertests/gesture.py`, or `--live 15` (camera on for 15 s, pointer not moved).

### Hands-free (paused)

Hands-free listening is **paused for now**: *"hands free"* answers "Hands-free is paused for now". Use Super+Z or the
phone. When it comes back: say *"hands free"* once, then start each request with *"Jarvis"*. The wake word is heard
on your laptop, and only your enrolled voice (`python run.py enrol`) can change things; another voice needs
Super+Y.

---

## 17. Settings and your data

### Changing settings

In the web UI (Settings), the bar panel, the phone, by voice (voice, speed, safety level), with
`python run.py ctl set <key> <value>`, or by editing `~/.jarvis/config/config.toml` (comments are kept).

| Setting | Default | Meaning |
|---|---|---|
| `voice.name` / `speed` / `steps` | M1 / 1.0 / 8 | voice F1–F5 or M1–M5; speed 0.8–1.4; quality 2 fast, 4 balanced, 8 best |
| `voice.engine` | chosen by setup | `supertonic` (English and Hindi) or `phonon` (lighter, English). Change: `python setup.py --voice …`, then restart |
| `safety.level` | task | ask / task / free |
| `brain.model` / `effort` / `persona` | haiku / low / jarvis | Claude's model, effort and manner |
| `brain.question_model` / `question_effort` | sonnet / medium | who answers questions, and how long it thinks |
| `privacy.screen_to_cloud` | ask | may Claude see a picture of your window: ask / always / never |
| `routines.proactive` | false | Jarvis speaks up by itself |
| `proactive.model` / `guide` | sonnet / "" | the brain that decides what to say; what matters to you, in your own words |
| `proactive.read_messages` / `watch_screen` | true / false | the start of new messages, and errors in a terminal or editor, go to it |
| `whatsapp.model` | sonnet | who reads your WhatsApp groups and writes the replies: sonnet or haiku |
| `routines.briefing_at` / `wrapup_at` | 09:00 / 22:30 | when the briefing and the wrap-up run by themselves |
| `worktime.enabled` / `limit_minutes` | false / 180 | the work limit |
| `study_mode.minutes` | 120 | a study session's length when none is said |
| `desktop.backend` | auto | which window system Jarvis works with (auto finds it; Hyprland on Omarchy) |
| `whatsapp.open_at_start` | true | open WhatsApp out of sight when Jarvis starts, and again if closed while watching |
| `companion.character` / `size` | jarvis / medium | the desktop character and its size |
| `companion.show_in_shares` | false | let screen shares see the character |
| `ui.reader` | quickshell | the answer reader: quickshell or web |
| `ui.port` | 28653 | the web UI's port |
| `updates.check` | true | look for Jarvis updates by itself |
| `keys.*` | Super+Z, A, Y … | the keyboard shortcuts (Jarvis → Shortcuts) |
| `user.name` | your login name | how Jarvis greets you |

### Your data

Everything Jarvis keeps is in **`~/.jarvis/`**, private to you. Deleting or re-cloning the code never loses it.
`JARVIS_HOME` moves it; `python run.py paths` shows where it is.

| Folder | Holds |
|---|---|
| `config/` | `config.toml` (settings), `secrets.env` (API keys, if not in your keyring), `vocab.txt` (names), `instructions.md` |
| `data/` | history, memories, learned shortcuts, timers, screenshots, answers, your voice signature, update runs |
| `logs/` | `jarvis.log`, `audit.jsonl` |
| `backups/`, `models/`, `cache/` | daily backups, speech and voice models, rebuildable cache |

**What leaves your laptop:** your voice while you talk (to AssemblyAI and Groq), requests the rules can't answer (to
Claude), and a picture of your window only when you allow it. If you switch on WhatsApp's *Read voice notes and
pictures*: voice notes of your groups (to Groq) and their pictures and small PDFs (to Claude). The rules, the voice, screen reading, your memories and
the safety gate stay on the laptop.

---

## 18. Troubleshooting

| Problem | Try |
|---|---|
| Super+Z does nothing | Is Jarvis running? The character is grey and asleep when it isn't: the bar panel's **Turn on**, or `systemctl --user restart jarvis`. Re-add the keys: `python setup.py --desktop`. |
| A key shows **not working** (You → API keys) | Its service refused it (the reason is under it). Make a new key on that service's site, paste it and press **Test**. Until then Jarvis stops asking that service for half an hour at a time. |
| A WhatsApp reply isn't what you meant | Say what's wrong before the yes: *"no, don't send this"*, *"make it shorter"*, *"say ma'am"*, *"just reframe what I said"*. What Jarvis reads out is exactly what it sends; nothing goes before your yes (or, at "free", before the countdown ends: say *"stop"*). |
| It heard nothing | Check the two keys (You → API keys) and the microphone (`jarvis first-run` repeats the mic test). |
| It hears me wrong | Speak right after the key; add names to your list; say *"no, I said …"*. Check the mic: `python usertests/stt.py`. |
| "Speech is unavailable: no internet." | Both speech engines are online. Typing still works: the web UI, the phone, or `python run.py ctl ask "…"`. |
| "I can't answer that right now: …" | It says why (Claude not installed, signed out, or a usage limit). Jarvis → Brain → *Who can answer now*. Rules and shortcuts keep working. |
| The bar icon or panel is missing or old | `omarchy-restart-shell` (the bar reads its plugin files only when it starts), or `python setup.py --desktop`. |
| "I can't control Chrome: Open Browser Use isn't installed there" | The Browser setup checklist (bar panel → Browser, or web UI → Browser → Setup) → **Add** next to that profile. |
| "Chrome's link to Open Browser Use names a program that is gone" (or "isn't linked") | Chrome can't start the program, so no profile connects. Run `python setup.py` in the Jarvis folder; an open Chrome connects within seconds. `jarvis doctor` shows the link on its "Chrome linked to Open Browser Use" line. |
| Groups "can't be found", or a check reads only a few messages, while WhatsApp is on another workspace | Hyprland stops drawing a window you can't see, so WhatsApp loads no search results or older messages. Keep that window drawn: add `o.window("^chrome-web\\.whatsapp\\.com.*", { render_unfocused = true })` to `~/.config/hypr/hyprland.lua`; `hyprctl configerrors` should print nothing. |
| WhatsApp says "not connected" | Is WhatsApp Web open in Chrome, in the profile with Jarvis's extension? Browser setup → WhatsApp lists what is missing; `python usertests/whatsapp.py --health` checks it. |
| Screen sharing gets stuck | `python run.py share trace` shows where; *"set up screen sharing"* once if you haven't. |
| **Load unpacked** opens no window | `jarvis doctor`: its file picker line says what is missing. Dragging the folder onto the extensions page works too. |
| A WhatsApp check says it couldn't read one group | The other groups were still read. If it keeps happening, `python usertests/whatsapp.py --probe-search N` (N = the group's number in `--chats`) shows how WhatsApp's search draws it, as counts only. |
| WhatsApp doesn't answer | `python usertests/whatsapp.py --health`. |
| "WhatsApp can't reach Jarvis: its link with Chrome isn't set up" | Usual right after a fresh install. Settings → WhatsApp → Setup → **Let Chrome talk to Jarvis** (or `python setup.py --whatsapp`), then reload the WhatsApp tab. |
| Clicks fail: "I can't use /dev/uinput (no permission)" | The message says the fix. After a fresh install: log out and back in once. Otherwise run `install.sh` again: its rule lets the person at the screen click at once. `jarvis doctor` shows the same line. |
| "I couldn't find WhatsApp's Archived folder" | WhatsApp shows the Archived entry only while a chat is archived, and above the unfiltered chat list (set the filter to All). If it is there and Jarvis still can't find it, WhatsApp changed its page: `python usertests/whatsapp_more.py --probe-archived` describes it. Nothing was changed. |
| WhatsApp says it "couldn't find" a part of its page (a reaction, a poll, the members, a chat's menu, a voice note) | WhatsApp changed its page, or that part has not been checked on your version yet; nothing was changed and the rest works. `python usertests/whatsapp.py --test-probe` shows which parts the page has. The new checks are `--chats`, `--broadcast-dry "A and B"`, `--later`, `--react-test` (your test chat only), `--poll N` and `--media [N]`. |
| Phone: "A call is using your mic" | Android gives the mic to a call. Type instead, or speak to the PC. |
| Phone: Update says "signed with a new key" (or Android says the package conflicts) | That release was signed with another key than your app. Uninstall Jarvis on the phone once, install the new version (From GitHub), and pair it again. |
| The PC locked by itself while I was at it ("left with the phone") | Since v1.48 it locks only when the phone had answered on the Wi-Fi shortly before it went quiet. If it still happens, turn off Settings → Day → *Lock the PC when I leave with my phone*. |
| The time is hours off after using Windows (dual boot), and the morning briefing came at night | Windows keeps the PC's hardware clock in local time. In Windows, as administrator: `reg add "HKLM\SYSTEM\CurrentControlSet\Control\TimeZoneInformation" /v RealTimeIsUniversal /d 1 /t REG_DWORD /f`, then restart. Jarvis no longer says a briefing more than two hours late either way. |
| Phone can't connect away from home | Normal without Tailscale (it is optional). For away from home, Tailscale must be on, on both the PC and the phone, with the same account. |
| Phone page: "qrencode isn't installed" | `sudo pacman -S qrencode` (a Mac: `brew install qrencode`, or let the next update install it), then **Pair a phone** again. |
| Mac: "how many apps are open?" | Jarvis counts the apps in the Dock and their windows (minimised ones, and those on another desktop when Screen Recording is on). |
| Mac: Jarvis can't start or type into Claude Code | Allow Jarvis to control Terminal when macOS asks (System Settings → Privacy & Security → Automation). Claude Code in iTerm is seen but typed into only when iTerm has one window. |
| Mac: a long request was cut off | A recording stops after a minute on a Mac; Jarvis says where it stopped and joins what you say next to it. |
| The update button says "Can't update" | Hover it for the reason. A developer's copy (another branch or local changes) is never updated. |
| An update went wrong | The old version comes back by itself. To go back by hand: *"undo the Jarvis update"* or `jarvis update --rollback`. |
| Sound devices wrong after a crash | Start Jarvis once: it puts them back. |
| Something odd happened | *"why did you do that?"*, the History page, the audit log (Safety → Level & audit), `~/.jarvis/logs/jarvis.log`. |
| General check | `jarvis doctor` |

---

## 19. Command reference

Run as `jarvis <command>` (after install.sh) or `python run.py <command>` (in the code folder).

| Command | Does |
|---|---|
| *(none)* | start Jarvis |
| `first-run` | the setup wizard |
| `doctor` | check the machine and say how to fix problems |
| `update [--check \| --rollback]` | install the newest Jarvis, only look, or go back |
| `ui [--print-url]` | open the web UI, logged in |
| `enrol [--test]` | teach Jarvis your voice / see your scores |
| `replay [last \| N \| all \| id] [--run]` | decide saved requests again and show what would change |
| `phone pair \| list \| revoke <id> \| on \| off` | phone access |
| `paths` | where Jarvis keeps your data |
| `version` | the version |
| `ctl <command>` | talk to the running Jarvis (below) |

**`ctl` commands:** `status`, `watch` (every event live), `ask <text>`, `say <text>`, `talk [start|stop]`,
`cancel`, `yes`, `no`, `undo`, `level [ask|task|free]`, `do <kind> name=value …`, `actions`, `audit [count]`,
`set <key> <value>`, `handsfree [on|off]`, `fresh`, `today`, `reader`, `shutdown`, `help` (lists them all).

**Setup options:** `python setup.py` (everything), `--desktop` (keys, bar panel, launcher; `--undo-desktop`),
`--gesture`, `--whatsapp`, `--service`, `--voice supertonic|phonon|auto`.

**Run-by-hand checks:** `python usertests/<name>.py --help`, one per feature: `stt`, `tts`, `hands`, `screen`,
`brain`, `learning`, `agents`, `browser`, `whatsapp`, `phone`, `companion`, `day`, `study_mode`, `gesture`, `memory`
and more. Each changes nothing unless you ask it to.
