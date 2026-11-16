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
7. [The brains: Claude, Sonnet, local model, backups](#7-the-brains)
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

- talking by Super+Z (or hands-free), with good hearing of names and a local fallback offline;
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
- **Cost:** commands handled by rules, learned shortcuts and the local classifier cost nothing. Claude
  turns use your Claude plan's limits (about 4.5 k tokens per request).

Before you rely on hands-free, do these once: `python run.py enrol` (your voice), and
`python usertests/handsfree.py --live 30` (does it hear your "Jarvis"?).

---

## 2. Starting and stopping

All commands are run in the Jarvis folder (`~/Documents/Jarvis`).

| What | How |
|---|---|
| First-time setup (already done on this laptop) | `python setup.py`, then `python setup.py --desktop` (adds Super+Z / Super+Y / Super+Shift+J, the bar panel and "Jarvis" in the app launcher) |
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
| Check the machine | `python run.py doctor` |
| Watch everything live | `python run.py ctl watch` (in another terminal) |

Optional before starting: open **LM Studio** and load **gemma-4-e4b** if you want the fast local
classifier and the offline backup brain. Jarvis uses it only while it is loaded.

---

## 3. Talking to Jarvis

**Push-to-talk (default):** press **Super+Z**, speak, press **Super+Z** again. The character (bottom-right)
turns to "listening", then "thinking", then speaks. Pressing Super+Z while Jarvis talks interrupts it.

**Hands-free:** say "hands free" (once). Then start each request with **"Jarvis"** or **"Hey Jarvis"**.
See [section 8](#8-hands-free-mode).

**Typing:** type in the web UI's top bar or Chat page, or run `python run.py ctl ask "volume 40"`.

**Tips for best hearing:**
- Speak normally, right after pressing the key. Short pauses are fine; the key ends the turn, not silence.
- Put names you use often in your name list (Settings → Hearing, or `~/.jarvis/config/vocab.txt`).
- If a name comes out wrong, say **"no, I said Rekha"**. It's remembered.

---

## 4. What you can say

These are understood instantly (no AI). Other wordings usually work too: the local classifier or Claude
handle them.

**Apps and windows**
- "open Chrome", "launch Files", "switch to Obsidian", "close Chrome" *(asks)*
- "close this window" *(asks)*, "minimize", "maximize this", "fullscreen", "float this", "pin this"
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

---

## 6. Safety: questions, undo, levels

Every action goes through **one safety gate**, whoever suggested it (a rule, the local model, Claude).

**Safety levels** (Safety page, "set safety to …", or `python run.py ctl level task`):
- **ask**: every change asks first. Questions about your PC never ask.
- **task** *(default)*: ordinary changes just happen; risky ones ask.
- **free**: fewest questions (switching to it asks first). Risky ones still ask.

**Always asks, at every level:** closing apps and windows, turning Wi-Fi off, sleep / shut down /
restart, shell commands that aren't known read-only ones, clicking risky words (Send, Delete, Pay …),
sending a picture of your screen to Claude. **Never done:** deleting system files, killing processes,
sudo, buying.

**Answering a question:** say yes/no, click Yes/No in the character's bubble, the bar panel or the web page, press **Super+Y** (yes),
or `python run.py ctl yes` / `ctl no`. A question lasts 5 minutes and approves exactly what was asked.

**Undo:** "undo" reverses the last change (volume, brightness, window moves, settings, Wi-Fi …).
If the last thing can't be undone (a closed window, a typed text), Jarvis says so rather than undoing
something older.

**Everything is logged:** Safety page → Audit log (what, who asked, decision, reason; never the
contents of what was typed).

---

## 7. The brains

Jarvis picks the fastest one that can answer:

1. **Control words and instant rules**: under 1 ms (sections 4 and 5).
2. **Learned shortcuts**: sentences Claude answered the same way 3 times (Memory page).
3. **Local classifier**: only while **gemma-4-e4b is loaded in LM Studio**. Reworded or misheard
   simple commands in ~0.5 s ("could you turn it up a bit", "kill the wifi").
4. **Claude Haiku**: everything else, through your `claude` login. ~1 s to the first words.
5. **Claude Sonnet**: hard requests ("think step by step", "solve this") or when Haiku hands it over.
   Jarvis says "Let me think about that.", speaks a short answer, and puts the full worked answer on
   the **Chat page** (also saved in `~/.jarvis/data/answers/`).
   - For a hard question **about your screen** ("solve the question on my screen") it asks *"Send a
     picture of … to Claude?"*: only your yes sends it (Settings → *Picture of your window*: ask /
     always / never).
6. **Backup brains**: if Claude can't answer (usage limit, no internet), **Groq** answers (add a free key
   in Settings → API keys) or **the local model** (if loaded). Settings → *Who can answer now* shows
   which are ready.

