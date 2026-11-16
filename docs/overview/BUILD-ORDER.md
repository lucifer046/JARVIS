# BUILD-ORDER.md — What gets built, in what order (v1 = the first full build)

This is the step-by-step version of [BLUEPRINT §10](BLUEPRINT.md). Every step is one **update**: when it is finished it gets a log file in [`updates/v1/`](../../updates/README.md) named after its number (`v1.1.md`, `v1.2.md` …).

- **v1** = the whole first build, milestones M0–M7. Steps are numbered `v1.1, v1.2, v1.3 …` in the order below.
- **v2** = phase 2 (M8). It starts only after every v1 step is done. Its steps will be `v2.1, v2.2 …`.
- **v3 and later** = the "Later (not scheduled)" items, planned when v2 is done.

**Order rules.**
1. Each step leaves Jarvis runnable and testable on its own.
2. A step only uses steps above it.
3. Web UI pages are built in the same step as the backend they show. They are not left for the end. This merges [ui.md §14](../subsystems/ui.md) into the main milestones: ui.md's own "M2/M3" labels are UI phases, and this file decides where each page lands.

**Done for every step** (BLUEPRINT §10):
- a `usertests/` probe you can run by hand ([dev-testing](../planning/dev-testing.md));
- automated tests in `tests/`;
- timings recorded;
- an update log written in `updates/v1/`.

---

## M0 — Foundation and measurements

| Step | What is built | Done when |
|---|---|---|
| **v1.1 Project skeleton** | `pyproject.toml` with `uv` and a lockfile, Python 3.13 or 3.14 (D81), ruff, pytest. Package `jarvis/` at the project root and `run.py` as the one entry point (D78). **core:** `paths` (everything under `~/.jarvis/` or `JARVIS_HOME`, created `0700`; the repo holds code only, D77), `config` (`config.toml` via `tomlkit` with defaults and atomic writes, API keys from the keyring or a `0600` `secrets.env`), `log` (one logger with subsystem tags and secret redaction, to `~/.jarvis/logs/jarvis.log`), `platform` (detect Linux, Hyprland, Wayland, PipeWire and the tools Jarvis needs). Test that enforces the layering. CLI: `python run.py version`, `paths`, `doctor`. `usertests/run.py` with the first probe. The event bus moves to v1.3, where the daemon first needs it. | `uv run pytest` passes, `python run.py doctor` prints the data folder and tool checks, the usertest runs |
| **v1.2 Eval harness and bake-offs** | `eval/` harness. Record 100–150 of your utterances (stored in the data dir, not the repo). **STT bake-off:** AssemblyAI vs Deepgram, plus a local Parakeet v3 (`sherpa-onnx`) vs Whisper-turbo reference. **VAD:** Silero vs TEN. **Wake word:** false accepts on your own audio. **TTS:** Supertonic 3 first-audio time on your CPU. **Machine:** VRAM/RAM with gemma loaded, and Quickshell idle RAM. Run the Kayra fixes-ledger baseline and capture a screen-share trace (H1–H8). **Check Anthropic's current terms for `claude -p`.** | A results report in the data dir, engine choices written into `decisions.md`, ledger ticked |
| **v1.3 Daemon and IPC** *(built: the daemon lives in `main.py`, the client is `python run.py ctl …`; `answer yes/no` moves to v1.9 with confirmations; watchdog/`Type=notify` later — see updates/v1/v1.3.md)* | Event bus (`core/events.py`, revision-numbered state). asyncio daemon `jarvis daemon` with one shutdown path, a loop-lag monitor and worker threads for blocking work (D59). `jarvis.sock`: versioned JSON-lines protocol where every request carries `origin` and an id. `jarvis-ctl` client (`talk`, `cancel`, `answer`, `set`, `ask`). Voice state machine with revision numbers. Basic systemd user unit. | `jarvis-ctl` drives fake state changes, a restart does not leave stale state, `usertests/01_foundation/ipc_socket` passes |
| **v1.4 Web UI base** *(built with aiohttp; plain JS for this first page — the real pages use Vue 3 from v1.8, D85)* | HTTP and WebSocket server in its own task inside the daemon. `/ws` sends the same events as `jarvis.sock`; `/api/*` takes commands. Per-device token auth (loopback token in a `0600` file), `Origin`/`Host` check, CSRF, strict CSP (D73). `jarvis ui` opens the browser. `/theme.css` built from the Omarchy theme. `ui/web/` holds static HTML, htmx and Alpine, all vendored. A plain state-mirror page. | The page shows live state, reconnects after a daemon restart, drops older revisions, rejects a request from the wrong origin |

