# Jarvis — Feature list (what is built, as of v1.17)

Everything here is **built and tested** (built through v1.17, 2026-11-16). For *how* to use it, see the
[User manual](USER-MANUAL.md). For the full design and what comes next, see [BLUEPRINT](overview/BLUEPRINT.md)
and [BUILD-ORDER](overview/BUILD-ORDER.md); each step's details are in [updates/v1](../updates/v1/README.md).

**Legend:** *Use* = what it is good for. *Step* = the build step that added it.

---

## 1. Talking to Jarvis

| Feature | What it does | Use | Step |
|---|---|---|---|
| **Push-to-talk (Super+Z)** | Press Super+Z, speak, press Super+Z again. The mic is open only between the two presses. | The most accurate and private way to talk: no wake word, no false triggers. | v1.6–v1.7 |
| **Hands-free ("Jarvis, …")** *(paused for now, D176)* | Say "hands free" once; then "Jarvis, …" or "Hey Jarvis, …" starts a command, which ends by itself when you stop talking (0.7 s of silence). | Talk without touching the keyboard. The wake word is listened for **on your laptop**; nothing leaves it before you say "Jarvis". | v1.16 |
| **Interrupt Jarvis (barge-in)** | While Jarvis is talking: "stop" or "Jarvis" (hands-free), or Super+Z, or the Stop button. | Cut off a long answer. It only silences; it never does anything else. | v1.7, v1.16 |
| **Follow-up window** | After a hands-free answer, keep talking for 6 s without "Jarvis". | Natural back-and-forth ("…and turn it up"). | v1.17 |
| **Typed requests** | Type in the web UI's top bar or Chat page, or `python run.py ctl ask …`. | When you can't talk (a meeting, a library). Answered exactly like speech. | v1.3, v1.8 |
| **Text-only mode** | "text only" / "voice on". | Jarvis answers on screen without speaking. | v1.7 |
| **Standby** | "go to sleep" / "wake up". | Jarvis stays quiet unless you ask; timers only show a notification. | v1.11 |

## 2. Hearing you right (speech-to-text)