Ask **"why did you do that?"** any time to hear which brain answered and why.

---

## 8. Hands-free mode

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
- someone else's voice (or a video) → answered, but **nothing on the PC changes**, and it can't answer
  your questions. The character shrugs and says "Voice not recognised".
- `python run.py enrol --test` shows your scores. If your own voice is often "unsure", tell me and the
  threshold can be lowered.

**"Yes" while music or a video plays:** a spoken "yes" to a risky question (Wi-Fi off, shut down …) is
refused, because the video could have said it. Press **Super+Y** or click **Yes**.

---

## 9. Teaching Jarvis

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
opens in its own Chrome window (no tabs) at `http://jarvis.localhost:8765`, already logged in. Tabs at the bottom.

| Page | Use it for |
|---|---|
| Overview | Jarvis's state, last exchange, today's numbers, open questions, hands-free / dictation chips |
| Chat | Type to Jarvis; see spoken turns; fix misheard words; Sonnet's full answers |
| Timeline | Speed of every turn and who answered; export CSV |
| History | Search everything you ever asked; *Ask again*; *Wrong*; export JSON |
| Memory | Learned shortcuts (Remove) and corrected names |
| Safety | Safety level, waiting questions, undo, what Jarvis can do, audit log |
| Settings | Voice (try all 10), hearing and names, brains, screen picture, hands-free, API keys, your name |

The left rail has quick buttons: talk, stop, text-only, undo, standby, hands-free, type.

**The character** (bottom-right; drag it to any corner, scroll to resize: place and size are remembered).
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
| Character | Jarvis, Auren, Veyra or the plain orb (switches live; with "voice follows character" it also changes voice and says hello); bubble, sleep animation, calm animations, show in screen shares, fade, size, show/hide, reset place |
| Voice | the 10 voices (click = hear it), speed, quality |
| Listening | push-to-talk or hands-free, enrol your voice, follow-up seconds, speech engine |
| Brain | model, effort, manner, window pictures, safety level, who can answer now, today's numbers |
| Open | the full web UI, or straight to History, Memory or Settings |

---

## 11. Settings and where your data lives

Change settings in the web UI, by voice (voice, speed, safety level), or with
`python run.py ctl set <key> <value>`; or edit `~/.jarvis/config/config.toml` (comments are kept).