## M1 — Push-to-talk voice loop

| Step | What is built | Done when |
|---|---|---|
| **v1.5 Voice out (TTS)** *(built: `sounddevice` output, 4 threads, 4 steps, silence trim + peak limit, memory + disk cache; templated phrases ("Workspace 1–10", "Volume 0–100") move to v1.10 with those commands — D86)* | `audio/sink`: one output, cancellable by epoch. `tts/supertonic` on the CPU with 10 voices. `tts/streamer` speaks clause by clause. `tts/cache` holds the phrase cache, templated phrases (D67) and earcons. | `jarvis say "…"` speaks; stopping is silent within about 200 ms; cached phrases play instantly |
| **v1.6 Voice in (STT)** *(built: `sounddevice` mic opened at key-down (~100 ms), cloud connect overlaps speech, backlog sent on connect, local Parakeet loaded only on fallback and unloaded after 10 min; keyterm ranking by corrections/screen comes in v1.13/v1.23 — D87)* | `audio/capture` (PipeWire). `stt/assemblyai` streaming with ranked keyterms. `stt/local` Parakeet via `sherpa-onnx`, used only as a fallback. `stt/router`. Warm-up starts on key-down (D47). `stt/vocab` and `stt/repair` (phonetic, D54). Confidence gate. Heard text, engine and confidence logged (Kayra bug B9). Mic health check. | A probe transcribes your voice. With cloud STT down, the local fallback answers. The log shows what was heard |
| **v1.7 Voice loop and minimal UI** *(built: Super+Z press/press-again, control words in `brain/fastpath/control.py` via `brain/orchestrator.py`, minimal overlay (own `qs` process started by the daemon) + bar widget inside the Omarchy shell, systemd notify + watchdog; Yes/No buttons arrive with confirmations in v1.9 and the slim quick-settings panel with your UI design — D88)* | Push-to-talk loop: `Super+A` → capture → STT → **control words** (stop, cancel, mute, mode) → reply → TTS. **Quickshell overlay** (Auren model, D74): mascot or orb states, bubble with live transcript, Yes/No buttons, click-through mask, drag, idle fade. **Slim bar panel:** brain mode, voice, safety level, privacy indicator, mute, and an "Open Jarvis UI" button. Both read `jarvis.sock` and run inside the Omarchy shell process if M0 confirms that works. | A full spoken turn works end to end. The overlay follows every state. The panel works while the browser is closed |
| **v1.8 Web UI core pages** *(built after v1.9: Vue 3 + Vite in `ui/web/src`, your cream + chocolate skeuomorphic design with fluid motion; pages Overview, Chat, Timeline, Safety, Settings; turn history, write-only keys, voice audition, corrections — D85, D90)* | **Home/Live:** orb, captions, last turns, indicators, confirm banner. **Chat:** typed input that is also the text command bar, with history shared with voice turns. **Timeline:** stage timings per turn and which tier ran. **Settings:** voice audition, STT/TTS, brain, safety level, keys (write-only). Heard-text correction ("No, I said …") feeds the `corrections` table. | Typing and talking share one history; each turn's timeline is visible; settings changes apply live |

## M2 — Actions, safety, desktop control, first cloud brain

