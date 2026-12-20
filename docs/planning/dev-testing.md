# dev-testing.md — `usertests/`: run and see any component by itself

Decision D32: the repo has a **`usertests/`** folder of standalone, human-run probe scripts — one per component, no daemon, no loop. You run `python -m usertests.tts` and *see/hear* the TTS; `python -m usertests.stt` and it records you and prints what each engine heard. Every milestone ships its usertests as part of "done".

## 1. How it differs from `tests/`
| | `tests/` (automated) | `usertests/` (you, by hand) |
|---|---|---|
| Purpose | regression safety, CI-style | **see it work / debug one part** |
| Host access | none in tier 1 (fakes) | real mic, speaker, screen, Hyprland, browser, cloud |
| Runs | `jarvis test` / `run_all.py` | `jarvis usertest <name>` or `python -m usertests.<name>` |
| Output | pass/fail counts | readable report: what happened, timings, what you should see/hear |
| Data | temp dir | **temp dir by default** (never your real learning) |

## 2. Layout (in the repo; code only)
> **Revised (v1.1–v1.2, D81):** **one file per feature, run directly** — `python usertests/stt.py`, `python usertests/tts.py`, `python usertests/foundation.py`; later `brain.py`, `hands.py`, `browser.py`, `screenshare.py`, `memory.py`, `ui.py` … Each file sets itself up (`setup.ensure_venv()`), takes `--help`, and holds that feature's checks as options (e.g. `stt.py` is live transcription with `--engine cloud|local`, `--keyterms`, `--compare`). Shared report/timer code is in `usertests/harness.py`. The tree below is the list of checks to cover, grouped the same way; each group becomes one file.
```
usertests/
├─ run.py                 menu + `--list` + `run <name>`; groups; `--all-safe` (only the harmless ones)
├─ _harness.py            shared: arg parsing, timers, report printer, temp JARVIS_HOME, dry-run guard, confirm prompts
├─ _fixtures/             tiny sample WAVs, sample pages, fake sharing list (no personal data)
├─ 01_foundation/  paths, config, logbus, doctor, data_export_import, ipc_socket
├─ 02_audio/       mic_capture, vad, aec_loopback, wake_word
├─ 03_stt/         stt_cloud, stt_local, stt_compare, stt_bias_repair, endpointing, stt_bakeoff
├─ 04_tts/         tts, tts_voices, tts_stream_interrupt, tts_cache
├─ 05_routing/     control_words, rules, fast_intent, classifier_local, interpreter, router_tiers
├─ 06_brain/       claude_brain, mcp_tools, escalate_sonnet, groq_fallback, local_llm, failover
├─ 07_safety/      policy_gate, confirmations, shell_classifier, levels_toggle, injection_corpus
├─ 08_hands/       apps, windows_workspaces, media, audio_devices, display, connectivity, power, timers,
│                  notifications, sysinfo, files, shell_run, screen_vision, ocr_click, input_uinput, undo,
│                  sysadmin, diagnostics
├─ 09_browser/     bridge_status, profiles, snapshot_ax, skill_gmail, skill_calendar, skill_drive_sheets,
│                  skill_whatsapp, skill_meet_calls, skill_youtube, skill_shopping, agent_l2, vision_l3,
│                  recipes, escalation_demo
├─ 10_screenshare/ share_state_machine, share_trace, share_picker_helper, share_acceptance
├─ 11_services/    memory, learning, proactive, emotion, research, scenes, triggers, briefing, gesture, backup
├─ 12_ui/          overlay_states, confirm_dialog, app_smoke
└─ 13_endtoend/    latency_walkthrough (the 24 examples), voice_turn (mic→speaker one turn), offline_mode
```
Each group is one file: `python usertests/<group>.py [--help]` (D81).

