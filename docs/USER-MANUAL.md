# Jarvis — User manual (v1.17)

Jarvis is your voice assistant for this laptop (Omarchy / Hyprland). You talk, Jarvis hears you, does
the thing on your PC through one safety gate, and answers out loud. This manual covers everything built
up to **v1.17**. The full list of features with what each is for: [FEATURES.md](FEATURES.md).

Contents:
1. [Is it ready to use every day?](#1-is-it-ready-to-use-every-day)
2. [Starting and stopping](#2-starting-and-stopping)
3. [Talking to Jarvis](#3-talking-to-jarvis)
4. [What you can say](#4-what-you-can-say)
5. [Words that control Jarvis itself](#5-words-that-control-jarvis-itself)
6. [Safety: questions, undo, levels](#6-safety-questions-undo-levels)
7. [The brains: Claude and Sonnet](#7-the-brains)
8. [Hands-free mode](#8-hands-free-mode)
9. [Teaching Jarvis](#9-teaching-jarvis)
10. [The web UI, the character and the bar panel](#10-the-web-ui-the-character-and-the-bar-panel)
11. [Settings and where your data lives](#11-settings-and-where-your-data-lives)
12. [Troubleshooting](#12-troubleshooting)
13. [Command reference](#13-command-reference)

---

## 1. Is it ready to use every day?

**Yes, for desktop-assistant work, as a first-week trial.** Everything below is built, has automated
tests (304 passing), and the machine check (`python run.py doctor`) passes all 29 checks. What already
works day to day:

- talking by Super+Z (or hands-free), with good hearing of names (AssemblyAI + Groq; no offline hearing since D176);
- apps, windows, workspaces, media, volume, brightness, Wi-Fi, Bluetooth, power, timers and reminders,
  questions about your PC, keys and typing, reading and clicking the screen, screenshots, dictation;
- questions, chat and multi-step requests through Claude (your own plan), Sonnet for hard ones;
- the safety gate, undo, the web UI, history and learning.

**What to expect in the first week:**
- Your own spoken tests from each step haven't been run yet (they are listed in each step's update log).
  The first days are the real shakedown: when something is heard or done wrong, say **"that was
  wrong"** and tell me what happened; the History page and `python run.py replay` show the details.
- **Not built yet:** browser control (opening sites, Gmail, Meet, filling forms), WhatsApp, long-term
  memory ("remember that …"), morning briefings, phone access. Claude will say plainly when it can't do
  something; it never pretends.
- **Starting:** Jarvis **starts by itself at every login** (installed 2026-11-16 for the beta; section 2).
- **Cost:** commands handled by rules and learned shortcuts cost nothing. Claude
  turns use your Claude plan's limits (about 4.5 k tokens per request).

Before you rely on hands-free, do these once: `python run.py enrol` (your voice), and
`python usertests/handsfree.py --live 30` (does it hear your "Jarvis"?).

---

## 2. Starting and stopping

All commands are run in the Jarvis folder (`~/Documents/Jarvis`).

| What | How |
|---|---|
| First-time setup (already done on this laptop) | `python setup.py`, then `python setup.py --desktop` (adds Super+Z / Super+A / Super+Y / Super+Shift+J, the bar panel and "Jarvis" in the app launcher) |
| WhatsApp assistant (v1.19, being built) | `python setup.py --whatsapp`, then load `extension/jarvis-whatsapp` unpacked in Chrome Profile 1 (Developer mode); check with `python usertests/whatsapp.py --health`. The community is set in Settings → WhatsApp |
| **Jarvis starts at login** (installed) | It runs as a systemd user service: nothing to start. The Jarvis character appears bottom-right. If it ever freezes for 30 s, systemd restarts it. |
| Is it running? | `systemctl --user status jarvis` (or `python run.py ctl status`) |
| Restart it (e.g. after an update) | `systemctl --user restart jarvis` |
| Stop it for now | `systemctl --user stop jarvis` (or say "shut yourself down"; it starts again at the next login) |
| Turn auto-start off / on | `systemctl --user disable --now jarvis` / `systemctl --user enable --now jarvis` |
| Run it in a terminal instead (to watch it) | stop the service first, then `python run.py` (Ctrl+C stops it). With the service running, `python run.py` says Jarvis is already running. |
| Its log | `~/.jarvis/logs/jarvis.log` (also `journalctl --user -u jarvis`) |
| Install auto-start on another machine | `python setup.py --service`, then `systemctl --user enable --now jarvis` |
| Open the web UI | `python run.py ui` (opens your browser, already logged in), or right-click the bar icon |
| Use an update | say "restart yourself" (asks first), press "Restart to update" in the web UI, or `python run.py restart`. The companion's bubble says when newer code is on disk; a running request is never cut short |
| Check the machine | `python run.py doctor` |
| Watch everything live | `python run.py ctl watch` (in another terminal) |

---

## 3. Talking to Jarvis

**Push-to-talk (default):** press **Super+Z**, speak, press **Super+Z** again. The character (bottom-right)
turns to "listening", then "thinking", then speaks. Pressing Super+Z while Jarvis talks interrupts it.

**Stop everything: Super+A.** One press stops whatever Jarvis is doing, at once: speech is cut mid-word,
Claude's answer and the request stop, a WhatsApp check or auto-reply stops, a free-mode countdown is
cancelled, open yes/no questions are dropped, and the mic closes. What already happened stays done (say
"undo" where that works). Saying "stop everything" does the same. (Auren's talk key moved to Super+Shift+A.)

**Hands-free:** paused for now (D176): "hands free" answers "Hands-free is paused for now". When it is back:
say "hands free" (once), then start each request with **"Jarvis"** or **"Hey Jarvis"**. See [section 8](#8-hands-free-mode).

**Typing:** type in the web UI's top bar or Chat page, or run `python run.py ctl ask "volume 40"`.

**English, Hindi or Hinglish:** speak the way you like. Two engines hear every turn (AssemblyAI and Groq
Whisper). Groq's text is used (it hears Hindi, song names too, written in Roman letters); AssemblyAI is the
backup when Groq hears nothing or fails (`stt.primary: cloud` in config brings back the old AssemblyAI-first
order). Common Hinglish commands are instant ("WhatsApp kholo",
"Chrome band karo", "awaaz badhao", "workspace 5 pe jao aur wahan WhatsApp open karo"); everything else goes to
Claude as you said it. When Groq hears Hindi, its words always win over AssemblyAI (which knows only English), and
Jarvis also gets the same words in Hindi script, so song and film names are right. Jarvis answers in English, but the
Hindi words it quotes (a song name, a WhatsApp message) are spoken by the Hindi voice and shown in English letters
("Here is your song tu shayar hai main teri shayri"); searches are typed in English letters. Text you dictate (a
WhatsApp reply) is sent exactly as spoken.

**Tips for best hearing:**
- Speak normally, right after pressing the key. Short pauses are fine; the key ends the turn, not silence.
  The mic stays open 0.3 s after you press the key again, so your last word isn't cut.
- Put names you use often in your name list (Settings → Hearing, or `~/.jarvis/config/vocab.txt`).
- If a name comes out wrong, say **"no, I said Rekha"**. It's remembered.

---

## 4. What you can say

These are understood instantly (no AI). Other wordings usually work too: Claude handles them.

**Apps and windows**
- "open Chrome", "launch Files", "switch to Obsidian", "close Chrome" *(asks)*
- "close this window" *(asks)*, "minimize", "maximize this", "fullscreen", "float this", "pin this"
- "close everything", "close all the apps on all my workspaces and then shut down", "close everything except Spotify
  and restart" *(one question for the whole plan)*: every window on every workspace closes at once; if an app is
  still asking you to save, Jarvis tells you and does **not** shut down. "Close claude" takes the Claude app off your
  screen; its background process keeps running.
- "what windows are open"
- after Jarvis opens or moves something: "close it", "move it to workspace 3"

**Workspaces**
- "workspace 3", "go to workspace five", "go to an empty workspace", "move this to workspace 2"

**Media and sound**
- "play", "pause", "next song", "previous", "what's playing"
- "volume up / down", "volume 40", "mute", "unmute", "mute the mic"

**Display, notifications, connectivity**
- "brightness up", "brightness 60", "night light on", "do not disturb on", "clear notifications"
- "turn off wifi" *(asks)*, "turn on wifi", "bluetooth on", "bluetooth off"

**Power**
- "lock the screen", "put the computer to sleep", "shut down the computer" *(asks)*,
  "restart the computer" *(asks)*, "performance mode", "power saver mode"
- "shut down" on its own → Jarvis asks whether you mean it or the computer.

**Timers and reminders**
- "set a timer for 10 minutes", "25 minute timer"
- "remind me in 20 minutes to check the oven", "remind me to call Mom at 9 pm", "wake me up at 7"
- "what timers do I have", "cancel the timer", "cancel all timers"

**Questions about your PC**
- "what time is it", "what's the date", "battery", "am I charging", "CPU temperature",
  "how much RAM am I using", "how much disk space is left", "uptime", "what's my IP address",
  "which Wi-Fi am I on", "what's using my CPU", "which power profile"

**Keys, typing, mouse**
- "copy", "paste", "select all", "save", "find", "new tab", "close tab", "reopen tab", "refresh",
  "go back", "go forward", "press enter", "press ctrl shift t"
- "type hello world"
- "click", "right click", "double click", "scroll down", "scroll up"

**The screen**
- "what's on my screen", "read this", "copy the text on the screen"
- "click Save", "click the second Next", "double click Report" (risky words like Send / Delete / Pay ask)
- "take a screenshot", "screenshot of this window", "screenshot of a region" (drag a box)
- **Screen peek** (v1.32): "what's happening on workspace 2?" / "on my second workspace" / "on my screen" is
  answered in words (Claude looks at a picture; nothing is sent anywhere). "Send me a screenshot of workspace 2",
  "show me workspace 2", "screenshot of the Chrome window", "send me a screenshot" send the picture to your phone
  (the phone that asked; asked at the PC, the one phone that is connected). A workspace that isn't on screen flashes
  for about 0.2 s while Jarvis switches there and back. Never asks, at any safety level. Hinglish: "workspace 2 ka
  screenshot bhejo", "dusre workspace pe kya chal raha hai". Refused: a locked PC, a minimized window, and switching
  workspaces during a screen share. A private window (password manager, bank, sign-in) is sent to your phone, but
  never shown to Claude for "what's happening" (then only the window titles are read). Both at once: "give me a
  screenshot of my screen and tell me what's happening" sends the picture and says what is on it (one picture).
- When the words can't be found (an icon, an empty search box, a dialog, another app), Jarvis's **screen agent**
  looks at the screen and moves the pointer there itself (v1.30). The first time after each start it asks "May I send
  pictures of your screen to Claude?" (web UI → Settings → Brain: "Ask after each start" or "Don't ask").

**The browser** (your real Chrome, in tabs Jarvis opens; your own tabs are only listed, never changed)
- "open github.com", "open docs.python.org in work profile", "google weather in Delhi",
  "search the web for python asyncio in study 2 profile"
- "what tabs are open" (named by profile), "list my browser profiles", "close the tabs you opened"
- no profile named = **Personal** (setting `browser.profile`). A profile without a Chrome window gets one
  opened. Profiles without the Open Browser Use extension (Study, Study 2, Sneha) are refused with the reason.
- Ask Claude "read that page to me" or "what does this page say" for the page Jarvis opened.
- On the tab in front, even one you opened yourself: "click on join now", "click on the search bar", "click on the
  search button and search lofi beats", "in YouTube search tum hi ho", "join this meet" (v1.30).
- "open Chrome in workspace 4 with my work profile" (the window is moved there; a plain window, no Google tab).
- A request cut off after "and" ("close Chrome and…") is kept: Jarvis asks "And then?" and joins your next words
  to it ("…shut down my laptop"), so both run in order.
- "open the first result", "click the third link", "open the last result" (instant); anything else on a page
  ("sign in with Google", "add the second one to the cart", "fill the search with my roll number") goes to Claude,
  which reads the page, clicks and types one step at a time, and looks at a screenshot when the page doesn't react.
  A click on Send, Pay, Buy, Delete … always asks you first; Jarvis never types passwords, card numbers or codes.

**Your usual sites** (instant)
- "search lofi beats on YouTube", "search Flipkart for earbuds sorted by price", "search GitHub for …",
  "search … on maps", "check my email", "read my unread emails", "what's on my calendar today"
- "open the Jarvis Society mail and tell me what they're asking", "read the third mail": Jarvis opens that mail in
  its Gmail tab (searching Gmail if it isn't in the list) and tells you what it says. Gmail views open in the same
  tab, not a new one.
- on the open YouTube video: "play at 1.5x speed", "skip forward 10 seconds", "go back 30 seconds", "skip the ad"
- in the open call: "mute me", "unmute me", "turn off my camera", "admit them", "raise my hand", "leave the call"
  *(asks)*, "end the call for everyone" *(asks; only works when you are the host)*
- "read the chat box of this meet": Jarvis reads every message in the call's chat from the page itself (sender,
  time, whole text), opening the chat panel if it is closed. Other windows: "read my screen" gives Claude all the
  window's text in reading order, so a side panel isn't cut off or mixed up.
- from WhatsApp: "open the Canva link from the RCs Team Heads group in Chrome": Jarvis reads the links shared in that
  group today (newest first) and opens the one you mean.
- "send what's on my clipboard to the PR team group": Jarvis reads your clipboard and reads it back word for word
  before sending (text only; images can't be sent yet). Groups can be named by their initials ("PR team" = Public
  Relations Core Team); initials that fit two groups get "which one?".
- "edit my last message, it's Rahul not Hush": Jarvis changes that message in place with WhatsApp's own Edit (it
  reads back the old and new words and asks first). WhatsApp allows edits for about 15 minutes; after that Jarvis
  says so and offers to delete and re-send, only if you say yes.
- "tag Rahul and say make the reel today" / "tag everyone and say …": Jarvis @mentions Rahul, picked from the
  group's members list (two people called Ravi get "which one?"); "everyone" uses WhatsApp's @all where your group
  has it, otherwise it simply writes "@all" before the message.
- If Jarvis isn't sure what it heard, it asks "Did you say: …?"; a "yes" then does it, a "no" drops it.
- WhatsApp may stay on another workspace: Jarvis never pulls it to the front. "What's new in X" reads just that
  group; a full check reads your most recent chats and says so (a hidden window can't scroll its list).
- Shopping is search, sort and open only: Jarvis never adds to cart, buys or pays.
- **Recipes**: after doing something on a site, say "remember this as attendance"; later "run recipe attendance"
  repeats it without asking Claude. "What recipes do I have?" lists them.
- The web UI's **Screen & browser** page shows your profiles, Jarvis's tabs (with a "Look at it" screenshot), the
  last screen-share attempt, your recipes and the last benchmark (`python usertests/browser_bench.py`).

**Routines**
- "good morning" / "brief me" → the briefing (date, what you asked to remember for today and tomorrow, timers, a
  low battery; Gmail and Calendar too if you switch on `routines.briefing_mail` / `routines.briefing_calendar`).
- "wrap up my day" → today's numbers; "what did we do yesterday" works from the next day.
- To hear them by themselves, set `routines.briefing_at = "07:30"` / `routines.wrapup_at = "21:00"`.
- **Scenes:** "create a scene called study with do not disturb on, go to workspace 3 and open obsidian", then
  "study mode" runs it (each step through the safety gate). "List my scenes", "delete the study scene".
- **Research:** "research the best budget earbuds under 2000" → Jarvis reads the top pages in a tab of its own and
  writes a report with sources (Research page); it tells you when it's ready (a minute or two).
- **Speaking up by itself** (v1.35; `routines.proactive = true`, or Settings → Day): a morning greeting with the
  briefing at your first time at the PC (when no briefing time is set), "welcome back" with what came in while you
  were away, a break after 90 minutes without a pause, a note after 1 AM, an offer after the same action fails three
  times, battery / disk / heat warnings, and habits (D186: an app you usually open about now, once a day each, e.g.
  "Sir, you usually open WhatsApp around this time."; learnt from the last two weeks, at least 4 days in the same
  hour). "Not now" right after one quiets that kind for the day; three times in
  a week switches it off (back on in Settings → Day, or on the phone under Speaking up).

**Work limit** (v1.35; work = your **Work** Chrome profile, WhatsApp never counts)
- "turn on the work limit" (or Settings → Day, or the phone's Work and study) → once 3 hours of work are done today
  (`worktime.limit_minutes`), Jarvis says "Sir, your work time is up. Now you have to study." and again every
  10 minutes while a Work window is in front. Fifteen minutes before, a heads-up. The limit starts again at midnight.
- "how long have I worked today?", "how much did I study today?" (the **Study** profiles count as study, and so
  does a page in any other profile whose title has a study word: "lecture", "live session", "tutorial", "course",
  "lesson", "NPTEL"; change the words in Settings → Day or the phone's Work and study).
- "give me twenty more minutes" (twice a day). "Turn off the work limit for today", "set my work limit to 4 hours".
- Half an hour past the limit Jarvis offers to put your work tabs away (yes or no); "put my work away" does it at
  any time, and "reopen my work tabs" brings them back. Only the Work profile's windows close; WhatsApp stays.
- **No cheating:** once the time is used up, loosening the limit (switching it off, more minutes, taking a profile
  off the work list, excluding a site) asks yes or no at every level (on the phone: your fingerprint), and "not now"
  doesn't hush the work reminder. A study word never turns a Work page into study.
- Overview's **Today at the PC** card and the phone's PC tab (**Today**) show the time; `python usertests/day.py` shows
  what the window in front counts as.

**Your PC and Jarvis itself**
- "why is my PC so slow?" → real checks (CPU, memory, swap, disk, disk waits, heat, power profile, failed
  services, out-of-memory kills, browser tabs, network); the worst first, with what to do. All findings: the
  **Tasks** page ("Check now"). Nothing is changed by a check.
- "what's running" / "cancel the research": background tasks (research, backups), also on the Tasks page.
- "back up my data": a copy of Jarvis's databases now (it also happens once a day; the last 7 days are kept in
  `~/.jarvis/backups/`). "Status report": how Jarvis itself is doing.

**Your files** (your home folder; hidden folders like .config and tool folders like node_modules are never looked at)
- "find my resume pdf", "find all pdfs in documents", "where are my photos from today", "find the budget file in
  downloads" → the newest matches first; then "open the second file". "Open my budget file" opens it if only one
  file fits, else asks which.
- "what did I work on today / this week" → the files you changed, by folder.
- "what's taking up space (in downloads)" → the biggest folders and how full the disk is.
- "find duplicate files (in downloads)" → files with the same content and how much space they waste. Nothing is
  deleted.
- "organize my downloads" → loose files go into Documents/, Images/, Videos/, Audio/, Archives/, Installers/ inside
  Downloads. It asks first, at every level; unfinished downloads, files from the last 2 minutes,
  folders and unknown types stay; nothing is deleted or overwritten; "undo" puts every file back.
- "move the second file to the trash", "move my resume to documents", "rename the budget file to budget 2026",
  "make a folder called Semester 5", "convert my report to pdf", "summarize the lab plan" (Claude does these; the
  file is chosen like "open"). Trash is the desktop's Trash, never deleted for good; nothing is overwritten (a
  taken name gets " (2)"); every change asks at safety level "ask" (trash also at "task"); "undo" puts it back.
  Convert uses LibreOffice (documents), ImageMagick (pictures) or ffmpeg (sound and video), and makes a copy.

**System admin** (Jarvis never types your password: anything that needs root opens a terminal where you type it)
- "check for updates" / "is my system up to date" → how many updates wait (pacman and the AUR) and if the kernel is
  one; "update my system" → opens Omarchy's updater in a terminal *(asks)*.
- "is htop installed", "install htop" *(asks; a terminal opens)*; Claude can also count packages or remove one.
- "docker status" / "what containers are running"; Claude can start or stop one *(stopping asks)*.
- "git status", "which projects have uncommitted changes", "did I push my parser project".
- "run a security check" → firewall, ports open to your network, SSH server, failed logins, waiting updates, disk
  encryption, screen lock, Jarvis's own key file; the worst first. Nothing is changed.

**Notes and your phone**
- "search my notes for eigenvalues" / "what do my notes say about the exam" → your .md / .txt / .org notes in
  Documents and ~/Notes (code projects are skipped; set `notes.folder` to choose a folder); then "open the first
  file".
- "send buy milk to my phone" → a notification through the ntfy app. Once: install ntfy on the phone, subscribe to a
  topic name only you know, and put that name in Settings → keys → "ntfy topic".

**Phone access** (v1.28 the PC side, v1.31 the Android app)
- Off by default. Turn it on on the **Devices** page, with `python run.py phone on`, or by saying "turn on phone
  access". Jarvis then listens for paired phones only on this PC's Wi-Fi and Tailscale addresses (port 8766), never
  on the internet. For mobile data or another Wi-Fi, Tailscale must be running on the PC and the phone, signed in
  to the same account: install the Tailscale app on the phone, sign in, and keep it on (Android shows a key icon).
  Without it the phone connects only on the home Wi-Fi; Settings → Devices and `phone list` say so (F149).
- If the PC's firewall (ufw) is on, it must let phones in once; Settings → Devices and `python run.py phone list`
  show the two `sudo ufw allow …` commands when it blocks them (F146).
- Pair: Settings → Devices → "Pair a phone" (or `python run.py phone pair`), scan the QR with the app within 2 minutes,
  check that both screens show the same 6 digits, then confirm on the PC.
- From the phone you can say or type anything you would at the PC; the reply plays on the phone, the PC or both.
  Anything risky asks on the phone and needs your fingerprint (a spoken "yes" on the phone is not enough).
- "turn off phone access" stops it at once; "forget my phone" removes every paired phone; Settings → Devices removes
  one. `python run.py phone list` shows them.
- With the app closed, the phone gets short alerts through ntfy ("Jarvis needs your yes", "Reminder", "Task
  finished"): titles only, never the message itself. Needs the ntfy topic in Settings → keys.
- Install the app: plug the phone in by USB with USB debugging on, then `python usertests/phone_app.py --install`
  (or copy `mobile/build/app/outputs/flutter-apk/app-release.apk` to the phone and open it). Needs Android 11+ and a
  fingerprint set up.
- The app has four tabs at the bottom (D185), each with one job: **Home** (talk and answer: the reactor, a question
  waiting for you first, your last turn with which brain answered and how fast, and a few quick buttons), **Chat**
  (the whole conversation), **PC** (your PC now, today's work and study, coding agents, a screenshot, the clipboard)
  and **Files** (your PC's folders). The top bar says Jarvis's state and how the phone reaches the PC, with
  Settings (gear) and the inbox (bell).
- The bar at the bottom is the same on every tab: the first button picks where the reply plays (tap: phone → PC →
  both; the icon shows which), then "Ask Jarvis anything…" with its arrow (Stop while Jarvis is busy), then the
  round mic knob: hold it and talk, or tap once, talk, tap again; its ring lights up with your voice. A question
  shows as a card on Home (and the bell gets a red dot): No at once, Yes with your fingerprint. Going to the home screen while talking drops what
  you were saying (nothing runs). What an action did ("Opened Chrome", "Okay, I won't.", an error) shows for a few
  seconds in a small bubble above the bar: a green light when it worked, a red one when it didn't; tap it to hide
  it sooner. With a Bluetooth headset connected, the reply plays in the headset (the phone's own mic listens).
- **Screenshots on the phone** (v1.32): ask "send me a screenshot of workspace 2" (or "take a screenshot") from the
  phone and the picture opens full screen at once; pinch to zoom, **Save** puts it in Pictures/Jarvis, **Share**
  opens Android's share sheet. It also stays in the Chat (the last 10, until the app closes). Nothing is saved on
  the PC.
- **More on the phone** (v1.32, D179):
  - **PC unreachable:** a banner under the top bar on every page says since when, with **Try again** (and the
    Tailscale hint away from home). Nothing you say meanwhile is kept for later.
  - **Home:** the first four quick buttons, and **More** for all of them (the list is `phone.quick_buttons` on the
    PC).
  - **PC tab:** your PC's battery, CPU, memory, running tasks and music; **Today** (work against your limit, with a
    bar, and study); the coding agents while one runs; **Send me a screenshot**; the two clipboard buttons.
    Refreshed every 30 s while the tab is open.
  - **Files tab:** pick Documents, Downloads, Pictures or Desktop; tap a folder to go in,
    **Up** (or Back) to go back; tap a file to download it into the phone's **Download/Jarvis** (a broken download continues),
    then **Open** or **Share**; hold a file to move it to the PC's trash (Jarvis asks first); **Send to PC** puts a
    phone file in the PC's Downloads/From phone.
  - **Clipboard:** "Send clipboard to PC" and "Get PC clipboard" on the PC tab; or say "send my
    clipboard to my phone". Getting the PC's clipboard always needs your fingerprint from the phone (it may hold a
    password). Text only.
  - **Share to Jarvis:** in any app, Share → **Jarvis**. For a link or text: Summarise, Open on PC, Save as note, or
    type what to do. For photos and files: **Send to PC**, and optionally what to do with them.
  - **Widget and tile:** add the "Talk to Jarvis" widget (hold the home screen → Widgets → Jarvis) or the **Jarvis**
    tile (edit the quick-settings panel). One tap opens Jarvis already listening; tap the talk bar to send.
  - **Clipboard from your PC, automatically** (D180): Settings → This phone → **Copy from my PC automatically**
    (your fingerprint). Then whatever you copy on the PC lands on the phone's clipboard, even with the app closed or
    after the phone restarts; a quiet "Jarvis · Copying from your PC" notification shows it runs. Copies from a
    password manager, or made while a password, bank or sign-in window is in front, are skipped. On a Xiaomi also
    turn on **Autostart** for Jarvis and set its **battery saver to "No restrictions"** (Settings → Apps → Jarvis).
    Turn it off the same way (no fingerprint needed). Phone to PC stays the button (Android lets no app read the
    clipboard in the background).
  - **Inbox:** the bell. A number on it counts what happened while the app was closed (reminders, finished tasks,
    questions, a new phone pairing; titles only); tap it to see them and any question waiting.
- **Settings on the phone** (v1.32 part 1, regrouped in D184): the gear in the top bar.
  Four headings: **Jarvis** (Voice; Hearing, with the names Jarvis must hear right; Hands-free, with hand gestures;
  Brain), **Your day** (Work and study; Speaking up; Routines: briefing, wrap-up, study reminder), **Your PC**
  (WhatsApp; Safety and privacy, with the screen-picture choices; Desktop character) and **This phone** (light or
  dark, clipboard, the PC, Forget this PC; Advanced: every other setting, with a help line). A change is saved at
  once; a change made on the PC shows on the phone at once. The
  safety level, WhatsApp group modes, watching and limits ask for your fingerprint first (the PC refuses them
  without it). API keys and phone access are changed at the PC only.
- The app looks like the web UI and takes your desktop character's colours (change the character on the PC and the
  phone follows). Light or dark follows the phone; to pin one: Settings → This phone → Look. The Chat tab shows
  your recent conversation, spoken turns marked "spoken": swipe left and right between the tabs, Back on any tab
  returns to Home (in Files, it goes up a folder first), pull Chat down at the
  top to reload it, hold a message to copy it, and "Latest" jumps back to the newest. What you type shows at once;
  the phone buzzes briefly when your request is done and more strongly when it failed.
- Feels slow on the phone? With it plugged in by USB and the app open: `python usertests/phone_frames.py
  --seconds 30` while you use it shows how evenly it draws and its CPU use.
- Check it without the app: `python usertests/phone.py --pair`, then `python usertests/phone.py --risky`.

**One inbox** (v1.26 part 4; it only reads, and never opens an app)
- "who messaged me" / "any new messages" / "did anyone message me" → one line: WhatsApp's unread chats (when
  WhatsApp is already open), Gmail's unread count (from an open Gmail tab), and who wrote on Telegram, Slack,
  Discord, Signal, Teams … in the last 6 hours (from their desktop notifications while Jarvis runs: only the app and
  the sender are kept, never the message).

**Study** (v1.26 part 4)
- "my DBMS exam is on 3 December" / "add a deadline physics lab report on Friday" → saved (it is a dated memory, so
  the morning briefing mentions it), and Jarvis reminds you the day before at 6 PM (`study.remind_hour`).
- "what's due this week" / "what's due this month" / "my deadlines"; "remove the deadline for DBMS exam".
- "quiz me on this pdf" (the PDF or document open in front) or "quiz me on my operating systems notes" → Jarvis asks
  one question at a time, checks your answer and keeps score; say "stop" to end. Text, Markdown, PDF, Word and
  OpenDocument files.

**Local model** (v1.26 part 4; LM Studio)
- "which local model is loaded", "load qwen model" / "switch the local model to gemma" (the other model is unloaded
  first), "unload the local model", "how fast is my local model". This only manages LM Studio: no local model
  answers as Jarvis's brain (D181).

**Coding agents** (v1.34; Claude Code and Codex in herdr, and Claude Code in any terminal; what is built and what
is still open: [coding-agents.md](planning/coding-agents.md))
- "what are my agents doing", "what's Claude Code doing", "is Codex done": each agent and its state (working,
  waiting for you, ready, finished).
- "what did Claude Code say", "read me what the agent in site said": its last answer. A long one is on the Chat
  page; Jarvis speaks only the start. If the agent is waiting for you, Jarvis reads its question and never answers it.
- "show me Claude Code", "go to Codex on portfolio project": herdr's window comes up on that agent (opened if needed).
- "open Claude Code in Jarvis", "start a new Codex session in my portfolio site project": a new herdr tab and a new
  session (one task = one session). With a task in one sentence ("have Claude Code add dark mode to my site"),
  Claude works out the project. Projects are looked for in `agents.roots` (`~/Documents`, `~/Projects`).
- "tell Claude Code to use blue instead", "tell it to add tests", "ask Codex what the error means": a prompt.
  **At safety level free** the words are shown for 3 seconds (say "stop" to cancel); **at task or ask** Jarvis
  reads them back and sends them on your yes.
- Jarvis says when the agent is done ("Claude Code in site finished: …") or reads you its question. It never
  answers an agent's own questions, including "Do you trust this folder?".
- "stop Claude Code" (it keeps the session), "close that job" (only jobs Jarvis started).
- "connect me to Claude Code": everything you say goes to it until "back to Jarvis".
- Say "Claude Code" or "Codex" (or "the agent"): plain "Claude" means the Claude Desktop app.
- Requests about agents that need thinking go to the **coding desk**: Claude in a conversation of its own, which
  only manages agents. Jarvis's everyday conversation never fills up with code talk.
- When Claude Code waits for your permission, Jarvis says what it wants to run ("It wants to run Bash: npm install")
  and leaves the answer to you.
- **Agents page** in the web UI (tab "Agents") and an **Agents card** on the phone's Home: each agent, its state,
  and what it said last.

**Dry run** (a preview of what Jarvis would do)
- "dry run on" (or "preview mode", "just tell me what you would do"): from now on Jarvis only says what each request
  would do and whether it would ask, and changes nothing (looking things up still works). "dry run off" to act
  again. Every start of Jarvis is a normal one.

**Hand gestures** (v1.27, off unless you turn them on; once: `python setup.py --gesture`)
- "turn on hand gestures" → the camera (its light shows it, and a notification says so) follows your hand: point to
  move the pointer, pinch to click, pinch with the middle finger for a right click, two fingers up or down to
  scroll, make a fist to pause. "gestures off" turns them and the camera off. The companion panel has a
  "Gestures" button and says "camera on" while it is; the web UI has a hand button on its left rail (lit while
  the camera is on). With several monitors the hand reaches all of them.
- While Jarvis is asking you something, or while you share your screen, the hand moves nothing.
- The pointer follows your palm (not the fingertip) and glides at your screen's refresh rate, so it stays still
  when your hand is still and doesn't jump when you pinch. Calmer or snappier: `spring_hz` in `[gesture]` (18;
  lower = silkier). Trackpad style: `pointer_mode = "relative"` (make a fist to lift, like picking up a mouse).
  Kayra's original motion: `motion = "kayra"`.
- Check it: `python usertests/gesture.py` (what is installed), `--live 15` (camera on for 15 s, pointer not moved).

**Screen sharing** (in the call open in Chrome: Meet, Zoom web, Teams, Discord)
- "share my screen", "share my second screen", "share my screen with sound", "share my whole screen instead",
  "stop sharing" / "turn off screen share", "am I sharing?" *(sharing always asks, and names private apps that
  would be visible)*
- For now only your entire screen can be shared: asking for a window or a tab gets "For now I can only share your
  entire screen".
- Once: `python run.py share setup` (or say "set up screen sharing") so Jarvis answers the screen picker itself.
  Chrome's own "Choose what to share" box is read on your computer (no picture leaves it) and its Share button
  pressed; if Jarvis can't, it tells you to click Share. "Stop everything" ends a share attempt.
  `python run.py share trace` shows what happened in the last attempt.

**Hindi and Hinglish** (instant): "WhatsApp kholo", "Chrome band karo", "awaaz badhao / kam karo",
"gaana band karo", "workspace teen pe jao", "workspace 5 pe jao aur wahan WhatsApp open karo".
Two commands in one sentence ("switch to workspace 5 and open WhatsApp") run in order.

**How Jarvis sounds**
- "speak faster", "speak slower", "normal speed", "use a female voice", "use a male voice", "voice F2"

**Dictation**
- "start dictation" → everything you say is typed where your cursor is. Say "comma", "full stop",
  "question mark", "new line", "new paragraph". "stop dictation" ends it.

**Anything else** (questions, chat, "move all my browser windows to workspace 3", "what's 15% of 2400"):
Claude answers and acts through the same tools and safety gate.

**Hard thinking**: start with "think step by step", "solve this", "work it out" → Sonnet answers
(see [section 7](#7-the-brains)).

---

## 5. Words that control Jarvis itself

| Say | Does |
|---|---|
| "stop", "cancel", "never mind", "wait" | stop speaking / the current request (answers "no" to an open question) |
| "stop everything" | panic: drop every question, stop speech and Claude, release the mouse |
| "say that again", "repeat" | repeat the last answer |
| "yes", "go ahead", "do it" / "no", "don't" | answer Jarvis's question |
| "undo", "put it back" | undo the last change (last 10, within 5 minutes) |
| "text only" / "voice on" | answers on screen only / spoken again |
| "go to sleep", "standby" / "wake up" | quiet mode (timers only notify) / back |
| "set safety to ask / task / free" | change the safety level (free asks first) |
| "are you there", "what can you do", "status" | check Jarvis, list its skills, say its settings |
| "no, I said …" | correct a misheard name |
| "why did you do that?" | explain the last request |
| "that was wrong" | note a mistake, block that shortcut, tell Claude, offer undo |
| "start dictation" / "stop dictation" | type what you say |
| "hands free" / "push to talk" | hands-free on / off |
| "shut yourself down" | stop Jarvis (asks first). "shut down the computer" is the PC. |
| "restart yourself" / "apply the update" | restart Jarvis so it uses new code (asks first; back in a few seconds) |

---

## 6. Safety: questions, undo, levels

Every action goes through **one safety gate**, whoever suggested it (a rule, a learned shortcut, Claude).

**Safety levels** (Settings → Safety, "set safety to …", or `python run.py ctl level task`):
- **ask**: every change asks first. Questions about your PC, switching windows or workspaces, volume and
  brightness never ask.
- **task** *(default)*: ordinary changes just happen. Closing an app or window, sleep and Wi-Fi off ask.
- **free**: nothing asks yes or no (D174). Closing apps and windows, sleep, Wi-Fi off, shut down / restart, a
  screen share, closing a terminal or a workspace, unknown shell commands, sending or deleting messages and
  clicking Send / Delete / Post are **said first** ("Closing VS Code. Say stop to cancel.", or the message read
  back) and happen after 3 seconds unless you say stop or press Super+Z. **From the phone** there is no
  countdown and no question: the fingerprint prompt opens by itself, and a touch does it. Switching to free asks
  first; the level you choose (free too) **stays after a restart**.

**Always asks, at every level (free too):** deleting or moving your files (trash, organize, move), and clicking
something that spends money (Pay, Buy, Order, Checkout …). Also asked, as their own settings: sending a picture of
your screen to Claude, and "Did you say …?" when Jarvis wasn't sure it heard you. A voice Jarvis doesn't recognise
always needs a key press.
**Never done:** deleting system files, killing processes, sudo, buying, closing a terminal running Claude Code.
(The Claude desktop app closes like any app when you ask: "close claude".)

**WhatsApp in auto mode:** groups set to *auto* are watched as messages arrive (Settings → WhatsApp; the
chat list is only looked at, never scrolled). About a minute after a group goes quiet, Jarvis replies by
itself to what it can answer from your facts and the chat (within the auto limits), and tells you what it
sent. A question it can't answer ("what time is the meeting?") is asked to you: say the answer, it is read
back and sent, and Jarvis offers to remember it for next time. If you are in standby or a call, it waits and
says "While you were away, on WhatsApp: …" afterwards. Jarvis learns your WhatsApp name from your account,
so a tag for you is said as "<your name>, Asha tagged you in Graphics Team: …". Ask "what did you reply today?"
for the day's list (what went by itself, what you approved).

**Answering a question:** say yes/no, click Yes/No in the character's bubble, the bar panel or the web page, press **Super+Y** (yes),
or `python run.py ctl yes` / `ctl no`. A question lasts 5 minutes and approves exactly what was asked.

**Undo:** "undo" reverses the last change (volume, brightness, window moves, settings, Wi-Fi …).
If the last thing can't be undone (a closed window, a typed text), Jarvis says so rather than undoing
something older.

**Everything is logged:** Settings → Safety → Audit log (what, who asked, decision, reason; never the
contents of what was typed).

---

## 7. The brains

Jarvis picks the fastest one that can answer:

1. **Control words and instant rules**: under 1 ms (sections 4 and 5).
2. **Learned shortcuts**: sentences Claude answered the same way 3 times (Memory page).
3. **Claude Haiku**: everything else, through your `claude` login. ~1 s to the first words.
4. **Claude Sonnet**: hard requests ("think step by step", "solve this") or when Haiku hands it over. Turn it
   off in Settings → Brain → Sonnet (or `python run.py ctl set brain.sonnet false`): Haiku then does
   everything, the screen agent included.
   Jarvis says "Let me think about that.", speaks a short answer, and puts the full worked answer on
   the **Chat page** (also saved in `~/.jarvis/data/answers/`).
   - For a hard question **about your screen** ("solve the question on my screen") it asks *"Send a
     picture of … to Claude?"*: only your yes sends it (Settings → *Picture of your window*: ask /
     always / never).
In v1 **only Claude answers** (D181, 2026-11-26). If Claude can't answer (usage limit, no internet), Jarvis
says why; rules and shortcuts keep working. **Groq** is built as a backup but paused: to turn it on later,
`python run.py ctl set brain.groq true` (and add a free key in Settings → API keys). The local model is no
longer a brain. Settings → *Who can answer now* shows which are ready.

Ask **"why did you do that?"** any time to hear which brain answered and why.

---

## 8. Hands-free mode

> **Paused for now (D176, 2026-11-25).** Asking for hands-free says it is paused; use Super+Z or the phone's talk
> button. The rest of this section describes how it works when it is back.

**Turn on:** say "hands free" (or Settings → *How you start talking*, the ear button on the web UI's
left rail, or `python run.py ctl handsfree on`). **Turn off:** "push to talk".

**Using it:**
- "Jarvis, what time is it?" / "Hey Jarvis, open Chrome": one breath is fine.
- Stop talking and it answers (0.7 s of silence ends the command; nothing said for 4 s closes quietly).
- **Follow-up:** for 6 s after an answer, just keep talking: no "Jarvis" needed (a countdown ring shows around the character's chest light).
- **Interrupt:** while Jarvis talks, say "stop" or "Jarvis".
- Super+Z still works as usual.

**Privacy:** the mic stays open while hands-free is on (the character's left ear glows). The wake word is
detected **on your laptop**; audio goes to the speech service only after "Jarvis".

**Speakers vs headphones:** with buds/headphones nothing changes. On the **laptop speakers**, Jarvis
turns on PipeWire echo cancelling while hands-free is on (so it doesn't hear itself or your music) and
puts your audio devices back when you turn it off, quit, or after a crash. A Bluetooth headset's mic is
never used (it would drop to call quality): switch to the laptop mic.

**Your voice only:** run **`python run.py enrol`** once (read 6 sentences; only a voice signature is
kept, never audio). Then in hands-free:
- your voice → normal;
- a voice it doesn't recognise (someone else, a video, or yours on a bad day) → answered; a change on the PC
  waits for **Super+Y** or a click on **Yes** ("I didn't recognise your voice … Press Super Y or click Yes"),
  because a spoken yes from that voice doesn't count. WhatsApp messages are never sent for it. The character
  shrugs and says "Voice not recognised".
- `python run.py enrol --test` shows your scores. Enrol with the same microphone (and noise filter) you use
  for hands-free; the command prints which one it records from.

**"Yes" while music or a video plays:** a spoken "yes" to a risky question (Wi-Fi off, shut down …) is
refused, because the video could have said it. Press **Super+Y** or click **Yes**.

---

## 9. Teaching Jarvis

- **Things to remember:** "remember that my roll number is 21CS042", "remember my exam is on Friday",
  "remember I like the male voice". A newer fact about the same thing replaces the old one (if it's only
  similar, Jarvis asks first). "What do you remember (about my exam)?", "forget what I said about my roll
  number". Dated things stop being used after their day. All of it is on the Memory page (add, edit, delete);
  only the few lines that fit a request go to Claude with it. Turn it off with `memory.enabled = false`.
- **Names:** "no, I said …", the *Fix* button in Chat, or your name list in Settings.
- **Shortcuts:** happen by themselves (3 identical Claude answers). Remove any on the Memory page.
- **Mistakes:** "that was wrong", or the *Wrong* button on the History page.
- **Your style:** write instructions in `~/.jarvis/config/instructions.md` ("call me Alex",
  "answer in one sentence"). Safety rules can't be changed this way.
- **Check after updates:** `python run.py replay 20` shows if recent requests would now be handled
  differently (nothing is run).

---

## 10. The web UI, the character and the bar panel

**Web UI**: `python run.py ui`, **Super+Shift+J**, "Jarvis" in the app launcher, or right-click the bar icon. It
opens in its own Chrome window (no tabs) at `http://jarvis.localhost:8765`, already logged in. Five groups in the
tab bar at the bottom (D186); a group with several pages has a small switch at the top of the page.

| Group | Pages | Use it for |
|---|---|---|
| Overview | Overview | Jarvis's state, last exchange, today's numbers and work time, open questions and latest actions |
| Talk | Chat · History · Speed | Type to Jarvis, fix misheard words; search everything you asked (*Ask again*, *Wrong*, export); the speed of every turn and who answered (export CSV) |
| Work | Agents · Research · Browser · Tasks | Coding agents; research reports; Chrome profiles; background tasks and diagnostics |
| Memory | Memory | What Jarvis remembers, learned shortcuts, corrected names |
| Settings | Voice · Hearing · Brain · Day · WhatsApp · Safety · Devices · You & keys | Everything you set; **Safety** (level, waiting questions, undo, audit log, screen pictures) and **Devices** (your phone) are tabs here now |

The left rail has quick buttons: talk, stop, text-only, undo, standby, hands-free, type.

The top bar shows what Jarvis is doing (Ready, Listening …) and the safety level. Its moon/sun button switches
between the light and dark look (Settings → You & keys also has *System*, which follows your computer). On a
narrow window the bottom tabs show icons only. Long lists show a page or two at a time: use `‹ 01 02 ›` under
the list, and the chips above it (*Read 4*, *Auto 3* …) to filter. Settings is split into sections (tabs at its top).
The arc reactor in the top bar and on Overview is Jarvis: its coils light up with your voice while it listens
(green), its rings spin fast while it thinks (blue), its core glows cyan when ready and swells while it speaks,
and it blinks coral when it has a question for you.

**Colours follow your character.** Jarvis, the Owl, the Panda and the Penguin each have their own colours, in
light and dark. Pick a character in the bar panel, or in the web UI's Settings → You & keys (four tiles), and the web page changes with it. To keep one set of colours
whatever the character, choose it in Settings → You & keys → Colours. You never need to refresh: data updates live, and after an
update the page reloads itself within a few seconds (not while you are typing).

**The character** (bottom-right; drag it to any corner: the place is remembered. Its size is Small, Medium or Large: pick it in the web UI's Settings → You & keys → Desktop character, or on the bar panel's Character page; it changes at once).
It shows what Jarvis is doing: listening (rings from its chest light), thinking (the ring spins; violet
with sparks when Sonnet thinks it through), working (types on a hologram keyboard, or holds a pointer),
dictating (writes on a pad), speaking (its mouth moves; shut in text-only), a question (head tilt, "?",
Yes/No in the bubble), a voice it doesn't know (a shrug), standby (dozing), error (red, dizzy). The bubble
shows your words, what it is doing and what it says. Left-click = talk (again = send; while busy = stop),
right-click = stop. It fades after 12 s of quiet and sleeps after 4 minutes. In screen shares and
recordings it is hidden (a black box) unless you turn on **Show in screen shares** (panel → Character);
on your own screen it always stays.

**Bar icon**: a tiny Jarvis (a dot while a question waits). Click = the panel; right-click = the web UI.
`omarchy-shell jarvis.assistant toggle` opens the panel from a key. Panel pages (arrows/hjkl, Enter, Esc):

| Page | What |
|---|---|
| Home | the live character (click to talk, or to start Jarvis when it's off), Yes/No, last exchange; **On** (Jarvis itself on/off), Hands-free, Text only, Standby, Fresh (a new conversation), Stop |
| (every page) | the footer: Turn on / Turn off, Restart, Web UI, Log |
| Character | Jarvis, Panda, Owl or Penguin (switches live; with "voice follows character" it also changes voice and says hello); bubble, sleep animation, calm animations, show in screen shares, fade, size, show/hide, reset place |
| Voice | the 10 voices (click = hear it), speed, quality |
| Listening | push-to-talk or hands-free (paused), enrol your voice, follow-up seconds, whose words win |
| Brain | model, effort, manner, window pictures, safety level, who can answer now, today's numbers |
| Open | the full web UI, or straight to History, Memory or Settings |

---

## 11. Settings and where your data lives

Change settings in the web UI, by voice (voice, speed, safety level), or with
`python run.py ctl set <key> <value>`; or edit `~/.jarvis/config/config.toml` (comments are kept).

| Setting | Default | Meaning |
|---|---|---|
| `voice.name` / `speed` | M1 / 1.0 | voice F1–F5 (Imogen, Maeve, Pippa, Hadley, Harper), M1–M5 (Edwin, Toby, Hugh, Miles, Preston); speed 0.8–1.25 (D178: Phonon) |
| `safety.level` | task | ask / task / free |
| `stt.keep_open_s` | 30 | seconds the cloud connection stays open after you speak, so the next answer starts at once (0 = close at once; no audio is sent while it waits) |
| `brain.enabled` | true | any AI brain at all |
| `brain.model` / `effort` / `persona` | haiku / low / jarvis | Claude's model, effort, manner (jarvis / plain) |
| `brain.providers` | claude, groq | the order brains are tried |
| `brain.groq` | false | Groq as the backup brain (paused in v1: Claude only, D181) |
| `privacy.screen_to_cloud` | ask | may Sonnet see a picture of your window: ask / always / never |
| `handsfree.follow_up_s` | 6 | follow-up window (0 = off) |
| `handsfree.verify_voice`, `voice_accept`, `voice_reject` | true, 0.55, 0.40 | your-voice check and its thresholds |
| `user.name` | your login name | how Jarvis greets you |
| `ui.port`, `ui.chrome_profile` | 8765, Default | web UI port; the Chrome profile its app window opens in |
| `companion.enabled`, `companion.character` | true, jarvis | show the desktop character; which one: jarvis, panda, owl, penguin (an old auren, veyra or orb shows Jarvis) |
| `companion.bubble`, `sleep_animation`, `calm`, `voice_follows` | true, false, false, true | the bubble; breathing while asleep (~6 % CPU); calm animations; picking a character also picks its voice |
| `companion.size` | medium | how big the character is: small, medium or large (changes at once) |
| `companion.show_in_shares` | false | screen shares and recordings see the character and bubble (off: a black box there) |
| `companion.idle_opacity`, `fade_after_s`, `sleep_after_s` | 0.45, 12, 240 | how faded it gets, and after how many quiet seconds it fades and sleeps |

**Your data** is all in **`~/.jarvis/`** (private; deleting the project folder never loses it):

| Folder | Holds |
|---|---|
| `config/` | settings, `secrets.env` (API keys, 0600), `vocab.txt` (names), `instructions.md` |
| `data/` | `turns.jsonl` (history), corrections, feedback, `learning.db` (shortcuts), timers, screenshots, Sonnet answers, `voice/owner.json` (voice signature) |
| `logs/` | `jarvis.log`, `audit.jsonl` |
| `models/` | speech, wake-word and voice-check models |

**What leaves your laptop:** your voice only while you talk (to AssemblyAI and Groq; in hands-free, only after
"Jarvis"); requests the rules can't answer (to Claude, or Groq if Claude can't); a picture of your
window only after your yes. Everything else (rules, the voice, the wake word, the voice check, OCR,
LM Studio) stays on the laptop.

---

## 12. Troubleshooting

| Problem | Try |
|---|---|
| The Jarvis bar icon is missing or old after an update | `python setup.py --desktop` (it restarts the Omarchy shell, which only reads plugin files when it starts), or `omarchy-restart-shell`. |
| Super+Z does nothing | Is Jarvis running (`systemctl --user status jarvis`)? The character is grey and asleep when it isn't: `systemctl --user restart jarvis`. Re-add keys: `python setup.py --desktop`. |
| It hears me wrong | Speak right after the key; add names to your list; "no, I said …"; check the mic: `python usertests/stt.py`. To measure in your voice: `python usertests/stt.py --record`, then `--phrases` (each turn's two results are also in `~/.jarvis/data/hearing.jsonl`). |
| "I can't answer that right now: …" | It says why (Claude not installed / switched off / limit reached). Settings → *Who can answer now*. |
| Claude usage limit | Rules and shortcuts keep working; Claude is back when the limit resets (Groq is paused in v1, D181). |
| Hands-free doesn't wake | `python usertests/handsfree.py --live 30` and watch for "HEARD jarvis"; speak closer. |
| Hands-free refuses to start | It says why: a Bluetooth headset mic (switch to the laptop mic) or missing models (`python setup.py`). |
| My commands are refused in hands-free | Your voice scored as "not you": `python run.py enrol --test`; re-enrol in your usual spot. |
| Sound devices wrong after a crash | Start Jarvis once: it puts them back. Or pick your output in the sound menu. |
| Something odd happened | "why did you do that?", the History page, the audit log (Settings → Safety), `~/.jarvis/logs/jarvis.log`. |
| General check | `python run.py doctor` |

---

## 13. Command reference

`python run.py <command>`:

| Command | Does |
|---|---|
| *(none)* | start Jarvis |
| `doctor` | check the machine |
| `ui` | open the web UI logged in (`--print-url` to just show the address) |
| `paths` | show where Jarvis keeps your data |
| `enrol` / `enrol --test` | teach Jarvis your voice / see your scores |
| `replay [last \| N \| all \| id] [--run]` | re-decide saved requests (nothing is run unless `--run`) |
| `version` | the version |
| `ctl <command>` | talk to the running Jarvis (below) |

`python run.py ctl …`: `status`, `watch`, `ask <text>`, `say <text>`, `talk [start|stop]`, `cancel`,
`yes`, `no`, `undo`, `level [ask|task|free]`, `do <kind> name=value …`, `actions`, `audit [count]`,
`set <key> <value>`, `handsfree [on|off]`, `fresh`, `today`, `ram`, `open_ui [page=…]`, `shutdown`, `help` (lists every command).

**Hand-run checks** (`python usertests/<name>.py --help`): `stt`, `tts`, `hands`, `screen`, `brain`,
`learning`, `agents`, `handsfree`, `companion`, `daemon`, `ui`, `foundation`, `actions`, `voice_loop`.