| Step | What is built | Done when |
|---|---|---|
| **v1.9 Actions and safety gate** *(built before v1.8 at your request: `jarvis/actions/` registry + policy + gate + first actions (setting, notify, shell), yes/no by voice/overlay/web/ctl, undo, audit; main.py split into `services/conversation.py` + `ipc/commands.py`; the web Safety panel is plain until the Vue pages — D89)* | `actions/schema` (one typed Action for every tier), `policy` (ALLOW / CONFIRM / DENY), safety levels (ask / task / free), confirmation tokens and fingerprints, `executor`, `verify`, `undo` stack, audit log. Shell allowlist (D62). Action registry that generates its own usertests (D65). **Safety & approvals** web page. | Every action goes through one gate; a CONFIRM action asks on the overlay, the web page and by voice; undo works |
| **v1.10 Desktop control, families A–G** *(built: `jarvis/hands/` hyprland · apps · keymouse · media · system · timers + `actions/desktop.py`, `actions/system.py` (33 new actions) + T0 rules in `brain/fastpath/rules.py`; mouse through a stdlib uinput device; MPRIS via `gdbus`; per-app volume, audio-output switch, display settings, Bluetooth connect-by-name, notification reading and cancellable power timers moved to later steps — D91, updates/v1/v1.10.md)* | `hands/`: apps, windows and workspaces; input (uinput, `wtype`, clipboard); media, audio and display (`wpctl`, MPRIS, `brightnessctl`); connectivity (`nmcli`, `bluetoothctl`); power and session; timers, reminders and notifications (D42 abstraction); device questions. **T0 rules** and exact fast intents for all of them, with the workspace pattern checked before profiles and scenes (Kayra B2). | Each family's probe passes in dry-run and live; Kayra's ledger cases for these families pass |
| **v1.11 Screen understanding, undo, presence (L, M, N)** *(built: `hands/screen.py` + `actions/screen.py` with Tesseract only — the RapidOCR bake-off waits for 30 of your screenshots; "what's on my screen" reads text, picture understanding comes with the brains (v1.12/v1.15); undo = 10 actions / 5 min, irreversible ones say so; standby, speech speed/voice, "shut yourself down" — D92, updates/v1/v1.11.md)* | `grim`/`slurp` screenshots, OCR (crop, upscale, invert, RapidOCR vs Tesseract, D55), "click the word X", "what's on my screen" (local first). Undo for every family that supports it. Presence and assistant-control commands. | "Click Send" clicks the right place on your screenshots; "undo" reverses the last action |
| **v1.12 Minimal Haiku brain (T2)** *(built: `brain/claude/` agent (one warm `claude -p`, Haiku 5.5, effort low), 18 grouped tools, a stdlib MCP server relaying to `jarvis.sock` → the gate; streamed speech; persona; the API-key provider waits for a key, at your choice — D93, updates/v1/v1.12.md)* | `brain/claude`: `claude -p` stream-json with Haiku 5.5, own `--system-prompt`, `--include-partial-messages` streaming into TTS (D51). Process spawned on key-down and stopped when idle (D47). `brain/mcp_server` with 15–25 grouped tools that create the same typed Actions (D52). Persona setting. An API-key provider kept as an equal option (D37). | A novel request ("move all my browser windows to workspace 3") is planned by Haiku, passes the gate and runs; the spoken reply starts before the full text arrives |
| **v1.13 Learning and conversation** *(built: learned only from Claude turns with one unquestioned action; "it/that" = last thing acted on for 2 min; dictation formatted locally; History + Memory pages — D95)* | Learned fast path (D49), follow-ups and pronouns ("close it"), dictation mode, `jarvis replay`, "Why did you do that?" / "That was wrong". **History & logs** page, and the first version of the **Memory** page (learned fast-path entries, corrections). | A sentence repeated 3 times becomes a T0 rule and can be removed in the UI; "close it" closes the last target |

## M3 — Full cloud brain and local classifier