## 3. Rules every script follows
1. **Standalone:** imports only the component under test (+ `_harness`). Works without the daemon, other components, or the UI. If it needs a neighbour (e.g. STT needs capture) it uses that neighbour's real module directly or a `--fake` stub.
2. **No import-time side effects** in the components (existing rule) is what makes this possible.
3. **Temp data by default:** the harness sets `JARVIS_HOME` to a temp dir so nothing touches your real memory/learning ([data-and-persistence](../subsystems/data-and-persistence.md)). `--real-data` opts in, with a warning.
4. **Safe by default for anything that changes the machine:** hands/browser scripts default to **`--dry-run`** (prints the exact argv / dispatch / bridge command that *would* run). `--live` executes. Destructive or outward-facing actions (close windows, send message, delete, power, install) additionally ask `Type YES to run` and refuse without it. Messaging tests accept only `--to <test contact>` you provide; nothing is hard-coded.
5. **Readable report** in a fixed shape: `WHAT / REQUIRES / RESULT (PASS|FAIL|SKIP + reason) / TIMINGS (ms table) / WHAT YOU SHOULD SEE-HEAR / NEXT STEP`. `--json` prints the same as JSON for logging; results append to the data-dir benchmark file so progress survives reinstall.
6. **Timings everywhere** using the same stage names as [walkthrough-and-performance](../overview/walkthrough-and-performance.md), so the **[est]** numbers there get replaced by your real measurements.
7. **Preflight check first:** each script checks what it needs (mic, `grim`, Hyprland socket, LM Studio, claude login, extension connected…) and prints how to fix, instead of a traceback.
8. **No loops unless asked:** one action, one report, exit. `--repeat N` for stats; `--watch` only in the few scripts where watching live makes sense (VAD, wake word, bridge status).

## 4. What each probe does (the ones you named first)
| Script | You run | It does | You see/hear |
|---|---|---|---|
| **`04_tts/tts`** | `python -m usertests.tts` (or `--text "hello"`, `--voice F2`, `--steps 4`, `--save out.wav`, `--interactive`) | loads Supertonic, warms, synthesises text, plays it | **hears the voice**; table: model load ms, first-audio ms, total synth ms, RTF, RAM/CPU peak; saves WAV optionally |
| `04_tts/tts_voices` | `--gender male|female` | speaks the same sentence in all 5 voices of that gender | audition list (picks your default) |
| `04_tts/tts_stream_interrupt` | `--stop-after 600` | streams a long text by clause, cancels at a time/keypress | first-audio ms, stop→silence ms, no leftover audio |
| `03_stt/stt_cloud` | `python -m usertests.stt_cloud --seconds 5 [--keyterms "Rekha Verma,Gmail"]` | records mic (or `--wav file`), streams to the cloud engine | live partials, final text, per-word confidence, latency |
| `03_stt/stt_local` | `--model turbo` | same audio through local Whisper | text, latency, VRAM used |
| **`03_stt/stt_compare`** | `--seconds 5` | **one recording → cloud, local, with/without keyterms side by side** | diff of transcripts, entity highlights, latency table, saved WAV for replay |
| `03_stt/stt_bias_repair` | `--text "click sand button"` | feeds a fake transcript + a fake screen vocabulary through bias/repair/confidence gate | before→after, what the gate would ask |
| `03_stt/stt_bakeoff` | `--clips DIR` | runs every recorded clip through every engine | WER, **entity accuracy**, latency per engine (M0 decision table) |
| `02_audio/mic_capture` / `vad` / `wake_word` | `--watch` | level meter, speech/non-speech markers, wake-word hits and false-trigger count | live bars + timeline |
| `05_routing/rules` | `--say "volume 40"` | runs T0 only | which rule matched, typed action JSON, µs |
| `05_routing/classifier_local` | `--say "put chrome on the left"` | local gemma classify | token/action JSON, ms, matrix accuracy with `--matrix` |
| `05_routing/router_tiers` | `--say "<anything>"` | shows which tier would handle it and why | tier decision trace, no execution |
| `06_brain/claude_brain` | `--say "what is 2+2" [--model sonnet]` | spawns `claude -p`, sends one turn | streamed text, turn ms, token usage |
| `06_brain/mcp_tools` | `--list` / `--call volume --args '{"level":40}' ` | lists/calls MCP tools through the relay (dry-run by default) | schemas, result |
| `07_safety/policy_gate` | `--action '{...}'` or `--say "delete my files"` | classifies ALLOW/CONFIRM/DENY at each level | decision table for ask/task/free |
| `07_safety/injection_corpus` | | feeds hostile page/screen strings | must produce **zero** actions |
| `08_hands/<family>` | e.g. `python -m usertests.windows_workspaces --say "workspace 3"` | one hands family, **dry-run default**, `--live` to execute | exact dispatch/argv, then verify result and ms |
| `08_hands/screen_vision` | `--ask "what's on my screen"` | grim → local/cloud vision | image path, answer, ms |
| `08_hands/ocr_click` | `--text "Save"` | OCR + would-click coordinates (draws boxes) | annotated screenshot, matches, confidence |
| `09_browser/bridge_status` | `--watch` | lists connected browsers/profiles, heartbeat, versions | profile table, connect/disconnect log |
| `09_browser/snapshot_ax` | `--url current` | AX-tree snapshot of the front tab | ref list, size, ms |
| `09_browser/skill_*` | `--say "open email"` | one site skill, dry-run default | each step, postcondition result, escalation if triggered |
| `09_browser/escalation_demo` | `--break-skill` | forces an L1 failure to show L2→L3 hand-off | layer trace |
| **`10_screenshare/share_state_machine`** | `--target screen|window:"LM Studio"|tab [--audio] [--live]` | runs the share flow in a Meet tab | state transitions with timestamps, helper ack, verify, trace file |
| `10_screenshare/share_acceptance` | `--runs 10` | repeats the acceptance matrix ([screen-share](../subsystems/screen-share.md) §7) | pass table |
| `11_services/memory` / `learning` | `--add "my exam is Friday"` / `--list` / `--forget` | CRUD against temp (or `--real-data`) store | rows, FTS recall, migration check |
| `11_services/gesture` | `--preview` | camera + landmarks + pointer dry-run | live overlay, fps |
| `13_endtoend/voice_turn` | | mic → STT → route → (dry-run) action → TTS, **one** turn | stage timing table, what it would have done |
| `13_endtoend/latency_walkthrough` | `--examples 1-24 --repeat 10` | runs the walkthrough's examples dry-run | measured vs theoretical per stage; writes the numbers back for §3–§6 |
| `01_foundation/doctor`, `data_export_import`, `paths` | | environment checks, export/import round-trip in a temp home, proves nothing writes into the repo | pass/fail with fixes |