| Feature | What it does | Use | Step |
|---|---|---|---|
| **Cloud speech-to-text** | AssemblyAI streaming, connected the moment you press the key. Text arrives ~0.2 s after you stop. | Best accuracy, especially for names and an Indian English accent. | v1.6 |
| **Two ears + referee** | Groq Whisper large-v3 also hears every turn (the whole recording, ~0.4 s); a referee picks or merges, junk Whisper invents is filtered, the mic stays open 0.3 s after the key. | Far fewer empty and wrong results; short clips like "skip" are heard. | hearing upgrade (D132) |
| **Hindi and Hinglish** | Speak Hindi or Hinglish: Groq hears it in Roman letters, and its Hindi always wins over the English-only engine; a Hindi turn also gets its words in Hindi script, so song names are right; common commands ("WhatsApp kholo", "awaaz badhao", "workspace 5 pe jao aur …") are instant; Jarvis answers in English. | Talk the way you talk. | hearing upgrade (D132), F123–F125, F129 |
| **Two commands at once** | "switch to workspace 5 and open WhatsApp" runs both instantly, in order; a part that asks waits for your yes. | No brain round-trip for simple pairs. | hearing upgrade (D132) |
| **WhatsApp: edit and tag** | "Edit my last message, it's Rahul not Hush" changes it in place with WhatsApp's own Edit (read back, asked, within 15 minutes); "tag Rahul and say …" / "tag everyone" makes real @mentions picked from the group's members list (@all where the group has it, else the words "@all"). | Fix a typo without a "message deleted" line; tag people like you do on the phone. | F141, F142 (2026-11-23) |
| **Browser: open and read pages** | "open github.com in work profile", "google …": a new tab in your real Chrome, in the right profile (default Personal); Jarvis reads the page text or its numbered elements, with secrets stripped. | The web without touching the mouse; never in the wrong profile. | v1.20 |
| **Browser: tabs and profiles** | "what tabs are open" (by profile), "list my browser profiles", "close the tabs you opened"; connects and disconnects are logged. | You always know which profile is which. | v1.20 |
| **Screen sharing that never hangs** | "share my screen / the LM Studio window / this tab with sound / … instead", "stop sharing", "am I sharing?": a state machine that watches every step, answers the portal picker exactly, verifies the call shows "presenting", and reports where it got stuck within 25 s (with a trace). | Hands-free sharing in Meet, or a precise reason. | v1.21 |
| **Browser agent (any site)** | Claude drives the page step by step: numbered elements first, a screenshot with numbered boxes when the page doesn't react; "open the first result" is instant. Budgets and a no-change detector stop loops; Send / Pay / Delete clicks ask; passwords are never typed. | Works on sites Jarvis was never taught, without getting stuck. | v1.22 |
| **Site skills** | Searches on YouTube, Flipkart, Amazon (sorted), GitHub, Maps …; Gmail inbox / unread and today's Calendar read back; YouTube speed, seek, skip ad; call mute, camera, admit, leave. Never cart / buy / pay. | Common web tasks in one step, checked. | v1.23 |
| **Recipes** | "Remember this as …" saves a browser task; "run recipe …" repeats it with no model, step by step, checked; a broken recipe is retired. | Your portal routines in one sentence. | v1.23 |
| **Screen & browser page** | Profiles, Jarvis's tabs with an annotated screenshot, the last share attempt, recipes, the benchmark. | See what Jarvis is doing in the browser. | v1.23 |
| **Long-term memory** | "Remember that …" keeps facts, preferences and dated events in a local database; newer facts replace older ones; the few that fit a request go with it to Claude; edit and delete on the Memory page. | Jarvis knows your roll number, your exam date, your likes. | v1.24 |
| **Briefing and wrap-up** | "Good morning" briefs you (events you saved, timers, battery; Gmail and Calendar if switched on); "wrap up my day" sums it up and remembers it; both can run at set times. | Your day in a few sentences. | v1.25 |
| **Scenes** | "Create a scene called study with …", then "study mode": several instant commands in order, each through the gate. | One sentence for your usual setup. | v1.25 |
| **Deep research** | "Research …": Jarvis reads the top pages and writes a sourced report (Research page), in the background. | A real answer with sources, hands-free. | v1.25 |
| **Proactive alerts and tone** | Optional warnings (battery, disk, heat); a frustrated or hurried request gets shorter, calmer answers. | Jarvis notices, without nagging. | v1.25 |
| **Work limit** | A daily limit on council work (your Work Chrome profile; WhatsApp never counts): a heads-up, "your work time is up, now you have to study", reminders every 10 minutes while you keep working, an offer to put the work tabs away; study time from the Study profiles and lecture titles anywhere else; the last 7 days of work and study on the Overview, the phone and by voice ("how much did I study this week", D205); snoozes twice a day; loosening a used-up limit asks first (fingerprint on the phone). Settings → Day, the phone, or by voice. | Stops work eating the study time. | v1.35 |
| **Speaking up by itself** | A morning greeting with the briefing, "welcome back" with what came in, breaks, late nights, repeated failures, system warnings, habits ("you usually open WhatsApp around this time", D186), in Jarvis's own voice; "not now" quiets a kind for the day. | Jarvis notices what you are doing. | v1.35 |
| **"Why is my PC slow?"** | Real read-only checks, ranked, with what to do; all findings on the Tasks page. | A diagnosis, not a guess. | v1.26 |
| **Background tasks** | Research and backups show progress on the Tasks page and can be cancelled ("cancel the research"); the list survives a restart. | Long jobs never hide or run away. | v1.26 |
| **Backups** | Jarvis's databases copied safely every day (SQLite backup API), 7 days kept; "back up my data". | Memories and learning can't be lost. | v1.26 |
| **File changes** | Trash, move, rename, create, convert (LibreOffice, ImageMagick, ffmpeg) and summarize files; asks first, undo puts them back. | Tidy files by voice without fear. | v1.26 |
| **System admin** | Waiting updates, packages, Docker, git projects with unsaved work; updates and installs open a terminal for your password. | Keep the laptop in shape by asking. | v1.26 |
| **Security check** | Firewall, open ports, SSH, failed logins, updates, encryption, screen lock: the worst first, nothing changed. | Know where you stand. | v1.26 |
| **Notes and phone** | "Search my notes for …" in your Markdown / text notes; "send … to my phone" through ntfy. | Your notes and your phone, by voice. | v1.26 |
| **Phone access (PC side)** | A paired Android phone reaches Jarvis over HTTPS on your Wi-Fi and Tailscale (never the internet): the same voice and typed requests, the reply on the phone / PC / both, live events, files, the screen, title-only alerts; risky requests need your fingerprint. Devices page and `python run.py phone …`. | Use Jarvis from anywhere, safely. | v1.28 (D163, D165) |
| **Jarvis on your phone (app, part 1)** | The Android app in `mobile/`: pair by QR, talk (hold the button) or type, see Jarvis's state and reply live, hear the reply on the phone / PC / both, and approve risky requests with your fingerprint. Works on Wi-Fi and, with Tailscale, on mobile data. | Jarvis in your pocket. | v1.31 (D166) |
| **The phone app's look and icon** | The app looks like the web UI: the full arc reactor, lit cards, amber lights, your desktop character's colours in light or dark (following the phone), a Chat page with your recent conversation, and its own arc-reactor icon (also as an Android 13+ themed icon). | The phone feels like part of Jarvis, not a plain Android form. | v1.33 (D168) |
| **Dry run** | "Dry run on": Jarvis says what each request would do and changes nothing. | Try a request safely. | v1.26 |
| **One inbox** | "Who messaged me": WhatsApp, Gmail and other apps' senders in one line; reads only, never opens an app, never keeps message text. | One question instead of checking five apps. | v1.26 part 4 |
| **Study tools** | "My DBMS exam is on 3 December" (reminded the day before), "what's due this week", "quiz me on this pdf" (one question at a time, scored). | Deadlines and revision by voice. | v1.26 part 4 |
| **Local model control** | "Which local model is loaded", "load qwen model", "unload the local model", "how fast is my local model" (LM Studio). | Free the GPU or switch models without opening LM Studio. | v1.26 part 4 |
| **Gmail compose and sorting** | "Write a mail to …" fills Gmail's compose window and reads it back; sending always asks. Routine mail (meeting records, newsletters) is only counted; "never / always tell me about …". | Mail by voice, and only the mail that matters. | v1.26 fixes |
| **Hand gestures** | Kayra's camera gesture control: point, pinch to click, scroll, fist to pause; off by default; a camera indicator. | Control the pointer without touching the mouse. | v1.27 |
| ~~Offline fallback~~ | Removed (D176, 2026-11-25): the local Parakeet model heard badly; AssemblyAI + Groq hear every turn. | — | v1.6, removed |
| **Your name list** | `~/.jarvis/config/vocab.txt` (or Settings): contacts, apps, places. Names are sent to the speech engine, and misheard ones are repaired by sound ("Reka Verma IKT" → "Rekha Verma IIKT"). | Names come out right. | v1.6 |
| **"No, I said …"** | Correct a misheard name by voice, or with "Heard wrong? Fix" in Chat. The name is remembered and sent first next time. | Jarvis gets better at your names over time. | v1.8, v1.13 |
| **Unsure hearing** | If the speech engine wasn't confident, Jarvis asks "Did you say …?" before acting. | No action from a misheard sentence. | v1.6 |
| **Mic health** | Warns when the mic is too quiet or clipping. | Explains bad hearing. | v1.6 |
| **Dictation** | "start dictation": what you say is typed where your cursor is, with spoken punctuation ("comma", "full stop", "new line"); "stop dictation" ends it. | Write emails, notes or messages by voice in any app. | v1.13 |