| Step | What is built | Done when |
|---|---|---|
| **v1.14 Brain router and failover** *(built: Claude → Groq → local through `router.py`, Groq + LM Studio in one OpenAI-style client, Sonnet with a full written answer and a picture only after your yes — D96)* | Provider router Claude → Groq → local (LM Studio), Sonnet 5.5 escalation (T3), `<untrusted>` wrapping of outside content, prompt and snapshot builder, context rollover at about 25 k tokens and a fresh start after idle (D53). | With Claude blocked, the request still completes on Groq or local; hard requests reach Sonnet |
| **v1.15 Local classifier (T1a)** *(built: only while gemma is loaded — Jarvis never loads it; Claude's tools + checks reused; short prompt, no JSON constraint; matrix 63/63, median 0.50 s; speculation on partials — D97)* | `local/llm` client for LM Studio, `local/classifier` limited to the command shapes the v1.13 logs show are frequent, Kayra's 53-case matrix, the smaller-model test (D46), speculative classify on partial transcripts (D50). | The matrix passes; known command shapes answer in about 0.4 s without the cloud |

## M4 — Hands-free and the desktop companion

| Step | What is built | Done when |
|---|---|---|
| **v1.16 Hands-free core** *(built: "Jarvis"/"Hey Jarvis" with the sherpa spotter restarted per speech onset, Silero VAD, 0.7 s endpoint, echo canceller only on speakers and always restored, echo ledger, barge-in, device changes and sleep/wake — D98; your own-voice test pending)* | `audio/vad` (the winner from v1.2), AEC through PipeWire's echo-cancel sink (D58), `audio/wake` (the winning engine and phrase), endpointer, barge-in (talk over Jarvis to stop it), echo ledger, suspend/resume and headset hot-plug (D57). | "Jarvis, …" works with music playing; Jarvis does not hear its own voice; it recovers after suspend |
| **v1.17 Hands-free safety and comfort** *(built: TitaNet speaker check after `python run.py enrol` — other voices answered but never act; spoken yes refused for risky questions while media plays, Super+Y instead; 6 s follow-up; overlay countdown, hint and mic dot — D99; your enrolment and voice test pending)* | Speaker verification (only your voice triggers actions), follow-up window (5–8 s), key-only "yes" while media plays (D63), overlay indicators for the follow-up countdown and an unrecognised speaker. | Another person's voice cannot trigger an action; a confirmation can't be answered by audio from a video |
| **v1.18 Desktop companion: Jarvis character + bar panel** *(added 2026-11-16, D100: the Auren-style desktop UI)* | Design in [companion.md](../subsystems/companion.md). Port Auren's mascot overlay and bar panel (MIT, the owner's own project) to `jarvis.sock`: a **new Jarvis character** (owner picks from shown ideas) plus Auren and Veyra (and the plain orb) as choices; a pose for every Jarvis state incl. hands-free, follow-up, voice not recognised, dictation, standby; drag / resize / remembered place, fade and sleep; bar icon + panel (Home, Character, Voice, Listening, Brain, Open) with Omarchy panel keys; an **"Open full web UI" button** that opens it in Chrome (app window) at **`http://jarvis.localhost:8765`** instead of `127.0.0.1`. **The builder asks the owner every open question and shows the character before building all poses (companion.md §0, §10).** | The owner picked the character; every state has a pose; characters switch live; the panel's switches work; works with the browser closed; memory and CPU within budget |

## M5 — WhatsApp assistant, browser and screen share

| Step | What is built | Done when |
|---|---|---|
| **v1.19 WhatsApp community assistant** *(added 2026-11-16, D94; a separate, independent feature with its own extension — not the browser bridge below. Built 2026-11-17 in 8 parts, D103–D110: reading and sorting; the spoken digest; replies in your words or written by Jarvis (funny/contextual), always read back and sent on your yes; deleting your own last message; modes off/read/draft/auto with limits and a 10 s countdown; "stop WhatsApp"; learning from corrections; deadline reminders; checks by themselves (off by default); injection, boundary and fake-page tests. Sending and deleting checked live; draft/auto, written replies, reminders and periodic checks pending your live try)* | Design in [whatsapp.md](../subsystems/whatsapp.md). Own Chrome extension `extension/jarvis-whatsapp/` (WhatsApp Web, Chrome Profile 1) and package `jarvis/whatsapp/`; beta scope = **one community** the owner picks in the web UI (name stored only in `~/.jarvis/config/`, never in the repo; exact then font-insensitive matching, confirmed by read-back). "Check my WhatsApp": read 50–100 messages per group → Claude Haiku sorts needs-you / can-answer / updates → short spoken digest → "what should I send?" loop (grammar fixed, same language as the message, read back, sent as a quoted reply, checked). Modes per group read → draft → auto with strict limits; every send through the gate; community boundary enforced in the extension and the daemon. Add-ons chosen by the owner from whatsapp.md §11. **The builder asks the owner every open question first (whatsapp.md §0, §14).** | The owner's community is set up from the web UI; a real check gives a correct digest; the needs-you loop sends a reply the owner dictated; nothing outside the community can be read or sent to; injection and boundary tests pass; the read-only beta has run |
| **v1.20 Browser transport and profiles** | `browser/transport_obu` (backend A), profile registry for Chrome, Chromium and Brave with several Chrome profiles, heartbeat and connect/disconnect log (Kayra B1, B3, B5), accessibility-tree snapshot, page-secret stripping. Windows named by profile (B4). | Jarvis lists your profiles, opens a URL in the right one, logs disconnects |
| **v1.21 Screen-share state machine** | The [screen-share](../subsystems/screen-share.md) state machine with observation at every step, escalation ladder, 25 s budget, trace, portal/env/Chrome-flag checks (H8), and no-screen-share marking of the overlay (D64). Meet first. | The live acceptance test passes on Meet; a failure gives a trace instead of hanging |
| **v1.22 Browser agent L2 and L3** | Generic accessibility-tree agent (L2) and vision fallback (L3), anti-stuck rules with forced escalation L1 → L2 → L3, postconditions and timeouts. | "Open the first result" works on unfamiliar sites; a stall escalates instead of looping |
| **v1.23 Site skills and recipes** | L1 skills for Gmail, Calendar, Drive, Docs and Sheets, WhatsApp, Meet, Zoom, Teams and Discord, YouTube, Amazon and Flipkart. Google API read lane (D56). Recipes (learned site flows). A personal benchmark seeded from the ledger. **Screen & browser** web page (annotated screenshot, driven page, share trace). | The benchmark passes; sending anything always asks first (D24) |

