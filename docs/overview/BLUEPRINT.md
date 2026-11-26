# BLUEPRINT.md — Jarvis (Linux)

A voice-controlled desktop assistant that does anything on your PC, fast and accurately. Auren's accuracy, cloud brain and browser control + Kayra's local fast path and features, without Kayra's fragile parts. Also: **[comparisons](comparisons.md)** (why each choice, why others fail, scorecard) · [jarvis-features](../future/jarvis-features.md) · [backlog-ideas](../future/backlog-ideas.md) · [remote-control-future](../future/remote-control-future.md) · [dev-testing](../planning/dev-testing.md) · [data-and-persistence](../subsystems/data-and-persistence.md) · [walkthrough-and-performance](walkthrough-and-performance.md) (how a request flows + time/resource/accuracy budget) · [automation-catalog](../planning/automation-catalog.md) · [screen-share](../subsystems/screen-share.md) · [kayra-fixes-ledger](../planning/kayra-fixes-ledger.md). Detail per subsystem: [stt](../subsystems/stt.md) · [tts](../subsystems/tts.md) · [brain](../subsystems/brain.md) · [localbrain](../subsystems/localbrain.md) · [browser](../subsystems/browser.md) · [hands](../subsystems/hands.md) · [safety](../subsystems/safety.md) · [memory](../subsystems/memory.md) · [ui](../subsystems/ui.md) · [ops](../subsystems/ops.md) · [decisions](decisions.md).

> **Now (D181, 2026-11-26):** v1's only brain is Claude (Haiku, Sonnet for hard requests). The local classifier (T1a)
> and the local backup brain described below were removed; Groq is built but paused (`brain.groq`).

## 1. Goals (from you)
1. Accurate hearing (no more "I said X, it recorded Y"). 2. Fast on known commands. 3. Never gets stuck on browser/desktop tasks. 4. Your Kayra features kept. 5. Low resource use, GPU-accelerated UI. 6. Linux only for now.

## 2. Architecture
```
 mic ─► capture (PipeWire, own PCM) ─► [AEC] ─► VAD ─► [wake word] ─► endpointer          (hands-free only brackets)
                                              │
                         STT router: cloud streaming (primary, keyterms)  ⇄  local CPU model (fallback only)
                                              │  vocabulary bias + conservative repair + confidence gate
                                     committed utterance
                                              ▼
 T0  control words + exact fast-intent + direct rules            (<1 ms)
 T1  router ─► local classifier (gemma-4-e4b via LM Studio, ~0.4 s)  | chat | ─► cloud
 T2  Haiku 5.5 agent  (claude -p + MCP tools)                      novel / multi-step / browser
 T3  Sonnet 5.5 agent (on demand)                                  hard reasoning, assignments on screen
                                              ▼
                              typed Action  (same schema for every tier)
                                              ▼
                    SAFETY GATE  policy ALLOW/CONFIRM/DENY + level (ask/task/free) + tokens
                                              ▼
        executor ─► hands (Hyprland, apps, media, files, shell, screen/uinput)   browser layers L0–L3 ─► OBU / Jarvis Bridge
                                              ▼
                                 verify ─► undo stack ─► reply
                                              ▼
              clause streamer ─► Supertonic 3 (CPU) ─► one audio sink (epoch-cancellable) ─► speaker
 services: long-term memory · proactive · emotion/tone · deep research · scenes/briefing · gesture · diagnosis
 UI clients (Quickshell: overlay + bar panel · Web UI in the browser, D69) ◄─ jarvis.sock
```

