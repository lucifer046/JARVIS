# Jarvis features

Everything Jarvis can do today (version 0.1.47, December 2026; Arch Linux with Omarchy and Hyprland, and macOS in beta), grouped by what you want to get done. Each row says
what the feature does and gives a sentence to try. How to use each one in detail: the
[User manual](USER-MANUAL.md). The design behind them: [BLUEPRINT](overview/BLUEPRINT.md).

**Legend:** *(asks)* = Jarvis asks yes or no first at the default safety level.
*Paused* = built, but switched off for now.

## Contents

| | Area | In short |
|---|---|---|
| 1 | [Talking and hearing](#1-talking-and-hearing) | Super+Z, two speech engines, Hindi and Hinglish, your names |
| 2 | [Jarvis's voice](#2-jarviss-voice) | a local voice, 10 voices, speed and quality |
| 3 | [Your desktop](#3-your-desktop) | apps, windows, workspaces, sound, display, power, timers |
| 4 | [Your screen](#4-your-screen) | read, click, screenshots, the screen agent, screen peek |
| 5 | [The browser](#5-the-browser) | your real Chrome, any site, site skills, recipes, screen sharing |
| 6 | [WhatsApp](#6-whatsapp) | the groups you chose: read, reply, edit, tag |
| 7 | [Questions and answers](#7-questions-and-answers) | the brains, Sonnet for hard questions, the answer reader |
| 8 | [Your day](#8-your-day) | work limit, study time, focus, study mode, speaking up |
| 9 | [Memory, notes and files](#9-memory-notes-and-files) | remember, deadlines, quizzes, notes, files, research |
| 10 | [Your PC's health](#10-your-pcs-health) | diagnosis, updates, packages, security, backups |
| 11 | [Coding agents](#11-coding-agents) | Claude Code, Codex, Antigravity, Claude Desktop |
| 12 | [The phone app](#12-the-phone-app) | talk, files, screenshots, fingerprint approvals |
| 13 | [Safety](#13-safety) | the gate, levels, yes/no, undo, stop, the audit log |
| 14 | [Where you see Jarvis](#14-where-you-see-jarvis) | the character, the bar panel, the web UI, the HUD |
| 15 | [Install and upkeep](#15-install-and-upkeep) | one-command install, wizard, updates, doctor |
| 16 | [Paused or not built yet](#16-paused-or-not-built-yet) | what isn't there yet |

---

## 1. Talking and hearing

| Feature | What it does | Try |
|---|---|---|
| **Push-to-talk** | Press Super+Z, speak, press Super+Z again. The mic is open only between the two presses. | Super+Z, *"what time is it"*, Super+Z |
| **Typing** | Type in the web UI's top bar, its Chat page, the phone app, or a terminal. Typed requests are handled exactly like spoken ones. | `python run.py ctl ask "volume 40"` |
| **Two speech engines** | AssemblyAI and Groq Whisper both hear every turn; a referee picks the better result and drops the junk Whisper sometimes invents. | |
| **Hindi and Hinglish** | Speak the way you talk. Common Hinglish commands are instant; Hindi words keep their Hindi spelling, so song names come out right. Jarvis answers in English. | *"WhatsApp kholo"*, *"awaaz badhao"* |
| **Two commands at once** | Both parts run in order; a part that asks waits for your yes. | *"switch to workspace 5 and open WhatsApp"* |
| **Unfinished sentences** | A request cut off after "and" is kept: Jarvis asks "And then?" and joins your next words to it. | *"close Chrome and…"* |
| **Your name list** | Names you add (people, places, apps) are sent to the speech engines, and misheard ones are repaired by sound. | Jarvis → Hearing |
| **"No, I said …"** | Correct a misheard name by voice, or with *Fix* in Chat. It is remembered. | *"no, I said Rekha"* |
| **"Did you say …?"** | When the hearing isn't sure, Jarvis checks before acting. | |
| **Dictation** | Types what you say where your cursor is, with spoken punctuation. | *"start dictation"* … *"stop dictation"* |
| **Text only** | Answers on screen without speaking. | *"text only"* / *"voice on"* |
| **Standby** | Jarvis stays quiet unless you ask; timers only notify. | *"go to sleep"* / *"wake up"* |
| **Interrupt** | Super+Z or Super+A while Jarvis talks cuts it off. | *"stop"* |
| **Hands-free** *(paused)* | Say "Jarvis, …" without a key; only your enrolled voice may change things. Built, paused until the hearing is reliable enough. | *"hands free"* |

## 2. Jarvis's voice

| Feature | What it does | Try |
|---|---|---|
| **A local voice** | Runs on your CPU, nothing in the cloud. Setup picks the model for your computer: **Supertonic 3** (English and Hindi) on a strong CPU, the lighter **Phonon** (English) on a weak one. A short reply starts in about 0.6 s; long answers are spoken while still being written. | |
| **10 voices** | F1–F5 and M1–M5, with speed and quality. | *"use a female voice"*, *"voice F2"* |
| **Speed** | Faster, slower or back to normal; "undo" works. | *"speak faster"* |
| **Hindi words in Hindi** | Song names and quoted Hindi messages in an English reply are spoken by the Hindi voice. | |
| **Spoken, not read out** | Code, symbols, maths, links and file names are said the way a person would say them. | |
| **Short sounds** | A chime for listening, done, failed, a question and stop, so "done" isn't said after every volume change. | |
| **Repeat** | Says the last answer again. | *"say that again"* |

## 3. Your desktop

All of these are instant rules (under 1 ms, no AI). Other wordings usually work too: Claude handles them.

| Area | Try |
|---|---|
| **Apps** | *"open Chrome"*, *"switch to Files"*, *"close Obsidian"* *(asks)*. Only apps that are really installed, never a guess. |
| **Windows** | *"close this window"* *(asks)*, *"minimize"*, *"maximize this"*, *"fullscreen"*, *"float"*, *"pin"*, *"what windows are open"* (on a Mac: *"how many apps are open"*, with each app's windows) |
| **Close everything** | *"close everything except Spotify and restart"*, *"… except the app in workspace 2"*: one question for the whole plan; an unknown exception closes nothing; minimized windows too; *"quit all the apps"* is the same; asks during a call; on a Mac the apps left in the Dock are quit too; never shuts down while an app asks to save. |
| **Workspaces** | *"workspace 3"*, *"go to an empty workspace"*, *"move this to workspace 2"* |
| **"It" and "this"** | *"open Spotify"* … *"close it"*: "it" is what Jarvis just acted on; "this" is the window in front. |
| **Media** | *"play"*, *"pause"*, *"next song"*, *"what's playing"* |
| **Sound** | *"volume up"*, *"volume 40"*, *"mute"*, *"mute the mic"* |
| **Display** | *"brightness 60"*, *"night light on"*, *"do not disturb on"*, *"clear notifications"* |
| **Wi-Fi and Bluetooth** | *"turn off wifi"* *(asks)*, *"bluetooth on"* |
| **Power** | *"lock the screen"*, *"put the computer to sleep"*, *"shut down the computer"* *(asks)*, *"performance mode"*. "Shut down" alone asks: Jarvis or the computer? |
| **No-lock mode** | *"turn on no lock"*: the PC never locks or sleeps by itself for a few hours, so Jarvis can keep working while you are away. |
| **Timers and reminders** | *"set a timer for 10 minutes"*, *"remind me to call Rahul at 9 pm"*, *"wake me up at 7"*. Kept across restarts; a missed one fires when Jarvis starts. |
| **About your PC** | time, date, battery, CPU heat, RAM, disk space, uptime, IP address, Wi-Fi, power profile, *"what's using my CPU"* |
| **Keys and mouse** | *"copy"*, *"paste"*, *"new tab"*, *"press ctrl shift t"*, *"type hello world"*, *"right click"*, *"scroll down"* |
| **Hand gestures** | *"turn on hand gestures"*: the camera follows your hand. Point to move, pinch to click, fist to pause. Off by default, with a camera indicator. |

## 4. Your screen

| Feature | What it does | Try |
|---|---|---|
| **What's on my screen** | Reads the window in front on your laptop (OCR) and says what it is. | *"what's on my screen"* |
| **Read or copy it** | Reads the window's text in reading order, or copies it. | *"read this"*, *"copy the text on the screen"* |
| **Click by name** | Clicks a button or link by its words. Send, Delete, Pay and the like always ask. | *"click Save"*, *"click the second Next"* |
| **Screen agent** | When there are no words to find (an icon, an empty search box, a dialog), Jarvis looks at the screen, glides the real pointer there so you see it, clicks, types and checks, up to 20 steps, in any app. Its own writing and close shortcuts are said or asked first. Password and bank windows are never sent. | *"click on the search bar"*, *"join this meet"* |
| **Screenshots** | The screen, a window or a region you drag; saved and copied. | *"take a screenshot"* |
| **Screen peek** | What is happening on another workspace, in words, or a screenshot of it sent to your phone. | *"what's happening on workspace 2"* |
| **Show Sonnet your window** | For a hard question about the screen, one picture is sent to Claude, only on your yes (or always, or never: your setting). | *"solve the question on my screen"* |
| **A call's chat** | Reads the chat of your call (Meet, Zoom, Teams) and replies in it as you: short, clean, never promising anything for you; it works in your call's tab itself and checks the message showed. | *"check the Meet chat and reply to them"* |

## 5. The browser

Jarvis uses **your real Chrome** with your profiles. It changes only the tabs it opened; your own tabs are listed,
never touched.

| Feature | What it does | Try |
|---|---|---|
| **Open and search** | A new tab in the right profile (Personal unless you say otherwise). | *"open github.com in work profile"*, *"google weather in Delhi"* |
| **The weather now** | Said, not searched: temperature and sky from Open-Meteo (only the city's name is sent). | *"what's the temperature in Delhi"* |
| **Read a page** | Reads the page Jarvis opened, with secrets stripped. | *"what does this page say"* |
| **Tabs and profiles** | Lists tabs by profile; closes the tabs Jarvis opened, or every tab of a profile you name (WhatsApp Web stays). | *"what tabs are open"*, *"close the tabs you opened"*, *"close my work profile"* |
| **Any site, step by step** | Claude reads the page, clicks and types one step at a time, and looks at a screenshot when the page doesn't react. Never types passwords, card numbers or codes. | *"sign in with Google"* |
| **Site skills** | One-step, checked tasks: songs by name on YouTube Music (found, opened and playing); YouTube, Flipkart, Amazon, GitHub, Maps searches; Gmail inbox and unread; today's Calendar; YouTube speed, seek and skip ad; Meet mute, camera, admit, leave. | *"search lofi beats on YouTube"*, *"read my unread emails"* |
| **Gmail compose** | Fills Gmail's compose window and reads it back; sending always asks. | *"write a mail to Rahul about tomorrow's class"* |
| **Results by number** | Instant clicks on search results. | *"open the first result"* |
| **Recipes** | Save a browser task once, replay it later with no AI, step by step, checked. | *"remember this as attendance"*, *"run recipe attendance"* |
| **Screen sharing** | Shares your entire screen in the call open in Chrome and checks you are really presenting; says where it got stuck if not. | *"share my screen"* *(asks)*, *"stop sharing"* |
| **No shopping** | Shopping is search, sort and open only: never cart, buy or pay. | |
| **Browser setup** | A checklist: Chrome, browser control, the extension in each profile with an **Add** button, and the default profile. In the bar panel (Browser page) and the web UI (Browser → Setup); connecting WhatsApp is its own checklist (WhatsApp → Setup). | bar panel → Browser |

## 6. WhatsApp

A community assistant for the WhatsApp groups you choose, in several communities and as standalone groups. It runs in its own Chrome extension and may stay on
another workspace.

| Feature | What it does | Try |
|---|---|---|
| **What needs you** | Claude Sonnet reads each group as a transcript (who wrote what, to whom, answering what) and tells you what needs you, each with a suggested reply; Haiku if you pick it, or when Sonnet can't answer. | *"check my WhatsApp"*, *"what's new in PR team"* |
| **Reply by voice** | Sends what you dictate, or your clipboard, after reading it back. Answer the way you'd tell a person: Claude works out whether you gave the reply, want it reframed properly, want one written, want a change, or don't want it sent; what is read out is exactly what goes. | *"reply to the design group: done by 6"*, *"… just reframe it"*, *"no, don't send this"* |
| **Writes like you** | Replies use your capitals, dots, emojis and Hinglish spellings, and a few lines Jarvis writes on how you text (Settings › WhatsApp › How you text), learned from your messages in every group and used in all; in the message's language, or the one you name. Messages older than 48 hours never get a reply. | *"reply that we start at 5, in hindi"*, `python run.py style show` |
| **Several groups at once** | One message to several groups with one question (or one line at "free"); groups that are off or unknown are named and skipped, and each group's result is said. | *"tell Events Team and Tech Wing that we start at 6"* |
| **Decisions and repeated questions** | What your groups decide is noted (kept 90 days) and answered from the notes; the same question asked in several groups gets one draft offered in each, never sent by itself. | *"what did we decide about the fest budget?"* |
| **Send later** | A message for a time (one group): one question now with the time, then it goes at the time without asking and Jarvis says it did. Not sent by itself if the PC was off for more than 30 minutes; it is offered, listed and can be cancelled. | *"at 6 tell Events Team we start"*, *"cancel the next one"* |
| **Poll results and who hasn't answered** | Reads the newest poll in a group (options and vote counts) and says who hasn't voted, or who hasn't replied since your last question today. A read: nothing is sent or asked. If WhatsApp doesn't show the voters, it says it can't tell. | *"what are the poll results in Tech Wing?"*, *"who hasn't voted?"* |
| **Voice notes, pictures, PDFs** | Off until you switch on *Read voice notes and pictures* (web and phone). Then a check writes out a group's voice notes (Groq), describes its pictures and PDFs under 20 pages (Claude) and sorts the message with those words, as other people's words. At most 5 files a group and check, nothing over 8 MB, only from a group Jarvis reads. Off: "a voice note (not transcribed)", nothing leaves the PC; with no Groq key voice notes stay on the PC but pictures and PDFs still go to Claude. Getting a voice note's file plays it for a moment: its sender sees it marked played and you may hear it. | switch on, then *"check my WhatsApp"* |
| **React with an emoji** | Reacts to a message with 👍 ❤️ 😂 or 🙏 after reading it back, and *"undo that"* takes it back. In an auto group, a pure thanks or "noted" gets a reaction instead of a reply, within the same limits. | *"react with a thumbs up to Asha's message"* |
| **Mute, pin, archive, mark read** | Mutes (8 hours, a week or always), pins, archives or marks read/unread one of your confirmed groups through its row's menu in WhatsApp, and checks the row shows it. It rearranges only your own list, so it follows the safety level like any other change, but Jarvis opens the group first to check it is a group, and opening the group to do this marks its messages read, and the people in the group can see that; and *"undo that"* reverses it. A community group may be archived in any mode (Jarvis then looks for it in Archived); a group in no community that Jarvis checks is not ("Switch it off first"). | *"mute Events Team for a week"*, *"pin Tech Wing"*, *"archive Study Circle"* |
| **Groups kept in Archived** | A community's group you keep in WhatsApp's Archived folder is found, checked, read and replied to there, and stays archived: Jarvis opens the folder in the WhatsApp tab itself and puts the page back, and archives a group again if WhatsApp moved it out when a message was sent. A rising number on the Archived entry starts a check. Groups in no community are never looked for there. | WhatsApp → Community & groups (marked "archived") |
| **Edit and tag** | Fixes your last message with WhatsApp's own Edit; makes real @mentions. | *"edit my last message, it's Rahul not Hush"*, *"tag everyone and say …"* |
| **Groups by initials** | "PR team" finds the Press Relations group; two matches get "which one?". | |
| **Watch my groups** | Checks every few minutes, and opens WhatsApp out of sight again if you close it. Speaks at once when something only you can answer is most important or tags you; the rest comes as one round-up an hour. In a call it keeps checking: a line on screen in group names and counts only, your phone told when only you can answer, the rest said right after the call. In quiet hours it reads in silence. Nothing held is lost to a restart. | WhatsApp → Community & groups |
| **Takes part** | Per Auto group: **Quiet** (only what is for you), **Normal** (also what is for the whole group, thanks and greetings; the default) or **Active** (also general chat, the way a friend reading along joins in). One model decides with a reason for every message and learns from what you answer and delete; Claude reads each written reply once more before it goes by itself (otherwise it waits as a draft and says why). Never joins politics, religion or offensive talk; money and decisions still come to you. *"Why didn't you reply to Asha?"* is answered. | Settings › WhatsApp › a group's *Takes part* |
| **Reactions and tags** | In Auto groups: 😂 on jokes, ❤️ on good news, 👍 on done updates; a tag Jarvis can answer is answered, and only one that needs you (real-time, council details, a decision) is asked. Replies the way you do: mostly a few words, a reaction to shared photos and links, updates acknowledged once. | Settings › WhatsApp › Auto |
| **Modes per group** | **off**, **read** (the start), **draft** (replies wait for you), **auto** (replies sent by itself within limits, then told to you; only the most important messages wait for you). Replies follow the conversation and the thread they answer, and wait while you're talking in that chat. | WhatsApp → Community & groups |
| **Replies waiting and scheduled sends** | The replies Jarvis has ready (who asked, the reply) with **Send** and **Skip**, and the sends you scheduled with **Cancel**. Send goes through the safety gate like any send; on the phone your fingerprint is the yes. A reply sent or skipped there is not offered again by voice. | WhatsApp → Waiting and Later; phone: the WhatsApp page (PC tab) |
| **A rule for each person** | Per name: **always ask me** (never answered, no draft), **draft, never send** (a draft is fine, you send it) or **leave out of summaries** (still read for context, not in the digest). Set on the PC or, with your fingerprint, on the phone. | WhatsApp → Always ask me about; phone: Settings → WhatsApp |
| **Links from a group** | Opens a link someone shared today. | *"open the Canva link from the design group in Chrome"* |

## 7. Questions and answers

| Feature | What it does | Try |
|---|---|---|
| **Instant rules** | Known command shapes, recognised in under 1 ms with no AI. | |
| **Learned shortcuts** | A sentence Claude answers the same simple way 3 times becomes instant. Listed and removable on the Memory page. | |
| **Claude Haiku** | Everything else: questions, chat, multi-step requests. Acts only through Jarvis's tools and the safety gate. First words in about a second. | *"move all my browser windows to workspace 3"* |
| **Sonnet for questions** | Assignments, quiz questions, concepts, "think step by step". You choose the model (Haiku or Sonnet) and effort (low, medium, high) for questions. | *"explain eigenvalues with an example"* |
| **The answer reader** | You hear a short answer; the full worked answer opens beside the character, with real formulas, coloured code boxes and tables. Step back through your last 20 answers; Copy puts it on the clipboard. | Super+Shift+R, *"show the answer"* |
| **Follow-up questions** | Ask about the answer in the reader's own box, typed or spoken, like a chat. | |
| **Your own instructions** | Shape how Jarvis talks in `~/.jarvis/config/instructions.md`, and pick its manner (Jarvis or Plain). Safety can't be changed this way. | |
| **"Why did you do that?"** | Says which brain answered, what it did, and whether it asked. | *"why did you do that"* |
| **"That was wrong"** | Notes it, blocks that shortcut, tells Claude, and offers undo. | *"that was wrong"* |

## 8. Your day

| Feature | What it does | Try |
|---|---|---|
| **Work limit** | A daily limit on your **Work** Chrome profile. A heads-up before, "your work time is up, now you have to study" at the limit, reminders every 10 minutes, an offer to put the work tabs away. Loosening a used-up limit always asks. | *"turn on the work limit"*, *"give me twenty more minutes"* |
| **Work and study time** | Today and each of the last 7 days. Study counts in any app: Study profiles, lectures, PDFs, notes; anything unclear is judged by its title. | *"how much did I study this week"* |
| **Focus sessions** | Holds everything but urgent things and turns banners off; at the end it says what it held. | *"focus for 45 minutes"* |
| **Study mode** | Focus, plus it keeps you on study: warnings when something else is in front (from 2 minutes), and at 10 minutes the distraction is put away and your study window brought back. Always stoppable (it asks why). | *"study mode for 2 hours"*, *"give me a 10 minute break"* |
| **"This is for study"** | Counts what is in front as study; for a lecture it remembers the course for next time. | *"this is a lecture"* |
| **Study goal** | A daily study goal; when you are behind it, Jarvis's own judgement decides whether and how to bring it up. | *"no study today"* leaves study alone until midnight |
| **Speaking up by itself** | Off until you turn it on. No list of rules: a Claude brain of its own (Sonnet, or Haiku) watches the moment (what's in front, your times, battery, coding agents, new messages, what's coming up, your habits) and decides what is worth saying, offering or quietly doing (only things that can be undone). It learns from how you react and from what you write in *What matters to me*. Quiet during calls; tells you afterwards. | *"not now"*; write *"tell me at once when Rahul messages"* in Settings → Day |
| **Briefing and wrap-up** | Your day in a few sentences, by request or at set times. | *"good morning"*, *"wrap up my day"* |
| **Scenes** | Several commands in one sentence, each through the safety gate. | *"create a scene called lecture with do not disturb on and open Obsidian"*, *"run the lecture scene"* |

## 9. Memory, notes and files

| Feature | What it does | Try |
|---|---|---|
| **Long-term memory** | Facts, preferences and dated events in a local database; a newer fact replaces the old one. Only the few that fit a request go to Claude. Edit on the Memory page. | *"remember that my roll number is 21CS042"* |
| **Deadlines** | Saved, mentioned in the briefing, reminded the day before. | *"my DBMS exam is on 3 December"*, *"what's due this week"* |
| **Quizzes** | One question at a time from a PDF or your notes, checked and scored. | *"quiz me on this pdf"* |
| **Notes search** | Your Markdown, text and Org notes. | *"search my notes for eigenvalues"* |
| **Find files** | In your home folder, newest first; hidden and tool folders are skipped. | *"find my resume pdf"*, *"what did I work on today"* |
| **Change files** | Trash or delete for good (several files with one question), move, rename, make folders, convert, summarize, organize Downloads. Asks first; never overwrites; "undo" puts files back (not after a delete for good). | *"organize my downloads"*, *"convert my report to pdf"* |
| **Disk space** | The biggest folders, duplicate files. Nothing is deleted. | *"what's taking up space"* |
| **Deep research** | Reads the top pages in the background and writes a report with sources (Research page). | *"research the best budget earbuds"* |
| **One inbox** | Who wrote on WhatsApp, Gmail, Telegram, Slack, Discord … in one line. Reads only; never keeps message text. | *"who messaged me"* |
| **Send to your phone** | A notification through ntfy. | *"send buy milk to my phone"* |

## 10. Your PC's health

| Feature | What it does | Try |
|---|---|---|
| **The terminal** | The AI runs commands and reads them like Claude Code: memory per app, the system log, files. Each command judged by what it does; only for your own requests. | *"which apps are using a lot of memory"*, *"copy my newest PDF to Documents"* |
| **"Why is my PC slow?"** | The AI looks with the terminal and says what it found; the full report is on the Tasks page. | *"why is my PC so slow"* |
| **System updates** | How many updates wait (pacman and the AUR); updating opens a terminal for your password. | *"is my system up to date"*, *"update my system"* *(asks)* |
| **Packages, Docker, git** | Installed packages, containers, projects with unsaved or unpushed work. | *"install htop"* *(asks)*, *"which projects have uncommitted changes"* |
| **Security check** | Firewall, open ports, SSH, failed logins, disk encryption, screen lock; the worst first; nothing changed. | *"run a security check"*, *"what's listening on port 5173"* |
| **Backups** | Jarvis's databases copied safely every day; 7 days kept. | *"back up my data"* |
| **Background tasks** | Research and backups show progress and can be cancelled. | *"what's running"*, *"cancel the research"* |
| **Local model (LM Studio)** | Which model is loaded, load, unload, speed. | *"load qwen model"* |
| **Dry run** | Jarvis says what each request would do and changes nothing. | *"dry run on"* |

## 11. Coding agents

A voice remote control for **Claude Code**, **Codex** and **Antigravity's CLI**, each in its own terminal window.
Jarvis only types in and reads out; it never answers an agent's approvals by itself.

| Feature | What it does | Try |
|---|---|---|
| **See them** | Each agent and its state: working, waiting for you, finished. | *"what are my agents doing"* |
| **Read them** | The last answer, or a waiting agent's question with its numbered choices. | *"what did Claude Code say"* |
| **Start one** | A new terminal window and session, in the project you name. | *"open Claude Code in my site and add dark mode"* |
| **Prompt one** | Your words are read back (or shown for 3 s at the free level) and then typed in. | *"tell it to add tests"* |
| **Pick a choice** | Presses the option you choose in the agent's window. | *"option 2"* |
| **Done, spoken** | Jarvis says when a job finishes or waits for you. | |
| **Talk mode** | Everything you say goes to the agent until you say "back to Jarvis". | *"connect me to Claude Code"* |
| **Claude Desktop** | Reads its open chat; types and sends a prompt (never while your screen is shared). | *"ask Claude Desktop to …"* |

## 12. The phone app

An Android app that reaches Jarvis over your Wi-Fi or (optional) Tailscale, never the open internet. Off until you
turn on phone access and pair a phone.

| Feature | What it does |
|---|---|
| **Talk and type** | Hold the talk knob (or tap, talk, tap); type on the Chat page. The reply plays on the phone, the PC or both. |
| **Fingerprint approvals** | Anything risky asks on the phone and needs your fingerprint. |
| **Home** | Jarvis's state, your last exchange, and a remote of one-tap keys (play/pause, mute, your quick buttons, No-lock). |
| **PC tab** | Battery, CPU, memory, heat and tasks as meters; a mini player; your day as Today or Week; agents; the last screenshot; Lock, Sleep, No-lock. |
| **Files** | Browse the PC's folders, download to the phone, send a phone file to the PC, trash with a yes. |
| **Screenshots** | Ask for one and it opens full screen, with Save and Share. |
| **Share to Jarvis** | From any app: summarise a link, open it on the PC, save a note, send a photo or file. |
| **Widget and tile** | Open Jarvis already listening from the home screen or quick settings. |
| **Inbox** | What happened while the app was closed, grouped by day, with waiting questions on top. |
| **Settings** | Most of the PC's settings, grouped; risky ones need your fingerprint. |
| **Looks like the PC** | Your desktop character's colours, light or dark. |
| **Updates and changelog** | Updates itself from GitHub releases (Android asks first). The update card's Changelog shows what the new version changes; Settings › App › Updates › Changelog shows the version you have, offline. |

## 13. Safety

| Feature | What it does |
|---|---|
| **One safety gate** | Every action, from a rule or from any AI, is checked, run, verified and logged in one place. |
| **Three levels** | **ask** (every change asks), **task** (default: only risky things ask), **free** (no questions: risky things are said first and happen after 3 s unless you say stop). Only you can change the level. |
| **Always asks** | Deleting or moving your files, and clicks that spend money, ask at every level. |
| **Never done** | Deleting system files, killing processes, sudo, buying. |
| **Yes / No** | By voice, Super+Y, the buttons on the character, the panel, the web UI or the phone. A question lasts 5 minutes and approves exactly what was asked. |
| **Undo** | The last change (up to 10, from the last 5 minutes); says so when something can't be undone. |
| **Stop everything** | Super+A: speech, Claude, the request, questions and the mic, all at once. |
| **Audit log** | Every action, who asked, the decision and why. Typed contents are never logged. |
| **Your voice only** | After enrolling, a voice that isn't yours can't change anything without a key press. |
| **Video-proof yes** | While music or a video plays, a spoken yes to a risky question is refused: press Super+Y. |

## 14. Where you see Jarvis

| Place | What it gives you |
|---|---|
| **The character** | Jarvis, Panda, Owl or Penguin, bottom-right, acting out what Jarvis does (listening, thinking, typing, speaking; a crash on the keyboard when something fails), with a speech bubble and Yes/No. Drag it anywhere; three sizes; hidden in screen shares unless you allow it. |
| **The bar icon and panel** | Click the icon in the Omarchy bar for a panel with seven pages (Home, Speaking up, Character, Voice, Brain, Phone, Browser) and a footer of buttons: on/off, restart, web UI, log, history, memory, settings, and **Check for update** (**Install update** when one is ready). Fully keyboard-driven. |
| **The web UI** | A command deck: every page in one sidebar tree (Deck, Connected, Setup), each feature with its setup beside it; the top bar holds only Jarvis's state and the controls. The Overview's living core with live panels round it; Stop, Undo, Modes and Talk in the top bar; Ctrl+K to jump anywhere or ask Jarvis; four character palettes, dark only. Opens with Super+Shift+J or by voice (*"open the control panel"*). |
| **The HUD** | A full-screen dashboard: the arc reactor, the live words, your day, the next deadline, battery, CPU, memory, heat, the music. |
| **The answer reader** | The full answers, beside the character (see [section 7](#7-questions-and-answers)). |

## 15. Install and upkeep

| Feature | What it does |
|---|---|
| **One-command install** | Installs what is missing, the code, the right voice model and a `jarvis` command. |
| **Browser setup** | A checklist for Chrome, the extension in each profile and WhatsApp, in the bar panel and the web UI's Settings. |
| **First-run wizard** | Checks the computer and Claude, takes your keys, tests the mic, then starts Jarvis: about four questions (D252). `jarvis first-run --full` also asks your words, voice and safety level. |
| **Updates** | From GitHub, checked every 6 hours, installed only after your yes; goes back by itself if the new version doesn't start; "undo the Jarvis update" goes back by hand. |
| **Doctor** | `jarvis doctor` checks everything Jarvis needs and says how to fix what is missing. |
| **Starts at login** | A systemd user service; restarted by itself if it freezes. |
| **Your data in one place** | `~/.jarvis/`: nothing personal in the code folder. |
| **Audio changes** | Follows switching between buds and speakers; closes and reopens sound around laptop sleep. |
| **Replay** | `python run.py replay 20` re-decides your last requests with today's rules and shows what would change. |

## 16. Paused or not built yet

| What | State |
|---|---|
| Hands-free with the wake word "Jarvis" | built, paused: use Super+Z or the phone |
| Groq as a backup brain | built, paused: Claude is the only brain in version 1 |
| Sharing one window or one tab (not the whole screen) | not yet: Jarvis shares your entire screen |
| Clipboard between the PC and the phone | removed: use a device-connection app |
| Reading notifications ("what did I miss?"), window layouts, Bluetooth by device name, per-app volume, screen recording | not built yet |
| Spotify, an automations editor, the browser bridge | planned for version 2 ([BUILD-ORDER](overview/BUILD-ORDER.md)) |
