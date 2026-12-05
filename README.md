<div align="center">

# Jarvis

**A voice-controlled desktop assistant for Linux.**
Talk to your PC. It hears you accurately, decides what to do, does it, and answers out loud.

Omarchy · Arch · Hyprland · Wayland · PipeWire — Python 3.13 / 3.14

[Quick start](#quick-start) · [What it does](#what-it-does) · [How it works](#how-it-works) · [Status](#build-status) · [Docs](#documentation)

</div>

---

## What it does

| | |
|---|---|
| **Talk or just say "Jarvis"** | Push-to-talk (Super+Z); hands-free with a wake word is paused for now (D176). Two speech engines hear every turn (AssemblyAI + Groq Whisper); English, Hindi and Hinglish all work; Jarvis answers in English with a local voice on your CPU, chosen by setup for your computer: Supertonic 3, which says Hindi song names and messages in Hindi, or the lighter Phonon 31M on a weak laptop (English only, D237). After `python run.py enrol`, only your voice can make it change things. |
| **Controls your desktop** | Apps, windows, workspaces, keys, mouse, media, volume, brightness, Wi-Fi, Bluetooth, power, timers. It can also read the screen with OCR and click what it finds, and when words aren't enough its screen agent looks at the screen and moves the real pointer (v1.30). |
| **Fast for known commands** | Instant rules and learned shortcuts answer known commands in under a millisecond, with no cloud call. |
| **Smart for hard ones** | Claude Haiku (through your own `claude -p`) and Sonnet for questions (or Haiku, your choice; D226). In v1 Claude is the only brain (D181): Groq is built as a backup but paused, and no local model answers. |
| **Remote for coding agents** | "Open Claude Code in my site", "tell it to add dark mode", "what are my agents doing?": Jarvis starts Claude Code, Codex and Antigravity's CLI in their own terminal windows and prompts them, reads prompts back first, and says when they're done, without any model in the loop (v1.34; status: [coding-agents.md](docs/planning/coding-agents.md)). |
| **Safe by design** | Every action that changes the machine goes through one safety gate: risk class, confirmation, verification, undo and an audit log. |
| **Learns** | Sentences Claude answers the same way three times become instant. It understands "close it", "why did you do that?" and "that was wrong". |
| **Your real browser** | Opens pages in the right Chrome profile, reads them, acts on any site step by step (with a screenshot when a page doesn't react), shares your screen in Meet, and has fast skills for YouTube, Gmail, Calendar, Flipkart and more. Shopping never goes past search. Saved recipes replay without a model. |
| **Minds your day** | A daily work limit on your Work Chrome profile ("Sir, your work time is up. Now you have to study."), your work and study time for today and each of the last 7 days (study counts in any app), a study mode that asks why before it stops, focus sessions that hold everything but urgent things, a push toward your daily study goal ("no study today" for a day off), and Jarvis speaking up by itself (v1.35, v1.36): a morning greeting, welcome back with what came in, breaks, late nights, deadlines, battery, coding agents waiting for you, a weekly review. |
| **Answers you can read** | Detailed answers open in a reader beside the companion, with formulas, code boxes and tables. The Quickshell reader (being tried beside the web one) takes follow-up questions like a chat, typed or spoken into its box, and one key opens or closes it. |
| **Remembers and researches** | "Remember that …" keeps facts and dates locally; "research …" writes a sourced report; morning briefing, evening wrap-up, scenes, "why is my PC slow?", updates and a security check, your notes, files moved / renamed / converted (with undo), "who messaged me" across apps, deadlines and quizzes, the local model by voice, hand gestures. |
| **WhatsApp community assistant** | Reads your community's groups (even with WhatsApp on another workspace), tells you what needs you, and sends the replies you dictate or the text on your clipboard, only after your yes. Groups can be named by their initials ("PR team"). See [whatsapp.md](docs/subsystems/whatsapp.md). |
| **A face** | A desktop companion (Jarvis, Panda, Owl or Penguin, who act out their work and crash their head on the keyboard when something fails) plus a bar panel, and a Vue 3 web UI served by Jarvis itself (phone-ready). |
| **Your data stays yours** | Everything is saved in `~/.jarvis/`, outside this folder. Re-cloning the project never loses chats, memory or what Jarvis learned. |

Full list of features: [FEATURES](docs/FEATURES.md). How to use it: [USER-MANUAL](docs/USER-MANUAL.md).

## How it works

```
 mic ─▶ speech-to-text ─▶ brain ─▶ safety gate ─▶ hands ─▶ verify ─▶ voice
        AssemblyAI +       │         every action   desktop          Supertonic
        Groq (cloud)       │         goes here      or browser
                           ├─ instant rules          (fast path)
                           ├─ Claude Haiku           (claude -p)
                           └─ Claude Sonnet          (questions)
```

1. **Mic:** push-to-talk, or hands-free with a wake word.
2. **Speech-to-text:** cloud first, local fallback.
3. **Brain:** the orchestrator picks one brain; the router moves on to a backup when one fails.
4. **Safety gate:** the single authority for anything that changes the machine.
5. **Hands:** desktop automation (Hyprland, keys, mouse, system) or the browser.
6. **Verify, then speak:** check that it worked, then answer out loud.

Jarvis is built from two earlier projects: Auren's accurate hearing, cloud brain and browser control, and Kayra's local fast path and automations. Kayra's fragile parts were left out. It was formerly called "Kaira" (renamed 2026-11-15, D75).

## Install on another laptop (Omarchy / Arch, v1.29)

```bash
curl -fsSL https://raw.githubusercontent.com/lucifer046/JARVIS/main/install.sh | bash
```

It installs the missing system packages (asks for your password), sets up mouse and keyboard control, clones Jarvis
into `~/.local/share/jarvis`, picks the voice for that CPU, adds a `jarvis` command and starts the first-run wizard
(keys, microphone, voice, safety level). **Updates:** Jarvis checks GitHub's `main` every 6 hours and asks before
installing a new version ("update Jarvis", the About page, or `jarvis update`); a failed update goes back by itself.
To ship one: merge into `main`, raise `__version__` in `jarvis/__init__.py`, push.

## Quick start (in this folder)

Needs Python 3.13 or 3.14 on Linux. `uv` is used if installed (faster), otherwise `venv` + `pip`.

```bash
python setup.py             # once: .venv + libraries + browser control + ~/.jarvis + speech models; it picks the
                            # voice for your CPU: Supertonic 3 (383 MB, Hindi) or, on a weak one, Phonon (66 MB)
python setup.py --desktop   # once: the keyboard shortcuts (Settings -> Shortcuts), the bar panel (undo: --undo-desktop)
python setup.py --gesture   # optional: hand gestures (OpenCV + MediaPipe); then say "turn on hand gestures"
python setup.py --voice phonon   # optional: change the voice model setup picked (supertonic | phonon | auto, D237)
python run.py               # start Jarvis (on a fresh clone it runs the whole setup first)
python run.py doctor        # check the machine
python run.py ui            # open the web UI in a Chrome app window at jarvis.localhost
python run.py restart       # restart the running Jarvis so it uses updated code
python run.py first-run     # the setup wizard: keys, microphone, voice, safety level, then start (v1.29)
python run.py update        # install the newest Jarvis from GitHub (--check, --rollback; D238)
```

Super+Z = talk, Super+Z again = send. The character (bottom-right) and the bar icon show what Jarvis is doing.

<details>
<summary><strong>More commands</strong></summary>

```bash
python run.py ctl watch                  # (another terminal) every event live; ctl status | ask <text> | shutdown
python run.py ctl say Hello there        # Jarvis speaks; ctl set voice.name F2 changes the voice live
python run.py ctl ask "work space three" # desktop commands by text: "volume 40", "what's my battery" …
python run.py ctl do shell.run command="uptime"   # an action through the safety gate; ctl yes / no / undo / level / audit
python run.py enrol                      # teach Jarvis your voice for hands-free (6 sentences); --test shows scores
python run.py replay 20                  # decide your last 20 turns again and show what would change (nothing is done)
python -m eval.run --help                # eval harness: record your voice, bake-offs
```

Run-by-hand checks, one per feature (each takes `--help` and changes nothing unless asked):

```bash
python usertests/hands.py                # desktop control: dry run (--live runs safe checks and undoes them)
python usertests/screen.py --find Save   # read the focused window with OCR and find a phrase
python usertests/screen.py --look "click the Join now button"   # one screen-agent look (sends a picture to Claude; clicks nothing)
python usertests/brain.py "a question"   # ask a brain directly (--brain sonnet|groq, --brains, --show, --mcp)
python usertests/learning.py             # learned fast path, follow-ups, dictation formatting
python usertests/agents.py               # coding agents: list, --read, --show, --say; --start/--send change things
python usertests/handsfree.py --live 30  # say "Jarvis" to your mic and see it heard
python usertests/stt.py                  # live transcription; --record / --phrases measure both speech engines
python usertests/browser.py --search "python asyncio"   # the browser agent in a tab of its own (also --open, --tabs)
python usertests/browser_bench.py        # your usual web tasks, scored (results kept in ~/.jarvis/data)
python usertests/share.py                # can screen sharing work here? (--live in a test Meet)
python usertests/memory.py               # long-term memory demo (--model downloads the 23 MB memory model)
python run.py share setup                # once: let Jarvis answer the screen-share picker itself (asks first)
```

Automated tests and lint:

```bash
uv run pytest
uv run ruff check .
```
</details>

## Build status

Jarvis is built step by step, from [BUILD-ORDER](docs/overview/BUILD-ORDER.md). **v1.1 to v1.27 are done (plus the hearing upgrade); v1.30 (the screen agent) is done in code; the gesture accuracy upgrade is done (tuned on your recorded hand); v1.28 (phone access, PC side), v1.31 (the phone app, part 1), v1.33 (its redesign in the web UI's look, with its own icon) and v1.32 (the app, part 2: Settings, screen peek, Files, clipboard, Share to Jarvis, widget and tile, the inbox; your try on the phone pending) are built; next is v1.29.** Every finished step has its own log in [updates/v1](updates/v1/README.md).

| Milestone | Steps | State |
|---|---|---|
| **M0 Foundation** | v1.1 skeleton · v1.2 eval harness · v1.3 daemon and `jarvis.sock` · v1.4 web UI base | done |
| **M1 Voice** | v1.5 voice out · v1.6 voice in · v1.7 voice loop, Super+Z, overlay · v1.8 Vue web UI | done |
| **M2 Hands and brain** | v1.9 safety gate · v1.10 desktop control · v1.11 screen, undo, standby · v1.12 Claude Haiku brain · v1.13 learning | done |
| **M3 Failover** | v1.14 backup brains and router · v1.15 local classifier | done (local brain removed and Groq paused in v1.32, D181) |
| **M4 Hands-free** | v1.16 wake word · v1.17 voice-lock safety · v1.18 desktop companion | done |
| **M5 Browser and WhatsApp** | v1.19 WhatsApp assistant · hearing upgrade (two engines, Hinglish) · v1.20 browser transport · v1.21 screen-share · v1.22 browser agent · v1.23 site skills | done (screen share still to be tried in a real call) |
| **M6 Intelligence** | v1.24 long-term memory · v1.25 proactive, research, scenes · v1.26 system services · v1.27 hand gesture | all done |
| **M7 Ship** | v1.28 phone access (PC side) · v1.31, v1.33, v1.32 the phone app · v1.34 coding agents · v1.35 work limit and speaking up · v1.36 proactive part 2 · v1.37 study mode · v1.38 phone redesign 2 · v1.29 ship it · v1.30 screen agent | v1.28 done; v1.31 done (works on your phone over Wi-Fi); v1.33 done (the redesign); v1.30 done in code (live try pending); v1.32 built (your try pending); v1.34 all 4 parts built (your live checks pending); v1.35 built (your live try pending); v1.36 all 20 parts built (your voice try pending); v1.37 built (your live try pending); v1.38 built and installed (your feel-test pending); v1.29 built (install, first run, updates, doctor, HUD, About; a fresh install on another laptop pending) |

v1 is complete when v1.29 is done. Then v2 starts.

## Where things live

| Place | What | Survives deleting the project? |
|---|---|---|
| this folder | code and setup only: `setup.py`, `run.py`, `main.py`, `jarvis/`, `pyproject.toml`, `uv.lock`, `.venv/` | — |
| `~/.jarvis/config/` | `config.toml` (settings), `secrets.env` (API keys if not in the keyring), `vocab.txt` (names Jarvis must hear right) | yes |
| `~/.jarvis/data/` | chats and history, memory, learning, reports | yes |
| `~/.jarvis/logs/` | `jarvis.log`, audit log | yes |
| `~/.jarvis/backups/`, `cache/`, `models/`, `bin/` | backups, rebuildable cache, downloaded models, downloaded programs (browser control) | yes |

Set `JARVIS_HOME=/other/path` to move the whole folder. Details: [data-and-persistence](docs/subsystems/data-and-persistence.md). Secrets are never committed or logged.

## Folder layout

```
Jarvis/
├─ setup.py               one-time setup: .venv, libraries, browser control, ~/.jarvis, models
├─ run.py                 start Jarvis: python run.py (restarts itself inside .venv)
├─ main.py                main orchestrator: starts and connects every part
├─ jarvis/                the Python package
│  ├─ cli.py              all commands
│  ├─ core/               paths, config, log, events, platform (used by everything)
│  ├─ audio/  stt/  tts/  microphone, speech-to-text, text-to-speech
│  ├─ hands/              desktop control: hyprland, apps, keys/mouse, media, screen, system, timers
│  ├─ browser/            browser control (v1.20+, on hold)
│  ├─ whatsapp/           WhatsApp community assistant (separate from browser/)
│  ├─ actions/            the safety gate: registry, policy, gate (confirm / undo / audit) and the actions
│  ├─ brain/              orchestrator.py, router.py, chat_api.py + fastpath/ · local/ · claude/
│  ├─ services/           one turn = listen → decide → act (via the gate) → speak; history
│  └─ ipc/                jarvis.sock, web server, commands.py, the phone listener (phone.py, devices.py)
├─ mobile/                the Android phone app (Flutter, v1.31): see mobile/README.md
├─ ui/quickshell/         desktop companion and bar panel (QML)
├─ ui/web/                web UI: Vue 3 + Vite, built into dist/ by setup.py
├─ extension/             browser extensions (jarvis-whatsapp; jarvis-bridge is for v2)
├─ tests/                 automated tests (pytest)
├─ usertests/             run-by-hand checks, one file per feature
├─ eval/  systemd/        eval harness · service file
├─ docs/                  overview/ · subsystems/ · planning/ · future/
├─ updates/               build log, one file per finished step
├─ archive/               held code, not imported (kayra-gesture)
├─ AGENTS.md              coding rules: read before changing code
└─ pyproject.toml  requirements.txt  uv.lock
```

Imports only go one way: `core` → `audio` → `stt`, `tts` → `hands`, `browser`, `whatsapp` → `actions` → `brain` → `services` → `ipc` → `cli`. `tests/test_layering.py` enforces it.

## Documentation

| Group | Files |
|---|---|
| **Use it** | [USER-MANUAL](docs/USER-MANUAL.md) · [FEATURES](docs/FEATURES.md) |
| **Start here (developers)** | [AGENTS.md](AGENTS.md) (rules) · [BLUEPRINT](docs/overview/BLUEPRINT.md) (whole design) · [BUILD-ORDER](docs/overview/BUILD-ORDER.md) · [updates/](updates/v1/README.md) (what was built) |
| **Overview** | [decisions](docs/overview/decisions.md) (every decision) · [comparisons](docs/overview/comparisons.md) · [walkthrough-and-performance](docs/overview/walkthrough-and-performance.md) |
| **Subsystems** | [stt](docs/subsystems/stt.md) · [tts](docs/subsystems/tts.md) · [brain](docs/subsystems/brain.md) · [localbrain](docs/subsystems/localbrain.md) · [browser](docs/subsystems/browser.md) · [whatsapp](docs/subsystems/whatsapp.md) · [hands](docs/subsystems/hands.md) · [safety](docs/subsystems/safety.md) · [memory](docs/subsystems/memory.md) · [ui](docs/subsystems/ui.md) · [companion](docs/subsystems/companion.md) · [screen-share](docs/subsystems/screen-share.md) · [data-and-persistence](docs/subsystems/data-and-persistence.md) · [ops](docs/subsystems/ops.md) |
| **Planning** | [automation-catalog](docs/planning/automation-catalog.md) · [kayra-fixes-ledger](docs/planning/kayra-fixes-ledger.md) · [dev-testing](docs/planning/dev-testing.md) · [phone-app-redesign](docs/planning/phone-app-redesign.md) · [phone-app-part2](docs/planning/phone-app-part2.md) · [work-time-and-proactive](docs/planning/work-time-and-proactive.md) |
| **Future** | [backlog-ideas](docs/future/backlog-ideas.md) · [jarvis-features](docs/future/jarvis-features.md) · [remote-control-future](docs/future/remote-control-future.md) · [mobile-app-flutter](docs/future/mobile-app-flutter.md) |
| **Archive** | [kayra-gesture](archive/kayra-gesture/README.md): Kayra hand-gesture code held verbatim; integrated in v1.27 as `jarvis/services/gesture/` ([gesture.md](docs/subsystems/gesture.md)); its tests and hand model are used from here |