## 3. Complete tech stack
| Layer | Choice |
|---|---|
| OS / desktop | Arch Linux (Omarchy), Hyprland (Lua dispatch 0.55+), Wayland, PipeWire |
| Language / env | Python 3.13, uv + lockfile, asyncio; ruff; tests with stub fakes |
| Audio in | PipeWire via `sounddevice`/`pw-record`, Silero VAD, openWakeWord *(to verify)*, PipeWire WebRTC echo-cancel |
| STT | AssemblyAI Universal streaming v3 + keyterms (primary, bake-off vs Deepgram Nova-3/Flux); local fallback on **CPU** via `sherpa-onnx` (Parakeet TDT 0.6B v3 first candidate, D43); faster-whisper is a bake-off reference only |
| TTS | Supertonic 3 (ONNX, CPU, 44.1 kHz, F1–F5 / M1–M5), `sounddevice` output, phrase cache |
| Cloud brain | `claude -p` stream-json, Haiku 5.5 low effort; Sonnet 5.5 on demand; MCP (`mcp` SDK, stdio) |
| Other providers | Groq (gpt-oss-120b / 20b) via `openai` SDK; Anthropic SDK optional |
| Local brain | LM Studio + gemma-4-e4b (OpenAI-compatible), local embeddings, SQLite FTS5 |
| Browser | Open Browser Use (backend A) → Jarvis Bridge MV3 + CDP (backend B); AX-tree agent; recipes |
| Desktop control | Hyprland IPC socket, `wpctl`, `playerctl`/gdbus, `nmcli`, `bluetoothctl`, `brightnessctl`, `grim`/`slurp`, `tesseract`, `evdev` uinput, `wtype`, `wl-clipboard`, XDG entries |
| Gesture | `mediapipe<1.0`, OpenCV |
| IPC | Unix sockets (JSON-lines) only (D48); Native Messaging for the browser bridge (D60) |
| UI | Minimal: Quickshell (QML) overlay + bar plugin, in-shell (D48, D74). Full: **Web UI** served by the daemon, **Vue 3 + Vite** (built to static files) + WebSocket, phone/LAN-ready (D69–D73, D85). RHI GPU rendering for Quickshell, iGPU preferred |
| Config/secrets | TOML (`tomlkit`), keyring (`secret-tool`) / 0600 `secrets.env` |
| Ops | systemd user unit, `install.sh`, `jarvis doctor`, udev rule for uinput, later rollback updater |

## 4. Repository layout (revised 2026-11-15, D78 — simple, one folder per major feature)
```
Jarvis/                       ← project folder: code + setup files only
├─ setup.py                   one-time setup: .venv, libraries, ~/.jarvis, models (stdlib only)
├─ run.py                     `python run.py` — sets up if needed, restarts inside .venv, calls main.py
├─ main.py                    main orchestrator: starts every part in order and connects them
├─ pyproject.toml  uv.lock  .venv/      Python setup (stays here; Python 3.13 or 3.14)
├─ AGENTS.md  CLAUDE.md  README.md
├─ jarvis/                    the Python package
│  ├─ cli.py                  all commands (doctor, paths, daemon, say, ui …)
│  ├─ core/                   paths, config, log, events, platform   (used by everything)
│  ├─ audio/                  mic capture, speaker output, VAD, echo cancel, wake word
│  ├─ stt/                    speech-to-text: cloud, local fallback, vocabulary + repair
│  ├─ tts/                    text-to-speech: Supertonic, clause streamer, phrase cache
│  ├─ hands/                  desktop automation: apps, windows, media, system, screen, shell
│  ├─ browser/                browser transport, agent, site skills, screen share
│  ├─ whatsapp/               WhatsApp community assistant: talks to its own extension (v1.19, D94)
│  ├─ actions/                typed Action, safety gate, executor, verify, undo
│  ├─ brain/                  who decides what to do
│  │  ├─ orchestrator.py      routes every request: fastpath → local → claude/groq; the only file the rest of Jarvis calls
│  │  ├─ fastpath/            T0: control words, exact rules, learned fast path
│  │  ├─ local/               T1a: LM Studio classifier (gemma), only while you have it loaded (v1.15)
│  │  ├─ claude/              T2/T3: Haiku + Sonnet via `claude -p`, MCP tools
│  │  ├─ router.py            which model brain answers, failover and rest times (v1.14)
│  │  └─ chat_api.py          backup brains: Groq and LM Studio through one OpenAI-style client (v1.14, D96)
│  ├─ services/               memory, proactive, research, scenes, diagnostics, gesture
│  └─ ipc/                    jarvis.sock server + Web UI HTTP/WebSocket server
├─ ui/quickshell/             overlay + slim bar panel (QML)
├─ ui/web/                    Web UI static files (HTML, htmx, Alpine, CSS)
├─ extension/jarvis-whatsapp/ WhatsApp Web extension (v1.19, D94; separate from the bridge)
├─ extension/jarvis-bridge/   browser backend B (v2)
├─ tests/                     automated tests (pytest)
├─ usertests/                 run-by-hand checks, one file per feature: `python usertests/stt.py`
├─ eval/                      benchmark harness (results go to ~/.jarvis/data/eval)
├─ systemd/  install.sh
├─ docs/                      overview/ · subsystems/ · planning/ · future/
├─ updates/                   build log: v1/v1.1.md …
└─ archive/                   held code, NOT imported (kayra-gesture)
```
Import direction (lower may never import higher; a test enforces it): `core` → `audio` → `stt`, `tts` → `hands`, `browser` → `actions` → `brain` → `services` → `ipc` → `cli`.
**The repo holds code only.** All config, chats, learning, memory, logs, backups and recordings live in **`~/.jarvis/`** (or `JARVIS_HOME`) so deleting or reinstalling the project keeps everything Jarvis learned — [data-and-persistence](../subsystems/data-and-persistence.md).
Coding rules for this layout (file size, when to split, update logs) are in [AGENTS.md](../../AGENTS.md).
Rules carried over from Kayra: layering enforced by AST tests; no import-time side effects; one authority per concern (one retry authority, one logger, one path resolver, one shutdown path); absent capability = reported unavailable, never guessed; `shell=False`, no kill-by-name.