## 3. Jarvis's voice

| Feature | What it does | Use | Step |
|---|---|---|---|
| **Local voice (Supertonic 3, D227; Phonon 31M on weak computers, D237)** | 10 voices (F1–F5, M1–M5), on your CPU, no cloud. Supertonic: Hindi and English, Quality Fast, Balanced or Best. A weak computer (few CPU threads, little RAM, no AVX2) gets the lighter Phonon instead (English only): setup decides by itself. A short reply starts in ~0.6 s; long answers are spoken while still being written. | A fast, private voice, on any laptop. | v1.5, v1.12 |
| **Voice by voice** | "speak faster / slower / normal speed", "use a female voice", "voice F2". Undo works. | Change how it sounds without settings. | v1.11 |
| **Earcons** | Short sounds for listening, done, failed, question, stop. | "Done." isn't spoken after every volume change. | v1.5, v1.10 |
| **Repeat** | "say that again". | You missed it. | v1.7 |
| **Hindi words in Hindi** | In an English reply, Hindi song names and quoted Hindi messages are spoken by the Hindi voice (same model) and shown in English letters. | Bollywood songs and Hindi chats sound right. | F120, F126 (D156, D157) |

## 4. Controlling your desktop (instant rules, under 1 ms)

| Area | What you can say (examples) | Step |
|---|---|---|
| **Apps** | "open Chrome", "switch to Files", "close Obsidian" (asks first). Only exact installed apps: never a guess. | v1.10 |
| **Windows** | "close this window" (asks), "minimize", "maximize this", "fullscreen", "float", "pin", "what windows are open". | v1.10 |
| **Close everything** | "close everything (except X) and shut down / restart": one question, every workspace at once; never shuts down while an app asks to save; the Claude app is only hidden. | F133, F134 |
| **Workspaces** | "workspace 3", "go to an empty workspace", "move this to workspace 2". | v1.10 |
| **Follow-ups** | "open Spotify" … "close it": "it" means what Jarvis just acted on (2 minutes); "this" is the window in front. | v1.13 |
| **Media** | "play", "pause", "next song", "previous", "what's playing". | v1.10 |
| **Sound** | "volume up", "volume 40", "mute", "unmute", "mute the mic". | v1.10 |
| **Display** | "brightness up", "brightness 60", "night light on", "do not disturb on", "clear notifications". | v1.10 |
| **Connectivity** | "turn off wifi" (asks), "turn on wifi", "bluetooth on/off". | v1.10 |
| **Power** | "lock the screen", "put the computer to sleep", "shut down the computer" (asks), "restart the computer", "performance mode". "Shut down" alone asks "me or the computer?". **No-lock mode** (D188; voice or the phone's No-lock tile): the screensaver still runs, but the PC never locks by itself or sleeps for a few hours, and Jarvis closes the screensaver when it needs the screen. | v1.10; No-lock 2026-11-26 |
| **Timers and reminders** | "set a timer for 10 minutes", "remind me to call Mom at 9 pm", "wake me up at 7", "what timers do I have", "cancel all timers". Saved across restarts; a missed one fires when Jarvis starts. | v1.10 |
| **Questions about the PC** | time and date, battery, CPU temperature, RAM, disk space, uptime, IP address, Wi-Fi, Bluetooth, power profile, "what's using my CPU". | v1.10 |
| **Keys and mouse** | "copy", "paste", "select all", "new tab", "close tab", "refresh", "go back", "save", "press ctrl t", "type hello world", "click", "right click", "scroll down". | v1.10 |

## 5. Seeing your screen

| Feature | What it does | Use | Step |
|---|---|---|---|
| **What's on my screen** | Reads the window in front (OCR, on your laptop) and says what it is. | Quick summary of a window. | v1.11 |
| **Read / copy the screen** | "read this", "copy the text on the screen". When Claude reads the screen it gets all the text in reading order (a side panel stays one block). | Hear or grab text you can't select. | v1.11, F122 |
| **Read a call's chat** | "read the chat box of this meet": every message from the page itself, whole, with sender and time. | Meet / Zoom chat without OCR cut-offs. | F122 |
| **Click by name** | "click Save", "double click Report", "click the second Next". Risky words (send, delete, pay, submit …) always ask. | Click without the mouse. | v1.11 |
| **Screenshots** | "take a screenshot" (screen, window or a region you drag). Saved in `~/.jarvis/data/screenshots` and copied. | Quick captures. | v1.11 |
| **Phone app extras** | On the phone (redesigned D207: one dock with Home, Chat, the talk knob, PC, Files; a light/dark switch; one line-icon family): a "PC unreachable" banner on every page; the PC tab (a meter panel for battery, CPU, memory, heat and tasks, a mini player, your day as Today or Week, agents, the last screenshot, Lock, Sleep and No-lock); a remote of one-tap keys on Home with a grouped keypad; **Files** (browse your PC's folders, download into Download/Jarvis, send a phone file to the PC, trash with a yes); **Share to Jarvis** from any app (summarise a link, send a photo); a home-screen widget and a quick-settings tile that open Jarvis listening; an **inbox** under the bell for what happened while the app was closed (grouped by day, repeats folded, a question's own words). | Everything from the sofa or away from home. | v1.32 (D179), v1.38 (D207) |
| ~~Clipboard between the PC and the phone~~ | **Removed 2026-11-27 (D192):** the owner uses another app to connect the two devices; the Jarvis app is for controlling Jarvis and runs only while it is open (no background service). Jarvis still copies on the PC itself ("copy this", the screen's text). | | v1.32 (D179, D180), removed D192 |
| **Screen peek** | "What's happening on workspace 2?" answered in words; "send me a screenshot of workspace 2 / the Chrome window" sends the picture to your phone, where it opens full screen with Save and Share. Another workspace is captured by switching there and back in about 0.2 s. Never asks. | Check on the PC from the sofa without walking over. | v1.32 (D177) |
| **Screen agent** | When a button has no words, a search box is empty, Chrome's own share dialog is open, or a page is on a tab you opened yourself, Jarvis looks at the screen, glides the real pointer there so you see it, clicks, and checks; up to 8 steps. "Click X" tries the page, then OCR, then this. Risky clicks ask; password/bank windows are never sent; asks once after each start (setting). | "join this meet", "click on the search bar", Chrome's share chooser. | v1.30 |
| **Sonnet sees your window** | For hard questions about the screen ("solve the question on my screen"), Jarvis asks "Send a picture of … to Claude?" and sends one picture only on your yes. | Assignments, errors, diagrams. | v1.14 |
| **Coding agents and Claude Desktop** | A voice remote control for Claude Code, Codex and Antigravity's CLI (D197), each in its own terminal window (D195): "what are my agents doing", "what did Claude Code say", "open Claude Code in Jarvis", "tell it to …" (shown 3 s or read back first), stop, close, talk mode; Jarvis says when one finishes or waits for you, reads a waiting agent's question with its numbered choices and types the one you pick (D194; never a pick of its own). **Claude Desktop** (D191): "what's in Claude Desktop" reads its open chat; "ask Claude Desktop to …" types and sends your words (never while your screen is shared). | "tell Claude Code …", a job's end spoken, a Claude Desktop prompt | v1.34 |

## 6. The brains (who answers)

| Feature | What it does | Use | Step |
|---|---|---|---|
| **Instant rules** | Known command shapes are recognised in under 1 ms, no AI. | Most daily commands. | v1.10 |
| **Learned shortcuts** | When Claude answers the same sentence the same simple way 3 times, Jarvis does it instantly from then on. Listed (and removable) on the Memory page. | Jarvis gets faster with use. | v1.13 |
| **Local classifier** | While **gemma-4-e4b is loaded in LM Studio**, reworded or misheard simple commands ("could you turn it up a bit", "kill the wifi") are understood in ~0.5 s, on your GPU. Jarvis never loads the model itself. | Fast, free, offline for simple commands. | v1.15 |
| **Claude Haiku** | Everything else (questions, chat, multi-step requests) goes to Claude through your own `claude -p` login. It acts only through Jarvis's tools and the safety gate. First words ~0.8 s. | The smart part. | v1.12 |
| **Claude Sonnet** | "think step by step", "solve this", "explain this concept", or when Haiku hands it over. Says a short answer; the full worked answer opens in the answer reader beside the hover bot (it moves with the bot; resizable), formatted with real formulas (also on the Chat page and in `~/.jarvis/data/answers/`). | Hard reasoning, maths, code, assignments, study. | v1.14, D214, D216 |
| **Backup brains** | If Claude can't answer (limit, no network), **Groq** (needs a free key) or **the local model** answers instead. Never switches halfway through an answer. | Jarvis keeps working. | v1.14 |
| **Your own instructions** | `~/.jarvis/config/instructions.md` and the "Jarvis / Plain" manner setting. | Shape how it talks (can't override safety). | v1.12 |

## 7. Safety and control

| Feature | What it does | Use | Step |
|---|---|---|---|
| **One safety gate** | Every action (from rules, the classifier, or any AI) is checked, run, verified and logged in one place. | Nothing happens behind your back. | v1.9 |
| **Safety levels** | **ask** (every change asks), **task** (default: only risky things ask), **free** (fewest questions; asks before switching). Only you can change it ("set safety to ask", Safety page, `ctl level`). | Choose how careful Jarvis is. | v1.9 |
| **Always-ask actions** | Closing apps/windows, Wi-Fi off, power, unknown shell commands, risky clicks: asked every time. Dangerous ones (deleting system files, killing processes …) are never done. | Protection at every level. | v1.9–v1.11 |
| **Yes / No** | Say yes/no, click the overlay or web buttons, or `ctl yes`/`ctl no`. A question expires after 5 minutes and is bound to exactly what was asked. | Confirm safely. | v1.9 |
| **Undo** | "undo": the last change (up to 10, from the last 5 minutes). Changes that can't be undone say so. | Take it back. | v1.9, v1.11 |
| **Stop everything** | "stop everything": drops all questions, stops speech and Claude, releases the mouse. | Panic button. | v1.9 |
| **Audit log** | Every action, decision and reason (`~/.jarvis/logs/audit.jsonl`, Safety page). Argument values are never logged. | See what happened. | v1.9 |
| **Your voice only (hands-free)** | After `python run.py enrol`, a voice that isn't yours is answered but can never change anything. | A friend, a video or the TV can't control your PC. | v1.17 |
| **Super+Y for risky yes** | While music or a video plays, a spoken "yes" to a risky question is refused (it could be the video); press Super+Y or click Yes. | A video can't approve a shutdown. | v1.17 |
| **Echo protection** | On speakers, PipeWire echo cancelling while hands-free is on, plus ignoring commands that are Jarvis's own words. Your audio devices are always put back. | Jarvis doesn't answer itself. | v1.16 |

## 8. Learning and explaining

| Feature | What it does | Use | Step |
|---|---|---|---|
| **"Why did you do that?"** | Explains the last request: which brain, what it did, asked or refused. | Understand Jarvis. | v1.13 |
| **"That was wrong"** | Notes it, blocks that shortcut / classifier answer, tells Claude, offers undo. | Correct it once. | v1.13 |
| **Replay** | `python run.py replay 20`: re-decides saved requests and shows what would change (nothing is run). | Check after an update. | v1.13 |

## 9. The web UI (`python run.py ui`)

| Page | What it shows | Step |
|---|---|---|
| **Overview** | Jarvis's state (arc reactor), last exchange, today's numbers with small gauges (level switch, turns per hour, reply trend, cloud ring), response times, open questions and the latest actions, hands-free / dictation chips. | v1.8 |
| **Chat** | Typed + spoken conversation in one place; fix misheard words; Sonnet's full answers. | v1.8 |
| **Timeline** | How fast each turn was (heard, decided, first words), who answered, CSV export. | v1.8 |
| **History** | Search every saved request, "Ask again", "Wrong", export JSON. | v1.13 |
| **Memory** | Learned shortcuts (with progress and Remove) and corrected names. | v1.13 |
| **Safety** | Safety level, today's numbers and questions waiting, undo, everything Jarvis can do with its risk (filter by risk), audit log (one line per action, filter, pages). | v1.8 |
| **Settings** | Voices (with audition), hearing, your names, brains and who can answer now, Sonnet's screen picture, push-to-talk / hands-free, API keys (write-only), your name, the desktop character (pick Jarvis, Owl, Panda or Penguin), light / dark look and colours; in sections (Voice, Hearing, Brain, WhatsApp, You & keys). | v1.8–v1.19 |

Plus the **desktop overlay** (a plain orb, bottom-right: state colours, captions, Yes/No buttons, follow-up countdown, mic dot) and the **bar icon** (click = talk, middle = stop, right = open the web UI). The Auren-style character and bar panel come in **v1.18**. The web UI is in cream and chocolate, per your design, in light and dark, and its colours follow your desktop character: Jarvis, Owl, Panda or Penguin each have their own light and dark theme (Settings → You & keys, or the moon/sun button in the top bar). After an update it reloads by itself.

## 10. Looking after itself

| Feature | What it does | Step |
|---|---|---|
| **Your data in one place** | Everything in `~/.jarvis/` (settings, history, learning, logs, models); the project folder holds only code. | v1.1 |
| **Machine check** | `python run.py doctor`: 29 checks with fixes. | v1.1 |
| **Device changes** | Follows switching between buds and speakers; never opens a Bluetooth headset's mic. | v1.16 |
| **Sleep and wake** | Closes and reopens sound and brains around laptop sleep. | v1.16 |
| **Hand-run checks** | `usertests/*.py`: one per feature, changing nothing unless asked. | every step |

---

## Not built yet (planned)

| Coming | Step |
|---|---|
| The Android app, part 2 (screen, files, quick buttons, alerts with the app closed, Share to Jarvis, widget) | v1.32 |
| One-command installer, first-run wizard, HUD page, auto-start service by default | v1.29 |

Smaller gaps inside built areas (from the update logs): reading notifications ("what did I miss?"), window layouts, Bluetooth connect by device name, per-app volume, screen recording, "same for the other one".
