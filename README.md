<div align="center">

# Jarvis

**Talk to your Linux PC or Mac. It hears you, does the job, and answers out loud.**

A voice assistant for Arch Linux ([Omarchy](https://omarchy.org) · Hyprland · Wayland) and, in beta, **macOS**, with a
desktop character, a web UI and an Android app. Every action goes through one safety gate you control.

[![Release](https://img.shields.io/github/v/release/lucifer046/JARVIS?label=release)](https://github.com/lucifer046/JARVIS/releases/latest)
[![License: MIT or GPL-3.0](https://img.shields.io/badge/license-MIT%20or%20GPL--3.0-blue)](#license)
[![Python 3.13 | 3.14](https://img.shields.io/badge/python-3.13%20%7C%203.14-3776AB)](pyproject.toml)
[![Platform: Arch Linux | macOS beta](https://img.shields.io/badge/platform-Arch%20Linux%20(Omarchy%2C%20Hyprland)%20%7C%20macOS%20beta-1793D1)](#setup-guide)
[![Android app](https://img.shields.io/badge/Android-download%20APK-3DDC84)](https://github.com/lucifer046/JARVIS/releases/latest/download/jarvis-android-arm64.apk)

**[Website](https://lucifer046.github.io/JARVIS/)** · [What it does](#what-it-does) · [Setup guide](#setup-guide) · [Phone and Tailscale](#step-7-the-phone-app-and-tailscale-optional) ·
[macOS beta](#macos-beta) · [Starting, updating and uninstalling](#starting-stopping-updating-and-uninstalling) · [Troubleshooting](#troubleshooting) ·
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
| **Minds WhatsApp** | Reads the groups you chose (several communities, other groups too), tells you what needs you, sends what you dictate after your yes. |
| **Answers hard questions** | Claude works them out; the full answer opens in a reader with formulas, code and tables. |
| **Looks after your day** | Work limit, study time, focus sessions, and (when you let it) its own judgement of what is worth saying, learned from how you react. |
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

**On a Mac?** The [macOS beta](#macos-beta) has its own short guide; steps 2 and 5 to 7 are the same there.

**You'll need:** an Omarchy (Arch Linux, Hyprland) laptop with a microphone and internet; a Claude account on a paid plan (Pro or Max);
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

The WhatsApp assistant reads the groups of **the communities** (and other groups) you choose, tells you what needs you, and sends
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
6. **Choose your chats:** web UI → **WhatsApp → Community & groups**. Type a community's name and press **Add**,
   then press **Find groups** on its row, tick the groups Jarvis may read and press **Confirm**. Add as many
   communities as you like. For groups that are in no community press **Find groups** on the **Other groups** row,
   tick them and press **Add**. A community's group that you keep in WhatsApp's **Archived** folder is found there
   too (marked archived), checked and replied to there, and stays archived: Jarvis opens that folder in the WhatsApp
   tab itself and puts the page back. Groups in no community are never looked for in Archived. Each group starts in
   **read only** mode: Jarvis reads and suggests, and sends nothing by itself; right after you add groups it asks
   once whether to reply in the new ones by itself (*Auto*). A chat's name can be used only once.

**Check:** say *"check my WhatsApp"*. **Send to several groups at once:** *"tell Events Team and Tech Wing that we start at 6"* (one yes covers all). **On the phone:** the app's PC tab opens the WhatsApp page straight at any of its sections: Waiting (replies to Send or Skip, scheduled sends to Cancel), Groups (each group's mode and how much Jarvis takes part), Rules and Sent; each change asks for your fingerprint. **Send later:** *"at 6 tell Events Team we start"* (asked once, now; sent at the time). **React:** *"react with a thumbs up to Asha's message"* (one of 👍 ✅ ❤️ 😂 🙏 🎉, asked first like a message). **Mute, pin, archive, mark read:** *"mute Events Team for a week"*, *"pin Tech Wing"*, *"mark Events Team unread"*, *"archive Study Circle"* (it rearranges only your own list, but Jarvis opens the group first, which marks its messages read, and others can see that; *"undo that"* reverses it; a group Jarvis checks is never archived: switch it off first). **Decisions:** *"what did we decide about the fest budget?"*. **Polls:** *"what are the poll results in Tech Wing?"*, *"who hasn't voted?"* (a read: nothing is sent). **Voice notes and pictures:** off until you switch on *Read voice notes and pictures* in WhatsApp settings; then a check writes out voice notes (sent to Groq; Jarvis plays each for a moment to get it, so its sender sees it played) and describes pictures and small PDFs (sent to Claude), only in groups Jarvis reads. Later, if you like: **Watch my groups** (Jarvis checks every few minutes and
speaks only when something needs you; in a call it shows group names and counts on screen and speaks right after),
and each group's mode (read only, drafts or auto) with its limits (an hourly limit, a sixth of it in any ten minutes).
The communities' names and your groups stay on this PC, in `~/.jarvis/config/whatsapp.toml`.

### Step 7: The phone app and Tailscale *(optional)*

The Android app talks to Jarvis, types, browses your PC's files, takes screenshots and approves risky actions with
your fingerprint. It reaches the PC over your **home Wi-Fi**, or from anywhere through **Tailscale** (a private
network between your own devices). It never goes over the open internet.

**Do you need Tailscale?** No: it is optional, on Arch and on a Mac. Without it the phone works on the same Wi-Fi as
the PC; Tailscale only adds using it away from the PC's network.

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

#### 7c. Tailscale on the PC *(optional)*

On a Mac: install **Tailscale** from the Mac App Store (or [tailscale.com/download](https://tailscale.com/download)),
open it from the menu bar and sign in; Jarvis finds its command inside the app by itself. On Arch:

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

#### 7d. Tailscale on the phone *(optional)*

1. Install **Tailscale** from the Google Play Store.
2. Open it and sign in with the **same account** as the PC; allow the VPN connection when Android asks.
3. **Keep it on by itself:** Android Settings → Network & internet → **VPN** → Tailscale (the gear) → turn on
   **Always-on VPN**. The phone then stays on Tailscale after a restart too.

**Check:** on the PC, `tailscale status` lists your phone. Turn off the phone's Wi-Fi and open the app on mobile
data: it connects. The web UI's Phone page shows the Tailscale address (without Tailscale it says **optional, off:
this Wi-Fi only**, which is fine), and **Only the home Wi-Fi works** while no phone is on this PC's Tailscale.

#### 7e. If a firewall blocks the phone

If you use `ufw`, the web UI's **Phone** page (and `jarvis phone list`) shows **Phones can't get through the
firewall** with the two commands for your network. They look like this; run them once:

```bash
sudo ufw allow from 192.168.1.0/24 to any port 8766 proto tcp     # the home Wi-Fi
sudo ufw allow in on tailscale0 to any port 8766 proto tcp        # Tailscale
```

*"turn off phone access"* stops it at once; *"forget my phone"* removes every paired phone. Full guide:
[User manual → The phone app](docs/USER-MANUAL.md#13-the-phone-app).

## macOS beta

> [!NOTE]
> **Beta.** Jarvis runs on a Mac through its own menu-bar app, with the same hover bot, voice and web UI as on
> Linux. It is newer there than on Arch, so some things may still be rough: please
> [report](https://github.com/lucifer046/JARVIS/issues) anything that goes wrong. Updates come by themselves, as on
> Linux.

**You'll need:** a Mac with macOS 13 or newer (Apple silicon or Intel), a microphone and internet;
[Homebrew](https://brew.sh); a Claude account on a paid plan (Pro or Max); the two free keys of
[step 2](#step-2-the-assemblyai-and-groq-keys); Google Chrome for the browser and WhatsApp; an Android phone for the
app.

1. **Homebrew** (skip if you have it; it asks for your password and installs Apple's Command Line Tools too):
   ```bash
   /bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
   ```
   **Check:** `brew --version` prints a version.
2. **Install Jarvis**, with the same one command as on Linux:
   ```bash
   curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
   ```
   It installs every tool Jarvis uses with Homebrew (`qrencode` for the phone's pairing code among them), Claude
   Code with npm when it is missing, Jarvis in `~/.local/share/jarvis` with its voice and web UI, the **Jarvis app**
   in `~/Applications`, and a `jarvis` command; then it starts the wizard. macOS asks for your login password once
   (to trust Jarvis's own signing certificate) and may ask whether codesign may use its key: click **Always Allow**.
   If Apple's Command Line Tools are missing, their installer opens: run the command again when it finishes. To type
   `jarvis` anywhere: `echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.zshrc`, then open a new Terminal.
3. **The wizard and two permissions:** it asks for the Claude sign-in (only if needed), your two keys and a
   microphone test, then opens Jarvis (any time later: `jarvis first-run`). It opens **Accessibility** and **Screen
   Recording** in System Settings in turn: switch **Jarvis** on in each (add it with **+** if it isn't listed); it
   restarts Jarvis for you. The microphone is asked the first time you talk. **Check:** `jarvis doctor` shows both
   with a tick.
4. **Talk:** Jarvis is a round icon in the menu bar, and its character floats at the bottom right: click it to talk,
   drag it anywhere. Or press **Cmd+Option+Z**, speak, and press it again (on a Mac, "Super" in Jarvis's shortcuts
   is Cmd+Option). It starts at every login (untick "Start at login" in its menu to stop that). **Check:** the menu
   says *Jarvis: idle*, and *"what time is it"* gets a spoken answer.
5. **The browser, WhatsApp and the phone:** the same as on Linux, steps [5](#step-5-the-browser) to
   [7](#step-7-the-phone-app-and-tailscale-optional) (Chrome from [google.com/chrome](https://www.google.com/chrome/)).
   Tailscale is optional; on a Mac it comes from the Mac App Store. When you ask Jarvis to start or type into Claude
   Code, macOS asks once whether Jarvis may control **Terminal**: allow it.

**If something is off on the Mac:** slow speech with pauses means Low Power Mode is on (turn it off in System
Settings → Battery); *"Open Browser Use isn't installed there"* means the Chrome profile Jarvis uses has no
extension (`jarvis doctor` names the profiles that have it: install it there too, or set `browser.profile` to one of
those); *"qrencode isn't installed"* on the Phone page: `brew install qrencode` (an update installs it too). More in
[Troubleshooting](#troubleshooting). Developers testing the Mac parts by hand: `usertests/macos.py`
([macOS plan](https://github.com/lucifer046/JARVIS/blob/main/docs/planning/platforms/03-macos.md)).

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
| A key shows **not working** (You → API keys) | its service refused it: make a new key at console.groq.com or assemblyai.com, paste it, and press **Test**. |
| "I can't control Chrome" | Browser → Setup: add Open Browser Use to that profile. |
| "Chrome's link to Open Browser Use…" | run `python setup.py` in the Jarvis folder; an open Chrome connects in a moment. |
| A WhatsApp reply isn't what you meant | Say what's wrong before the yes: *"no, don't send this"*, *"make it shorter"*, *"just reframe what I said"*. What Jarvis reads out is exactly what it sends. |
| WhatsApp isn't connected | WhatsApp → Setup: reload the WhatsApp tab; check the extension is on in `chrome://extensions`. |
| "WhatsApp can't reach Jarvis: its link with Chrome isn't set up" | Settings → WhatsApp → Setup: **Let Chrome talk to Jarvis** (or `python setup.py --whatsapp`), then reload the WhatsApp tab. |
| WhatsApp groups "can't be found", or a check reads only a few messages, while WhatsApp is on another workspace | Hyprland stops drawing a window you can't see. Keep the WhatsApp window drawn: add `o.window("^chrome-web\\.whatsapp\\.com.*", { render_unfocused = true })` to `~/.config/hypr/hyprland.lua` (Hyprland reloads by itself; `hyprctl configerrors` should print nothing). |
| "I can't use /dev/uinput (no permission)": clicks fail | It says what to do: log out and back in once (the install added you to the `input` group after this login began), or run `install.sh` again. |
| A check says it couldn't read one group | The other groups were still read. If it keeps happening for that group, `python usertests/whatsapp.py --probe-search N` (N = its number in `--chats`) shows how WhatsApp's search draws it, as counts only. |
| WhatsApp says it "couldn't find" a part of the page (a reaction, a poll, the members, a chat's menu, a voice note) | WhatsApp changed its page, or that part has not been checked on your version yet. Nothing was changed; the rest keeps working. `python usertests/whatsapp.py --test-probe` shows which parts the page has. |
| **Load unpacked** opens no window | `jarvis doctor`: its file picker line says what is missing. Dragging the folder works too. |
| The phone can't pair | phone access must be on; scan within 2 minutes; check the firewall (7e). "qrencode isn't installed": `sudo pacman -S qrencode` (a Mac: `brew install qrencode`). |
| The phone's Update says "signed with a new key" (Android: the package conflicts) | That release was signed with another key: uninstall Jarvis on the phone once, install the new version, pair again. |
| The clock is hours off after Windows (dual boot) | Windows keeps the hardware clock in local time; make it keep UTC: [manual → Troubleshooting](docs/USER-MANUAL.md#18-troubleshooting). |
| The phone works only at home | That is normal without Tailscale (it is optional). For mobile data: Tailscale on both, same account, both on (`tailscale status` lists the phone). |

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
  handle (to Claude), and a picture of your screen only when you allow it (Safety → Privacy). Only if you switch on
  *Read voice notes and pictures* for WhatsApp: voice notes of your groups (to Groq), pictures and small PDFs (to Claude).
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