## 5. Per-turn data flow & latency targets
rules <1 ms · local classify ~0.4 s · Haiku 1.3–3.9 s · STT final 0.3–0.8 s after key release (PTT) · first spoken word ≈ clause-level (<~1.5 s after text) · ack phrase from cache instantly · stop→silence ~200 ms. These are targets from your docs, **to be measured on your machine in M0/M1**.

## 6. Your Kayra bugs → how Jarvis prevents each
| Bug | Prevention |
|---|---|
| Mishearing, B2 "work space 5", B6 short-word targets, B7 garbled sender | own audio + keyterm bias + N-best repair + confidence gate + "short/stop-word is never a name" + workspace pattern before profile/scene |
| B9 what was said isn't logged | heard text/engine/tokens logged by default (redacted), audio clips optional |
| B1 Gmail wrong profile, B3 one-profile bridge, B5 mystery disconnect | profile registry, open in the profile that has control, heartbeat + connect/disconnect log with profile |
| B4 "close Chrome" asks forever | name windows by profile, accept "both/all/the Gmail one" |
| B8 repeated garbled open | identical command runs once per request; failure after one escalation stops with a clear message |
| Stuck on screen share / "open first result" | layered browser design with mandatory escalation L1→L2→L3, postconditions, timeouts |
| Sprawl (66k lines, 5k-line macros) | phased build, skills only when benchmark proves need, shared typed actions |
| Headless-Chrome STT fragility | no browser in the audio path |
| Docs drift | docs updated in the same change that alters behaviour; decisions.md is the log |

## 7. Resource budget (VRAM 8 GB, targets)
gemma-4-e4b resident (LM Studio) · local STT fallback on CPU (D43) · TTS and UI on CPU/iGPU · `ResourceBudget` object decides; never everything at once. Daemon RAM target well under 1.5 GB.

## 8. Privacy
Cloud STT only while key held (PTT) / while listening (hands-free, with visible indicator); `screen_to_cloud` ask/always/never; page secrets stripped; memory local; keys in keyring; private mode forces local brain + local STT.