| Setting | Default | Meaning |
|---|---|---|
| `voice.name` / `speed` / `steps` | M1 / 1.0 / 4 | voice F1–F5, M1–M5; speed 0.7–1.5; quality 2 fast, 4 balanced, 8 best |
| `safety.level` | task | ask / task / free |
| `stt.engine` | auto | auto (cloud, local if it fails) / cloud / local |
| `brain.enabled` | true | any AI brain at all |
| `brain.model` / `effort` / `persona` | haiku / low / jarvis | Claude's model, effort, manner (jarvis / plain) |
| `brain.providers` | claude, groq, local | the order brains are tried |
| `brain.classifier` | true | the local classifier (when gemma is loaded) |
| `privacy.screen_to_cloud` | ask | may Sonnet see a picture of your window: ask / always / never |
| `handsfree.follow_up_s` | 6 | follow-up window (0 = off) |
| `handsfree.verify_voice`, `voice_accept`, `voice_reject` | true, 0.55, 0.40 | your-voice check and its thresholds |
| `user.name` | your login name | how Jarvis greets you |
| `ui.port`, `ui.chrome_profile` | 8765, Default | web UI port; the Chrome profile its app window opens in |
| `companion.enabled`, `companion.character` | true, jarvis | show the desktop character; which one: jarvis, auren, veyra, orb |
| `companion.bubble`, `sleep_animation`, `calm`, `voice_follows` | true, false, false, true | the bubble; breathing while asleep (~6 % CPU); calm animations; picking a character also picks its voice |
| `companion.show_in_shares` | false | screen shares and recordings see the character and bubble (off: a black box there) |
| `companion.idle_opacity`, `fade_after_s`, `sleep_after_s` | 0.45, 12, 240 | how faded it gets, and after how many quiet seconds it fades and sleeps |

**Your data** is all in **`~/.jarvis/`** (private; deleting the project folder never loses it):

| Folder | Holds |
|---|---|
| `config/` | settings, `secrets.env` (API keys, 0600), `vocab.txt` (names), `instructions.md` |
| `data/` | `turns.jsonl` (history), corrections, feedback, `learning.db` (shortcuts), timers, screenshots, Sonnet answers, `voice/owner.json` (voice signature) |
| `logs/` | `jarvis.log`, `audit.jsonl` |
| `models/` | speech, wake-word and voice-check models |

**What leaves your laptop:** your voice only while you talk (to AssemblyAI; in hands-free, only after
"Jarvis"); requests the rules can't answer (to Claude, or Groq if Claude can't); a picture of your
window only after your yes. Everything else (rules, the voice, the wake word, the voice check, OCR,
the local model) stays on the laptop.

---

## 12. Troubleshooting

| Problem | Try |
|---|---|
| The Jarvis bar icon is missing or old after an update | `python setup.py --desktop` (it restarts the Omarchy shell, which only reads plugin files when it starts), or `omarchy-restart-shell`. |
| Super+Z does nothing | Is Jarvis running (`systemctl --user status jarvis`)? The character is grey and asleep when it isn't: `systemctl --user restart jarvis`. Re-add keys: `python setup.py --desktop`. |
| It hears me wrong | Speak right after the key; add names to your list; "no, I said …"; check the mic: `python usertests/stt.py`. |
| "I can't answer that right now: …" | It says why (Claude not installed / switched off / limit reached). Settings → *Who can answer now*. |
| Claude usage limit | Load gemma in LM Studio or add a Groq key; rules and shortcuts keep working. |
| Hands-free doesn't wake | `python usertests/handsfree.py --live 30` and watch for "HEARD jarvis"; speak closer. |
| Hands-free refuses to start | It says why: a Bluetooth headset mic (switch to the laptop mic) or missing models (`python setup.py`). |
| My commands are refused in hands-free | Your voice scored as "not you": `python run.py enrol --test`; re-enrol in your usual spot. |
| Sound devices wrong after a crash | Start Jarvis once: it puts them back. Or pick your output in the sound menu. |
| Something odd happened | "why did you do that?", the History page, the Safety page's audit log, `~/.jarvis/logs/jarvis.log`. |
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
`set <key> <value>`, `handsfree [on|off]`, `fresh`, `today`, `open_ui [page=…]`, `shutdown`, `help` (lists every command).

**Hand-run checks** (`python usertests/<name>.py --help`): `stt`, `tts`, `hands`, `screen`, `brain`,
`learning`, `classifier`, `handsfree`, `companion`, `daemon`, `ui`, `foundation`, `actions`, `voice_loop`.