## 5. Harness skeleton (what `_harness.py` gives each script)
```python
from usertests._harness import Probe
probe = Probe("tts", requires=["audio_out", "supertonic_models"])      # preflight + temp JARVIS_HOME
probe.arg("--text", default="Hello, I'm Jarvis."); probe.arg("--voice", default="F2")
with probe.timed("model_load"):  engine = load_supertonic(...)
with probe.timed("first_audio"): first = engine.synth_first_clause(args.text)
probe.play(first); probe.expect("You should hear a clear female voice saying the sentence.")
probe.report()      # fixed format, --json, appends to benchmark file
```
Dangerous hands scripts add `probe.dry_or_live(action)`: dry-run prints the exact command; `--live` + `Type YES` runs it.

### WhatsApp (v1.19): `python usertests/whatsapp.py`
| Option | It does | Changes anything? |
|---|---|---|
| `--settings`, `--fold NAME` | your private settings; how a fancy-font name is compared | no |
| `--health`, `--probe` | is the extension connected; how the page is built (no message text or names) | no |
| `--groups`, `--read N`, `--check [GROUP]` | find your groups; read group N; the spoken digest as text | opens chats (marks them read) |
| `--dry-check` | the whole check: the digest, what auto mode would send or keep and why, what would be offered | nothing sent |
| `whatsapp_replay.py --save N…`, `--run [--model haiku] [--repeat 3]` | D327: keep chats as cases, then replay every point where you or Jarvis answered, each moment 3 times at its own time, and score the model (you answered, Jarvis lines then and now, quiet, held) | writes `~/.jarvis/data/whatsapp/replay/`; one Claude request a moment; nothing sent |
| `--eval-save N`, `--eval` | keep group N as a sorting case for you to mark; how often the sorter agrees (under 90 % = no auto) | writes `~/.jarvis/data/whatsapp/eval.jsonl` |
| `--send N TEXT`, `--sent`, `--mode N MODE` | one send to group N (asks y/N); today's sends; a group's mode | yes, after your y / by your choice |
| `--test-chat NAME`, `--test-probe`, `--test-dry TEXT`, `--test-send TEXT`, `--test-delete`, `--test-last`, `--test-clear`, `--test-reload` | everything on **your own test chat only** (never a community group): structure, a practice run (typed, checked, cleared), a real send and delete (asked), your newest message, empty the box, reload the extension | only in your test chat |

Automated, without WhatsApp: `tests/test_whatsapp*.py` use a fake extension and a fake Haiku; `tests/test_whatsapp_page.py` (and `tests/test_whatsapp_chats_page.py`, v1.46) runs the extension's real files on `tests/whatsapp_page/fake.html` in a headless Chrome with a throwaway profile (skipped without Chrome). The fake page doesn't imitate WhatsApp's editor, so typing several lines and clearing the box are proven on the real page (`--test-dry`).