## 9. Risks
**Claude subscription/CLI terms — checked in v1.2 (D79): personal `claude -p` use on your own plan is allowed; API-key path kept first-class ([brain §7.1](../subsystems/brain.md))** · **Wayland portal/Hyprland regressions can break screen sharing independent of our code ([screen-share §10](../subsystems/screen-share.md))** · Prompt injection / "lethal trifecta" (unsolved industry-wide; broken by code, [safety §10](../subsystems/safety.md)) · Supertonic upstream archived (pin + backup) · OBU licence/third-party dependency · Indian-accent accuracy unproven until bake-off (Parakeet vs Whisper, [stt §9](../subsystems/stt.md)) · AEC on Linux needs prototyping · local gemma agent loop weak (explicit limited mode) · `claude -p` usage limits (Groq/local failover) · Chrome version changes · wake-word choice unresearched.

## 10. Build order (each milestone is usable)
> Step-by-step version with the contents of each step: **[BUILD-ORDER.md](BUILD-ORDER.md)** (v1.1–v1.29 = M0–M7, v2 = M8). Each finished step is logged in [`updates/`](../../updates/README.md). Where this table and BUILD-ORDER.md differ, BUILD-ORDER.md wins.
| M | Deliverable |
|---|---|
| **M0** | Repo skeleton, logbus/config/paths, **eval harness**: record 100–150 utterances; STT bake-off; TTS first-audio timing; AEC prototype; VRAM measurement; **run the [kayra-fixes-ledger](../planning/kayra-fixes-ledger.md) baseline on Kayra and tick it**; capture a share-attempt trace (H1–H8, incl. portal/env/Chrome-flag checks); **confirm Anthropic's current terms for CLI use**; STT bake-off incl. Parakeet v3 vs Whisper-turbo (with VAD guard), Silero vs TEN VAD, wake-word false-accept test on your own audio; measure Qt/Quickshell idle RAM and Supertonic 3 on your CPU |
| **M1** | Push-to-talk voice loop: capture, cloud STT + local fallback, Supertonic, control words, minimal overlay orb; **text command bar, heard-text correction capture, per-turn timeline panel** ([backlog-ideas](../future/backlog-ideas.md) A) |
| **M2** | Typed actions, policy + confirmations + levels toggle, **all Kayra OS automation families A–G, L, M, N** ([automation-catalog](../planning/automation-catalog.md): apps/windows/workspaces, input + OCR click, media/audio/display, connectivity, power, timers/notifications, device questions, screen understanding, undo), T0 rules, **minimal Haiku brain (`claude -p` + grouped MCP tools) ahead of the local classifier (D65)**, learned fast path, follow-ups/pronouns, dictation mode, `jarvis replay`, verify |
| **M3** | Cloud brain completed: router + failover (Claude→Groq→local), Sonnet escalation, `<untrusted>`, prompt/snapshot, context rollover (D53); **T1a local classifier added here**, for command shapes the M2 logs show are frequent, with the smaller-model matrix test (D46) and speculative classify (D50) |
| **M4** | Hands-free: VAD, AEC (PipeWire echo-cancel sink, D58), wake word, endpointer, barge-in, echo ledger, speaker verification, follow-up window, keyed "yes" while media plays (D63); **then the desktop companion (v1.18, [companion](../subsystems/companion.md), D100): a Jarvis character + Auren/Veyra, and the bar panel** |
| **M5** | **WhatsApp community assistant first (v1.19, separate feature, [whatsapp](../subsystems/whatsapp.md), D94)**, then Browser: backend A, AX-tree L2 agent, L3 vision, **screen-share state machine ([screen-share](../subsystems/screen-share.md)) built first, with trace and acceptance test**, skills (Gmail/Drive/Sheets, WhatsApp, Meet/Zoom/Teams/Discord, YouTube, shopping), recipes, personal benchmark seeded from the ledger |
| **M6** | Intelligence: memory (SQLite), proactive, emotion, deep research, scenes/triggers/briefing/recall, diagnostics + fixes, sysadmin (updates/packages/Docker/git), files tools, one inbox, local-model control, backups, gesture (**integrate the archived Kayra code verbatim:** [archive/kayra-gesture](../../archive/kayra-gesture/README.md)), catalog families H–K, N; plan dry-run preview, background task manager, status report, defensive security check, evening wrap-up ([jarvis-features](../future/jarvis-features.md)) |
| **M7** | Web UI full pages (D69; core pages from M1, see ui.md §14), bar plugin, HUD overlay mode, persona setting, shell commands hardening, doctor, installer + first-run wizard, udev |
| **M8 (phase 2)** | Jarvis Bridge backend B, coding-agent delegation, Spotify, judge-verified sending, updater; Windows later |
| **Later (not scheduled)** | **Remote control from your phone** ([remote-control-future](../future/remote-control-future.md) — the architecture already carries `origin`, a versioned socket protocol and abstract audio sources/sinks for it), Home Assistant integration, opt-in presence/face recognition |

