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
| **Talk or just say "Jarvis"** | Push-to-talk (Super+Z) or hands-free with a wake word. After `python run.py enrol`, only your voice can make it change things. |
| **Controls your desktop** | Apps, windows, workspaces, keys, mouse, media, volume, brightness, Wi-Fi, Bluetooth, power, timers. It can also read the screen with OCR and click what it finds. |
| **Fast for known commands** | Instant rules and a local classifier answer simple requests in about half a second, with no cloud call. |
| **Smart for hard ones** | Claude Haiku (through your own `claude -p`), Sonnet for hard requests, and Groq or a local LM Studio model as backups when Claude is unavailable. |
| **Safe by design** | Every action that changes the machine goes through one safety gate: risk class, confirmation, verification, undo and an audit log. |
| **Learns** | Sentences Claude answers the same way three times become instant. It understands "close it", "why did you do that?" and "that was wrong". |
| **WhatsApp community assistant** | Reads your community's groups, tells you what needs you, and sends the replies you dictate, only after your yes. See [whatsapp.md](docs/subsystems/whatsapp.md). |
| **A face** | A desktop companion (Jarvis, Auren, Veyra or a plain orb) plus a bar panel, and a Vue 3 web UI served by Jarvis itself (phone-ready). |
| **Your data stays yours** | Everything is saved in `~/.jarvis/`, outside this folder. Re-cloning the project never loses chats, memory or what Jarvis learned. |

Full list of features: [FEATURES](docs/FEATURES.md). How to use it: [USER-MANUAL](docs/USER-MANUAL.md).

## How it works

```
 mic ─▶ speech-to-text ─▶ brain ─▶ safety gate ─▶ hands ─▶ verify ─▶ voice
        cloud, local       │         every action   desktop          Supertonic
        fallback           │         goes here      or browser
                           ├─ instant rules          (fast path)
                           ├─ local classifier       (LM Studio)
                           ├─ Claude Haiku           (claude -p)
                           └─ Claude Sonnet          (hard requests)
```

1. **Mic:** push-to-talk, or hands-free with a wake word.
2. **Speech-to-text:** cloud first, local fallback.
3. **Brain:** the orchestrator picks one brain; the router moves on to a backup when one fails.
4. **Safety gate:** the single authority for anything that changes the machine.
5. **Hands:** desktop automation (Hyprland, keys, mouse, system) or the browser.
6. **Verify, then speak:** check that it worked, then answer out loud.

Jarvis is built from two earlier projects: Auren's accurate hearing, cloud brain and browser control, and Kayra's local fast path and automations. Kayra's fragile parts were left out. It was formerly called "Kaira" (renamed 2026-11-15, D75).

## Quick start

Needs Python 3.13 or 3.14 on Linux. `uv` is used if installed (faster), otherwise `venv` + `pip`.

```bash
python setup.py             # once: .venv + libraries + ~/.jarvis + speech models (~900 MB)
python setup.py --desktop   # once: Super+Z/Y, Super+Shift+J, the bar panel (undo: --undo-desktop)
python run.py               # start Jarvis (sets itself up first if needed)
python run.py doctor        # check the machine
python run.py ui            # open the web UI in a Chrome app window at jarvis.localhost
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
python usertests/brain.py "a question"   # ask a brain directly (--brain sonnet|local|groq, --brains, --show, --mcp)
python usertests/learning.py             # learned fast path, follow-ups, dictation formatting
python usertests/classifier.py           # the local classifier's 63-case matrix on your loaded LM Studio model
python usertests/handsfree.py --live 30  # say "Jarvis" to your mic and see it heard
python usertests/stt.py                  # live transcription (also: tts, daemon, ui, foundation)
```

Automated tests and lint:

```bash
uv run pytest
uv run ruff check .
```
</details>

## Build status

Jarvis is built step by step, from [BUILD-ORDER](docs/overview/BUILD-ORDER.md). **v1.1 to v1.19 are done; v1.20 onward is not started.** Every finished step has its own log in [updates/v1](updates/v1/README.md).

| Milestone | Steps | State |
|---|---|---|
| **M0 Foundation** | v1.1 skeleton · v1.2 eval harness · v1.3 daemon and `jarvis.sock` · v1.4 web UI base | done |
| **M1 Voice** | v1.5 voice out · v1.6 voice in · v1.7 voice loop, Super+Z, overlay · v1.8 Vue web UI | done |
| **M2 Hands and brain** | v1.9 safety gate · v1.10 desktop control · v1.11 screen, undo, standby · v1.12 Claude Haiku brain · v1.13 learning | done |
| **M3 Failover** | v1.14 backup brains and router · v1.15 local classifier | done |
| **M4 Hands-free** | v1.16 wake word · v1.17 voice-lock safety · v1.18 desktop companion | done |
| **M5 Browser and WhatsApp** | v1.19 WhatsApp assistant (done) · v1.20 browser transport · v1.21 screen-share · v1.22 browser agent · v1.23 site skills | v1.19 done; the browser part is on hold until the owner says "start the browser part" |
| **M6 Intelligence** | v1.24 long-term memory · v1.25 proactive, research, scenes · v1.26 system services · v1.27 hand gesture | not started |
| **M7 Ship** | v1.28 phone and LAN access · v1.29 ship it | not started |

v1 is complete when v1.29 is done. Then v2 starts.

## Where things live

| Place | What | Survives deleting the project? |
|---|---|---|
| this folder | code and setup only: `setup.py`, `run.py`, `main.py`, `jarvis/`, `pyproject.toml`, `uv.lock`, `.venv/` | — |
| `~/.jarvis/config/` | `config.toml` (settings), `secrets.env` (API keys if not in the keyring), `vocab.txt` (names Jarvis must hear right) | yes |
| `~/.jarvis/data/` | chats and history, memory, learning, reports | yes |
| `~/.jarvis/logs/` | `jarvis.log`, audit log | yes |
| `~/.jarvis/backups/`, `cache/`, `models/` | backups, rebuildable cache, downloaded models | yes |

Set `JARVIS_HOME=/other/path` to move the whole folder. Details: [data-and-persistence](docs/subsystems/data-and-persistence.md). Secrets are never committed or logged.

## Folder layout

```
Jarvis/
├─ setup.py               one-time setup: .venv, libraries, ~/.jarvis, models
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
│  └─ ipc/                jarvis.sock, web server, commands.py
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
| **Planning** | [automation-catalog](docs/planning/automation-catalog.md) · [kayra-fixes-ledger](docs/planning/kayra-fixes-ledger.md) · [dev-testing](docs/planning/dev-testing.md) |
| **Future** | [backlog-ideas](docs/future/backlog-ideas.md) · [jarvis-features](docs/future/jarvis-features.md) · [remote-control-future](docs/future/remote-control-future.md) |
| **Archive** | [kayra-gesture](archive/kayra-gesture/README.md): Kayra hand-gesture code held verbatim, integrated in v1.27 |