## M6 — Intelligence and services

| Step | What is built | Done when |
|---|---|---|
| **v1.24 Long-term memory** | `services/memory` (SQLite with typed memories, expiry, supersede-not-duplicate, recall cap of 5) and one small CPU embedding model (D66). Full **Memory** page. Optional one-time import of Kayra's data. | "Remember that …" is recalled later; memories can be edited and deleted in the UI |
| **v1.25 Proactive, research, scenes** | Proactive alerts, emotion and tone, deep research with the **Research** page, scenes, triggers, morning briefing, evening wrap-up, recall. | A briefing runs on schedule; a research report renders in the UI |
| **v1.26 System services** | Diagnostics and fixes, sysadmin (updates, packages, Docker, git), file tools (family H), local notes search, study tools, one inbox, local-model control, SQLite backups (D61), background task manager with the **Tasks** page, plan dry-run preview, status report, defensive security check, **Diagnostics** page, KDE Connect and phone push (ntfy/Telegram). | "Why is my PC slow?" gives a real diagnosis; long tasks show in Tasks and can be cancelled |
| **v1.27 Hand gesture** | Integrate [archive/kayra-gesture](../../archive/kayra-gesture/README.md) by swapping its six host imports only. Control words for camera on/off, `[gesture]` config, camera indicator, usertest. | Kayra's four gesture tests pass unchanged; gestures move the pointer |

## M7 — Phone access, polish, install

| Step | What is built | Done when |
|---|---|---|
| **v1.28 Phone and LAN access (D71)** | `ui.remote = lan / tailscale`, QR pairing, hashed device tokens, revoke, HTTPS, PWA install, a phone layout, the **Devices** page, and a rule that only a trusted device can confirm the riskiest actions. | Your phone pairs, chats, gets confirmations; a revoked phone is locked out |
| **v1.29 Ship it** | **HUD page** (`/hud`, arc-reactor orb and tiles, D72), Updates/About page, hardened shell commands, full `jarvis doctor`, `install.sh` with the udev rule for uinput, `jarvis first-run` wizard (doctor → mic test → accent calibration → voice → safety level → Kayra import), systemd watchdog and memory limits. | A fresh install on a clean user account works with one command and the wizard. **v1 complete** |

---

## v2 — Phase 2 (starts after v1.29)
M8: Jarvis Bridge browser backend B (Native Messaging, D60), coding-agent delegation (Claude Code/Codex) with live output on the Tasks page, Spotify, judge-verified sending in hands-free mode, updater with rollback, Automations & skills editor page, mascot ports to the web. The exact `v2.x` steps are written when v1 is done.

## v3 and later — not scheduled
Off-network remote control ([remote-control-future](../future/remote-control-future.md)), Home Assistant, opt-in presence/face recognition, power-aware local model (D45), Windows support, the ranked backlog ([backlog-ideas §B](../future/backlog-ideas.md)).

## Milestone → step map
| Milestone | Steps |
|---|---|
| M0 | v1.1 – v1.4 |
| M1 | v1.5 – v1.8 |
| M2 | v1.9 – v1.13 |
| M3 | v1.14 – v1.15 |
| M4 | v1.16 – v1.18 |
| M5 | v1.19 – v1.23 |
| M6 | v1.24 – v1.27 |
| M7 | v1.28 – v1.29 |
| M8 | v2 |