**Definition of done for every milestone:** each component ships (a) a standalone `usertests/` probe you can run by hand ([dev-testing](../planning/dev-testing.md)), (b) automated unit tests, (c) recorded timings.

## 11. Open questions still to settle
1. Default safety level (assumed `task`). 2. Meaning of "these 2 features for later" (assumed coding agents + Spotify). 3. Wake word phrase ("Jarvis"?) and engine. 4. Default male voice. 5. Whether Kayra's `data/` memories should be imported. 6. Repo location/name for code (assumed `~/Documents/Jarvis`, same folder).

## 12. Optimization round (2026-11-12, D42–D68)
Reviewed against the real machine (Ryzen 9, 14 GiB RAM, RTX 4060 8 GB + Radeon iGPU, Hyprland 0.56.2, Quickshell 0.3.2, Claude CLI 2.1.322). Details are in each doc's section ending in "b"; where it disagrees with older text, it wins.
| Area | Approved change | Doc |
|---|---|---|
| Resources | speech entirely on CPU through `sherpa-onnx`, no PyTorch (D43); no runtime cross-check (D44); smaller classifier model if it passes the matrix (D46); Claude process spawned at key-down, exits when idle (D47); one Quickshell UI codebase, no C++ app, no `state.json` (D48) | stt §8b, localbrain §6b, brain §6b, ui §6b |
| Speed | learned fast path (D49); speculative classify on partials (D50); token streaming + own system prompt flags (D51); earcons and templated phrase cache (D67) | localbrain §6b, stt §8b, brain §6b, tts §8b |
| Accuracy | grouped MCP tools (D52); context rollover ~25 k and fresh after idle (D53); phonetic repair and ranked keyterms (D54); OCR preprocessing + RapidOCR bake-off (D55); Google API read lane (D56); memory types, expiry, supersede, recall cap (D66) | brain §6b, stt §8b, hands §8b, browser §11b, memory |
| Reliability | suspend/resume and audio-device handling (D57); AEC through PipeWire's echo-cancel sink (D58); worker threads, loop-lag monitor, systemd watchdog and memory limits (D59); Native Messaging bridge, debugger attached on demand (D60); SQLite backup API (D61); machine facts: no `mako`, no `playerctl` (D42) | ops §9b, stt §8b, browser §11b, data §4 |
| Safety | shell allowlist (D62); keyed "yes" while media plays (D63); no-screen-share rule during shares (D64); speaker verification (D67) | safety §4/§4b, hands §8b, screen-share §3 |
| Build order | Haiku before the local classifier; follow-ups and `jarvis replay` in M2; action probes generated from the registry (D65) | §10 above, dev-testing §7b |
| Features | dictation, follow-up window, mic health, notes search, study tools, phone push (D67) | backlog-ideas §E |
**Marked for later (D45):** power-aware local model — on battery unload after idle and classify via Groq/Haiku; on AC keep resident.
**Not adopted now (D68):** corrected VRAM and RAM budgets. §7 above and walkthrough §5 still carry the old estimates; measured facts are `gemma-4-e4b` = 6.33 GB on disk and 14 GiB system RAM.
**To verify in M0 (added by this round):** Parakeet v3 under `sherpa-onnx` (speed, RAM, accuracy on your voice) · keyword-spotter false accepts · whether the cloud STT returns alternatives · Quickshell socket reconnect · no-screen-share rule on layer surfaces · Google OAuth refresh-token lifetime · RapidOCR vs Tesseract on your screenshots.