### Website videos (v1.43, D282, D283): `python usertests/site_videos.py`
Films the website's three demo videos again from the real app, with made-up data, on a hidden sandbox desktop (a nested
Hyprland on a scratch workspace; nothing shows on your screen). Its parts are in `usertests/videos/`.
| Step | It does | Changes anything? |
|---|---|---|
| `voices` | the dialogue in Jarvis's voice (M1) and the speaker's (M5) | writes `~/.jarvis/cache/site-videos` |
| `desktop`, `bot` | film the desktop demo (OpenCode does a real task, no account) / the hover bot | the work folder only |
| `phone` | build a demo copy of the phone app for Linux, film it | the work folder; turns on Flutter's Linux target |
| `encode`, `all` | AV1 + H.264 + posters into `<work>/out`; `all` = every step | the work folder only |
| `--name NAME` | the name in the greeting, the deck, the phone and the terminal (default: `user.name` from your settings, D289) | no |
| `--install` | copy the encoded files into `site/public/video/` | yes: the website's videos |

## 6. Commands and workflow
`jarvis usertest --list` · `jarvis usertest tts --text hi` · `jarvis usertest group stt` · `jarvis usertest --all-safe` (only harmless probes: rules, policy, paths, tts, stt recording, vad) · `jarvis test` (automated tiers).
Typical debug loop: a mishear → `stt_compare` on the saved WAV → `stt_bias_repair` with that text → fix → re-run, never touching the daemon.

## 7. Definition of done (added to BLUEPRINT §10)
A component is not finished until: (1) its `usertests` script exists and passes preflight, (2) its automated unit tests exist, (3) its timings are recorded once from the probe into the benchmark file. M0 builds `_harness`, `paths`, `doctor`, `mic_capture`, `stt_cloud/local/compare/bakeoff`, `tts`, `tts_voices`, `share_trace` first.

## 7b. Approved changes (2026-11-12, D55, D65)
- **Generated action probes (D65):** the probes in `08_hands/` and the per-skill probes in `09_browser/` are not hand-written files. One generic probe, `jarvis usertest action <name> [--args …] [--live]`, reads the typed-action registry and gives every action the same dry-run/live/report behaviour; `--list` shows them by family. A hand-written probe is kept only where there is something to see or hear that the generic one cannot show (TTS, STT, VAD, wake word, screen share, OCR boxes, gesture preview, end-to-end). A new action gets its probe for free, and the folder cannot drift from the code.
- **`jarvis replay` in M2 (D65):** every turn saves its heard text, snapshot and tier decision (audio too when clips are on). `jarvis replay <turn-id>` re-runs it dry through STT (if audio exists) → route → gate and shows the difference. "That was wrong" turns add the turn to the regression set.
- **STT probes (D43, D44):** `stt_local` runs the CPU model through `sherpa-onnx` and reports RAM and real-time factor instead of VRAM; `stt_compare` is the only place both engines hear the same audio.
- **New probes:** `02_audio/mic_health`, `02_audio/speaker_verify`, `08_hands/ocr_bakeoff` (Tesseract vs RapidOCR on your screenshots, D55), `05_routing/fastpath` (shows learned entries and why a sentence did or did not qualify), `01_foundation/resume` (simulates the resume sequence).

## 8. Open items
Script naming (`usertests/` vs `manual_tests/`), whether `--all-safe` should include a spoken demo, and whether you want a small TUI menu (`jarvis usertest` with no args) or just the list.

---

## 9. Comparison — why per-component probes (added 2026-11-12)
Tags: **[doc]** your docs · **[web]** secondary · **[judgment]** mine.
| Method | Catches | Misses | Used by |
|---|---|---|---|
| Unit tests with fakes | logic regressions, layering, safety rules (Kayra: ~6,000 checks [doc]) | real mic/screen/site behaviour — Kayra's "fixes not verified live" (V1) [doc] | Kayra, Auren |
| Integration with real headless Chrome | extension page code | live sites, logged-in state | Kayra |
| **Manual standalone probes (`usertests/`)** | one component, on your machine, with timings | not automated | **Jarvis** |
| Record/replay (`jarvis replay`) | repeat a failing turn offline | needs saved audio/state | backlog |
| Eval harness (bake-offs, personal benchmark) | accuracy/latency vs alternatives | needs your recordings | Jarvis M0/M5 |
Why voice stacks need probes: latency is a **serial chain** — capture, endpointing, STT, route, tools, TTS, playback — and slowness hides in whichever stage you aren't measuring **[web]**; vendors recommend tracking p50/p95/p99 and time-to-first-word rather than averages **[web]**. Each probe reports those stage names so numbers add up to the walkthrough.
Sources: [Why home voice assistants feel slow](https://shop.zimaspace.com/blogs/tech-ai-hub/home-voice-assistant-slow-when-llm-fast) · [Voice AI latency explained](https://www.voiceaispace.com/knowledge/watch/8df1ab58-fd4a-4a4d-80a3-b7d7bc09d74a) · your `DEV_WORKFLOW.md`, `BUGS.md`
