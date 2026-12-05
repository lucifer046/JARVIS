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
| First-time setup (already done on this laptop) | `python setup.py`, then `python setup.py --desktop` (adds Jarvis's keyboard shortcuts, the bar panel and "Jarvis" in the app launcher) |
| Another laptop (v1.29) | `curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh \| bash`: system packages, mouse and keyboard control, the code in `~/.local/share/jarvis`, the `jarvis` command, then the wizard |
| The first-run wizard | `jarvis first-run` (or `python run.py first-run`): doctor, Claude signed in, the AssemblyAI and Groq keys, a mic test with what was heard, your name and names to hear right, the voice, the safety level, then Jarvis starts. Any step can be skipped; run it again any time |
| Updates (D238) | An install follows GitHub's `main`: Jarvis checks every 6 hours and asks "a Jarvis update is ready … Shall I install it?". Say "update Jarvis", "is there a Jarvis update?", "undo the Jarvis update", or use Settings → About, or `jarvis update` (`--check`, `--rollback`). It restarts itself; if the new version doesn't start, the old one comes back. This laptop (branch v1) is never updated: it is your working copy |
| Browser control (part of `python setup.py`) | Setup installs the program and links Chrome by itself. Add the Open Browser Use extension once in each Chrome profile Jarvis may control (setup opens its page when no profile has it) |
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

**Keyboard shortcuts (D218)**, all changeable in the web UI's **Settings → Shortcuts**: Super+Z talk, Super+A
stop everything, Super+Y yes, Super+Shift+J the web UI, Super+Shift+R the answer reader (press it again to close the
reader, D236). Click Change and press the
new keys (Escape cancels), or type them ("Super + Alt + R"); Off turns one off, Reset brings its first key back. A
shortcut needs Super, Ctrl or Alt, and one that Omarchy or another Jarvis shortcut already uses is refused, with what
uses it. The new key works at once. (Once after updating: `python setup.py --desktop`, so Hyprland reads them.)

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
- "turn on no lock", "no lock off": **No-lock mode** (D188), for when you are away and want Jarvis to keep working.
  While it is on, your screensaver still runs, but the PC never locks by itself and never sleeps (closing the lid
  does nothing). Jarvis closes the screensaver whenever it needs the screen (a screenshot, switching windows,
  typing, clicking). It turns itself off after `no_lock.hours` (4 by default) and tells you. "Lock the screen" still
  locks, and then Jarvis can't do anything until you unlock it yourself. It needs one line in your idle plugin
  (`~/.config/omarchy/plugins/alex.idle/Service.qml`, `jarvisNoLockGuard`); `python usertests/no_lock.py` checks it.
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
  or "end the meet (for me)" *(asks; you only leave)*, "end the call for everyone" *(asks; only works when you are the host)*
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
- When Jarvis starts (you log in), or you switch "Watch my groups" on, it opens WhatsApp out of sight on the first
  empty workspace from 5, so the assistant can work without WhatsApp on your main screens. With "Watch my groups"
  off it never opens WhatsApp by itself. An open WhatsApp is left where it is. Turn it off with
  the setting `whatsapp.open_at_start`; `whatsapp.start_workspace_from` picks the first workspace it may use.
- With "Watch my groups" on, Jarvis checks every few minutes but speaks up at once only when someone tags you (or
  replies to you) with something only you can answer. Everything else comes as one round-up at most once an hour
  ("WhatsApp: 5 new messages in 2 groups …"); an hour of only chatter is not said at all. "Check my WhatsApp" any
  time tells you everything, including what was waiting for the round-up.
- After reading or sending, Jarvis closes the chat it opened, so a new message there isn't marked read until you
  (or Jarvis) open it. A chat you already had open stays open.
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
  During a call it keeps quiet and tells you afterwards, with which call, when, and which chats wrote: "While you
  were in the call on Meet, 13:17 to 14:40: 8 messages came in on WhatsApp (3 from …)". A call is a real one
  (D219): Meet, Zoom, Teams or Discord open in Chrome, or a call app on the mic. Dictating to the Claude app, or a
  tab that just keeps the mic open, is not a call.

**Work limit** (v1.35; work = your **Work** Chrome profile, WhatsApp never counts)
- "turn on the work limit" (or Settings → Day, or the phone's Work and study) → once 3 hours of work are done today
  (`worktime.limit_minutes`), Jarvis says "Sir, your work time is up. Now you have to study." and again every
  10 minutes while a Work window is in front. Fifteen minutes before, a heads-up. The limit starts again at midnight.
- "how long have I worked today?", "how much did I study today?" (the **Study** profiles count as study, and so
  does a page in any other profile whose title has a study word: "lecture", "live session", "tutorial", "course",
  "lesson", "NPTEL"; change the words in Settings → Day or the phone's Work and study). A lecture **playing** behind
  another window counts too (F201: watching one together over Meet keeps the call in front): its title or its
  YouTube channel must have a study word, so add the channel's name ("WEB II") to the study words. Once a lecture
  has played during a call, the call stays study while it goes on, even with the lecture paused or a friend
  sharing (F253).
- "how much did I study this week?", "show me my weekly record" → each of the last 7 days, newest first, then the
  total; "how long did I work yesterday?", "how much did I study on Monday?" → that one day (D205). The same 7 days
  are listed under **Your day** on the web Overview and under Today on the phone's **PC** tab.
- "give me twenty more minutes" (twice a day). "Turn off the work limit for today", "set my work limit to 4 hours".
- Half an hour past the limit Jarvis offers to put your work tabs away (yes or no); "put my work away" does it at
  any time, and "reopen my work tabs" brings them back. Only the Work profile's windows close; WhatsApp stays.
- **No cheating:** once the time is used up, loosening the limit (switching it off, more minutes, taking a profile
  off the work list, excluding a site) asks yes or no at every level (on the phone: your fingerprint), and "not now"
  doesn't hush the work reminder. A study word never turns a Work page into study.
- Overview's **Your day** card and the phone's PC tab (**Today**) show the time; `python usertests/day.py` shows
  what the window in front counts as.

**Focus and study mode** (v1.36, v1.37)
- "focus for 45 minutes", "stop focus", "how long is left on my focus" → Jarvis holds everything but urgent things
  (a timer, a coding agent waiting for you, a battery about to die, a message with an urgent word, someone tagging
  you on WhatsApp with something only you can answer) and the notification banners go off; at the end it says what
  it held. WhatsApp's hourly round-up waits too. It never stops you doing anything.
- **The study push** (D200): when today's study is behind your goal (2 hours by 22:00), Jarvis offers a focus
  session, firmer each time. "Not now" only waits for the next one. **"No study today"** (or "I'm not studying
  today", "don't remind me about study today") quiets it, and the end-of-day line, until midnight (F321).
- "study mode for 2 hours" (or "start study mode", "study mode until 6") → focus, plus Jarvis keeps you on study:
  something that isn't study in front for 2 minutes gets a warning, again at 5 and 8 minutes (the last one says
  when), and at 10 minutes it is **put away** and your study window comes back. A browser tab is saved and emptied
  ("reopen my study tabs" brings it back); any other app is hidden and comes back when the session ends; WhatsApp
  is only warned about. Study = your Study profiles, lectures, PDFs and notes, Obsidian, Anki, Xournal++. A call,
  Jarvis's windows and time away never count; two minutes back on study start the count again.
- You stay in control: "stop study mode" ends it at once; "give me a 10 minute break" (or "I need a break") pauses
  it; "this is for study" (or "this is a lecture") while something is in front counts it as study for the
  session, and for a lecture video playing it remembers the course ("DL Gen AI") as a study word for good, so the
  next week's video counts too ("undo that" forgets it); the first warning names the video and says this;
  "am I in study mode".
  The times are in Settings (`study_mode.*`). `python usertests/study_mode.py --watch 20` shows what it would do,
  changing nothing.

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
- "what's listening on port 5173?" / "which ports are open" → the program, its folder and whether other computers
  can reach it ("Port 5173: node vite in ~/Documents/Jarvis/ui/web, open to your network"). After Jarvis tells you
  something new is listening, "what's on that port?" works too: it remembers its own alerts for 12 hours.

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
- Pair: the bar panel's **Phone** page → "Pair a phone", or the web UI's Settings → Devices (or `python run.py phone pair`), scan the QR with the app within 2 minutes,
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
- The app (redesigned 2026-11-30, D207) has one dark bar at the bottom: **Home** and **Chat**, the round **talk knob**
  in the middle, then **PC** and **Files**. Hold the knob and talk, or tap once, talk, tap again; its ring lights up
  with your voice. You type on the **Chat** page (its box is at the bottom of the chat; tap the Chat tab again to
  open the keyboard). The top bar says Jarvis's state with a small green light, then three buttons: the
  **light/dark switch** (a moon in light, a sun in dark; hold it to follow the phone again), **Settings** (gear) and
  the **inbox** (bell). Where the reply plays (this phone, the PC, both) is in Settings → This phone.
- A question shows on Home as a warm card, "Jarvis needs your yes", with **No** and **Yes** (Yes with your
  fingerprint); the bell gets a red dot. Going to the home screen while talking drops what
  you were saying (nothing runs). What an action did ("Opened Chrome", "Okay, I won't.", an error) shows for a few
  seconds in a small bubble near the bottom: a green light when it worked, a red one when it didn't; tap it to hide
  it sooner. With a Bluetooth headset connected, the reply plays in the headset (the phone's own mic listens).
- **Screenshots on the phone** (v1.32): ask "send me a screenshot of workspace 2" (or "take a screenshot") from the
  phone and the picture opens full screen at once; pinch to zoom, **Save** puts it in Pictures/Jarvis, **Share**
  opens Android's share sheet. It also stays in the Chat (the last 10, until the app closes). Nothing is saved on
  the PC.
- **More on the phone** (v1.32, D179):
  - **PC unreachable:** a banner under the top bar on every page says since when, with **Try again** (and the
    Tailscale hint away from home). Nothing you say meanwhile is kept for later.
  - **Home:** the greeting with the date and what is running ("Study mode until 01:51"), the reactor, your last
    turn (your words small, Jarvis's answer large), then a **remote** of five round keys: **Play/Pause**, **Mute**
    and **Mute mic** (each says what a tap will do and is lit while playing or muted, D190), the first of your quick
    buttons (`phone.quick_buttons` on the PC), and **More**. More opens the keypad: every quick button under
    **Media**, **PC** and **Ask**, and **No-lock** (D188: keeps the PC from locking or sleeping while you are away;
    lit while on, with when it turns itself off).
  - **PC tab:** **Your PC**: the battery drawn as a battery (with a bolt while charging), CPU, memory, heat and
    background tasks as meters, and what is playing as a small player (previous, play/pause, next). **Your day**:
    **Today** (work, study and other time, and the work limit as one bar) or **Week** (a column a day; tap a day to
    read it). The coding agents while one runs. **Screen and power**: your last screenshot (tap to open it), **New**
    for a fresh one, and **Lock**, **Sleep** and **No-lock**. Refreshed every 30 s while the tab is open.
  - **Files tab:** one switch for Documents, Downloads, Pictures or Desktop, and the round key beside it sends a
    phone file to the PC's Downloads/From phone. The path bar under it shows where you are (tap a part, or the
    back arrow or the phone's Back, to go up). Each file has a coloured tile for its kind (folders, documents, code,
    PDFs, pictures), its date in words ("Today", "Yesterday", "27 Nov") and its size. Tap a file to download it
    into the phone's **Download/Jarvis** (a broken download continues), then **Open** or **Share**; hold a file to
    move it to the PC's trash (Jarvis asks first).
  - **Share to Jarvis:** in any app, Share → **Jarvis**. For a link or text: Summarise, Open on PC, Save as note, or
    type what to do. For photos and files: **Send to PC**, and optionally what to do with them.
  - **Widget and tile:** add the "Talk to Jarvis" widget (hold the home screen → Widgets → Jarvis) or the **Jarvis**
    tile (edit the quick-settings panel). One tap opens Jarvis already listening; tap the talk bar to send.
  - **No clipboard sharing** (removed 2026-11-27, D192): the app no longer copies between the phone and the PC and
    runs nothing in the background; use your other device-connection app for that.
  - **Inbox:** the bell. A number on it counts what happened while the app was closed. Tap it: a question still
    waiting is on top, answerable there; the rest is grouped by day, and things of the same kind on the same day fold
    into one line with how many and when ("Jarvis needs your yes · 13:00 – 17:45 · 4×"; tap to see each). A question
    says what Jarvis asked ("Close 3 windows?", D207); reminders and tasks stay titles only.
- **Settings on the phone** (v1.32 part 1, regrouped in D184): the gear in the top bar.
  Four headings: **Jarvis** (Voice; Hearing, with the names Jarvis must hear right; Hands-free, with hand gestures;
  Brain), **Your day** (Work and study; Speaking up; Routines: briefing, wrap-up, study reminder), **Your PC**
  (WhatsApp; Safety and privacy, with the screen-picture choices; Desktop character) and **This phone** (light or
  dark, where replies play, the PC, Forget this PC; Advanced: every other setting, with a help line). A change is saved at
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

**Coding agents** (v1.34; Claude Code and Codex, each in its own terminal window (D195); what is built and what
is still open: [coding-agents.md](planning/coding-agents.md))
- "what are my agents doing", "what's Claude Code doing", "is Codex done": each agent and its state (working,
  waiting for you, ready, finished).
- "what did Claude Code say", "read me what the agent in site said": its last answer. A long one is on the Chat
  page; Jarvis speaks only the start. If the agent is waiting for you, Jarvis reads its question and its numbered
  choices; say "option 2" or "yes, trust it" and Jarvis picks that one for you (D194). It never picks by itself.
- "show me Claude Code", "go to Codex on portfolio project": the terminal window it runs in comes up.
- "open Claude Code in Jarvis", "start a new Codex session in my portfolio site project": a new terminal window (your
  default terminal, as Super+Return opens) with a new session (one task = one session). The task goes in with the
  command, exactly as if you typed `claude "your task"` yourself. With a task in one sentence ("have Claude Code add dark mode to my site"),
  Claude works out the project. Projects are looked for in `agents.roots` (`~/Documents`, `~/Projects`); a project
  elsewhere needs its full path. "open Claude Code" with no project, or "on workspace 2" alone, opens it in your
  home folder (`agents.home`), for jobs like "open Claude Code and ask it to check my system's logs for why
  Antigravity crashes".
- "tell Claude Code to use blue instead", "tell it to add tests", "ask Codex what the error means": a prompt.
  **At safety level free** the words are shown for 3 seconds (say "stop" to cancel); **at task or ask** Jarvis
  reads them back and sends them on your yes.
- A job Jarvis starts doesn't stop at Claude Code's "Do you trust this folder?": Jarvis says yes for it (the
  read-back says "…, saying yes to its 'trust this folder?'" first, so "stop" still cancels), and the task starts
  at once (D196). Your home folder is trusted one session at a time, so this happens there every time.
- Jarvis says when the agent is done ("Claude Code in site finished: …") or reads you its question with its
  choices. You answer ("option 2", "pick the second one", "yes, trust it");
  your pick is shown for 3 seconds (say "stop" to cancel) and then pressed in the agent's window, which comes to
  the front for it (so does a follow-up prompt or "stop"). Jarvis never chooses for you, and never types into an
  agent inside tmux or herdr. Codex's own questions are answered in its window.
- "open Claude Code on workspace 2" or "… in an empty workspace": the agent's window goes there, and you with it.
- "ask the agent to check this issue" sends the issue you described just before, not only the words "this issue".
- "stop Claude Code" (it keeps the session), "close that job" (only jobs Jarvis started).
- "connect me to Claude Code": everything you say goes to it until "back to Jarvis".
- Say "Claude Code", "Codex" or "Antigravity" (also "anti-gravity", "agy"; D197) or "the agent": plain "Claude"
  means the Claude Desktop app. "Open Antigravity" starts Antigravity's CLI in a terminal; "open Antigravity IDE"
  opens the app.
- **Claude Desktop** (part 4, D191): "what's in Claude Desktop", "what did the Claude app say": Jarvis brings its
  window up for a moment, reads the open chat from the screen and gives your window back (a long text on the Chat
  page, the start spoken). "ask Claude Desktop to …", "type … into Claude Desktop": your words are shown or read
  back like any prompt, then typed into its message box and sent; its window stays in front. Jarvis refuses while
  your whole screen is shared (your chats would be on the call), and never adds to a draft already in the box.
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

**Questions** (an assignment or quiz question, a concept, "think step by step", "solve this", the question on your
screen): the model you chose for questions answers, Sonnet unless you change it (see [section 7](#7-the-brains)).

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
4. **Questions**: assignment, quiz and exam questions, concepts to explain, "think step by step", "solve this", and
   the question on your screen go to the model you choose in Settings → Brain → **Questions** (web UI and phone):
   **Haiku or Sonnet**, effort **low, medium or high** (Sonnet and medium unless you change it; D226). Or
   `python run.py ctl set brain.question_model haiku` and `brain.question_effort high`. More effort answers later.
   Haiku hands a question it notices itself to Sonnet when Sonnet is chosen. "Sonnet for other work" on the same page
   is only the screen agent's second look and research reports.
   Jarvis says "Let me think about that.", speaks a short answer, and opens the full worked answer in the
   **answer reader** (D214, D216, D217): a window beside the hover bot (on the side with room, like its bubble)
   that stays until you close it (its X). It moves with the bot: drag the bot and the reader follows. Drag the grip
   in its bottom-right corner to resize it, as small as 260 x 180; Jarvis remembers the size for next time. You
   hear the short answer first (for a multiple-choice question, which option is right). It is formatted like a chat app's answer, with headings, numbered steps, tables, code
   and real formulas (fractions, sums, integrals); scroll it while you work, step back with ‹ › through your last
   20 answers, Copy puts the text (with its LaTeX) on the clipboard. A new answer replaces what it shows. It
   doesn't take the keyboard when it opens, so your typing stays where it was; like any window, it takes the
   focus when you move the pointer onto it, even over a fullscreen window (F295: without the focus it scrolled
   late, in jumps). Open it again with **Super+Shift+R** (or the key you set; pressed while the reader is open,
   it closes it, D236), by saying
   "show the answer" (or "open the answer panel"), or `python run.py ctl reader`.
   **Trial (D229):** the reader is now drawn by Quickshell, like the hover bot, instead of a Chrome window: the same
   card and buttons, real formulas, no scrollbar, above a fullscreen window too; the touchpad scrolls smoothly and
   naturally: the text follows your fingers and stops when they stop. Code sits in a rounded box with coloured
   words, and its lines never wrap: a long line scrolls sideways when you swipe sideways over the box (F297).
   Tables have faint lines; in a narrow reader each row shows as a bold title with its other cells beside their
   column names (F298). Click in it to select text (Ctrl+C copies the part). Don't like it? `python run.py ctl set ui.reader web`
   brings the Chrome window back.
   The answer is also on the **Chat page** and saved in `~/.jarvis/data/answers/`. Every study question (a concept,
   an assignment or quiz question, "how to calculate …") gets a full answer, taught in detail with worked examples;
   "just the concept" keeps the answer to your own question back. The model chosen for questions writes it.
   - For a question **about your screen** answered by Sonnet ("solve the question on my screen") it asks *"Send a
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
opens in its own Chrome window (no tabs) at `http://jarvis.localhost:28653`, already logged in. Five groups in the
tab bar at the bottom (D186); a group with several pages has a small switch at the top of the page.

| Group | Pages | Use it for |
|---|---|---|
| Overview | Overview | Jarvis's state, last exchange, today's numbers, your day (Today, or the Week as columns: click a day), open questions and latest actions |
| Talk | Chat · History · Speed | Type to Jarvis, fix misheard words; search everything you asked (*Ask again*, *Wrong*, export); the speed of every turn and who answered (export CSV) |
| Work | Agents · Research · Browser · Tasks | Coding agents; research reports; Chrome profiles; background tasks and diagnostics |
| Memory | Memory | What Jarvis remembers, learned shortcuts, corrected names |
| Settings | Voice · Hearing · Brain · Day · WhatsApp · Safety · Devices · You & keys | Everything you set; **Safety** (level, waiting questions, undo, audit log, screen pictures) and **Devices** (your phone) are tabs here now |
| About (Settings group, v1.29) | version, branch, voice model, folders · Updates | **Check now**, a ready version's changes with **Update now**, **Undo the last update**, the updates so far, "look for updates by itself" (D238, D242) |
| HUD (the HUD button on Overview, v1.29) | `#/hud`, full screen | the reactor large with the state, the live words and the last reply; the time, work and study, focus, the next deadline, battery, CPU, memory, heat, the music. Esc returns (D242) |

The left rail has round keys, each with its name under it: Stop, Text only, Standby, Hands-free, Gestures, Undo (a
switch stays pressed in while it is on). The big round knob at the end of the tab bar is Talk.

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

**Bar icon**: a tiny Jarvis (a dot while a question waits; a small number when things were held for you or a
coding agent waits for your answer; a thin line under it while a focus session runs). Click = the panel;
right-click = the web UI. Its tooltip also shows today's work and study. `omarchy-shell jarvis.assistant toggle`
opens the panel from a key. Keys in the panel: arrows / hjkl, Enter, Esc, and **t** talk, **f** focus on / off,
**y** / **n** answer, **s** stop, **m** say what was held, **1-6** the pages (the bottom line lists them).

| Page | What |
|---|---|
| Home | the live character (click or **t** to talk, or to start Jarvis when it's off; your words show as you speak), Yes/No; **Today**: work against your limit, study against your goal (a tick where you should be by now, "behind 25m"), focus (Start / Stop), things held ("Say them"), the next deadline, your coding agents; Hands-free, Gestures, Text only, Standby, Fresh (a new conversation), Stop; the last exchange |
| Speaking up | speak up on / off, every kind Jarvis may bring up (in the phone's groups), the daily study goal |
| (every page) | the status (top right) and the footer's wide buttons, each with its icon and name: Turn on/off, Restart, Web UI, Log, History, Memory, Settings |
| Character | Jarvis, Panda, Owl or Penguin (switches live; with "voice follows character" it also changes voice and says hello); bubble, sleep animation, calm animations, show in screen shares, fade, size, show/hide, reset place |
| Voice | the 10 voices (click = hear it), speed, quality; push-to-talk or hands-free, enrol your voice, follow-up seconds, the speech engine |
| Brain | model, effort, manner, window pictures, safety level, who can answer now, today's numbers |
| Phone | phone access on / off (and the Wi-Fi and Tailscale addresses phones reach), **Pair a phone** (a QR for the app, valid 2 minutes; when the phone sends its code, check the 6 digits match and Confirm or Refuse), the paired phones (connected now or when last seen) with Remove for each |

---

## 11. Settings and where your data lives

Change settings in the web UI, by voice (voice, speed, safety level), or with
`python run.py ctl set <key> <value>`; or edit `~/.jarvis/config/config.toml` (comments are kept).

| Setting | Default | Meaning |
|---|---|---|
| `voice.name` / `speed` / `steps` | M1 / 1.0 / 8 | voice F1–F5 (female), M1–M5 (male); speed 0.8–1.4; quality: 2 fast, 4 balanced, 8 best (D227: Supertonic 3, Hindi and English; Phonon has no quality) |
| `voice.engine` | chosen by setup | `supertonic` (strong CPU, Hindi and English) or `phonon` (weak CPU, English only, lighter); written by `python setup.py` after it checks your computer (D237). Change it with `python setup.py --voice supertonic`, `--voice phonon` or `--voice auto` (check again), then restart Jarvis |
| `safety.level` | task | ask / task / free |
| `stt.keep_open_s` | 30 | seconds the cloud connection stays open after you speak, so the next answer starts at once (0 = close at once; no audio is sent while it waits) |
| `brain.enabled` | true | any AI brain at all |
| `brain.model` / `effort` / `persona` | haiku / low / jarvis | Claude's model, effort (low = complex requests such as "check the bugs" are answered at medium, D224; questions have their own, below), manner (jarvis / plain) |
| `brain.question_model` / `question_effort` | sonnet / medium | who answers questions (haiku / sonnet) and how long it thinks (low / medium / high), D226 |
| `brain.sonnet` | true | Sonnet for the screen agent's second look and research reports (off: Haiku) |
| `brain.providers` | claude, groq | the order brains are tried |
| `brain.groq` | false | Groq as the backup brain (paused in v1: Claude only, D181) |
| `privacy.screen_to_cloud` | ask | may Sonnet see a picture of your window: ask / always / never |
| `handsfree.follow_up_s` | 6 | follow-up window (0 = off) |
| `handsfree.verify_voice`, `voice_accept`, `voice_reject` | true, 0.55, 0.40 | your-voice check and its thresholds |
| `user.name` | your login name | how Jarvis greets you |
| `ui.port`, `ui.chrome_profile` | 28653, Default | web UI port; the Chrome profile its app window opens in |
| `ui.reader` | quickshell | the answer reader: quickshell (a Quickshell card, the D229 trial) or web (the Chrome window) |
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
| "Speech is unavailable: no internet." | Both speech services are in the cloud; check the Wi-Fi. Typing still works: the web UI's top bar, the phone's text box, or `python run.py ctl ask "…"`. |
| Phone: "A call is using your mic, so I can't hear you." | Android gives the mic to a call (Meet, WhatsApp, a phone call) and no other app can hear you meanwhile. Type in the text box (it gets the cursor), or speak to the PC's mic. |
| "I can't control Chrome (…): Open Browser Use isn't installed there" | Jarvis can open a plain window in that profile, but pages and tabs need the Open Browser Use extension in it. |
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
