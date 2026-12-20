# localbrain.md — Local brain (fast path + Kayra's intelligence features)

Decisions: D13 LM Studio + gemma-4-e4b as the local model; D14 keep ALL Kayra intelligence features (long-term memory, proactive, emotion/tone, deep research); D15 keep scenes + morning briefing, hand-gesture mouse, undo stack + diagnosis; **deferred**: meeting notes, form profile.

## 1. What "local brain" means in Jarvis
Everything that works **without the cloud brain**, runs in-process on your machine, and is deterministic or cheap. It is T0 + T1a in brain.md plus the always-on services. When the cloud is down, this is the assistant.

## 2. Fast path (ported from Kayra, the part that is genuinely good)
| Stage | What | Measured (Kayra docs) |
|---|---|---|
| T0a Control words | `voice_control.py`: stop / wait / hold, stop listening, sleep/wake, exit, gesture on/off, voice gender switch. Exact match on **whole committed utterance** only, never a prefix | no model, no network |
| T0b Exact fast intent | `llm_engine.fast_intent`: "pause", "next tab", "volume 40" never reach a model | ~0 ms |
| T0c Direct rules | `common.direct_tokens` for allow-listed browser/Workspace/Gmail/Calendar shapes whose whole-utterance form can't be conversation | <1 ms (was ~0.47 s) |
| T1a Local classifier ("DMM") | LM Studio `gemma-4-e4b`, ~5.6K-token few-shot prefix **cached**, thinking off (`reasoning_effort: none`), 128 max tokens, outputs allow-listed tokens only | ~0.4 s warm |
| Understanding layer | only on failure/guess/nothing-happened: model proposes commands from screen context + `CATALOG`; proposals validated by normalize + policy; never shell/plans/power/delete | ~0.5 s |
Rules that came from real bugs (keep as test-enforced invariants):
1. `self.funcs` (token allowlist) is the acceptance gate: a token with no executor is worse than none; deleting a token deletes its few-shot examples.
2. Parse each raw task against the header set **once** (prefix tokens `close`/`close window`/`close tab` double-executed otherwise).
3. Few-shot **order matters** (recency): contrastive pairs last; never slice the list; re-run the matrix test after any append (53/53 baseline).
4. Never put a placeholder like `general (query)` in the prompt; guard against it in the parser.
5. No blocking sleeps/backoff in retry paths; bounded count + budget + per-attempt timeout; terminal failure kinds not retried.
6. Mood never reaches the classifier (emotion influences, intent dominates).
7. One provider router; local-first when LM Studio is up (re-checked live, ~10 s); `CLOUD_FIRST` is the only override.

### What changes vs Kayra
- The classifier's token set becomes **typed actions shared with the cloud agent's MCP tools** (same executor), not a private `funcs` string list. T1a emits `{action, args}` JSON constrained by schema where LM Studio supports it.
- Kayra's accuracy bugs B2/B6 are fixed **upstream** in the router: workspace-N pattern before profile/scene parsing; targets of 1–2 letters or stop words are never names; confidence gate from stt.md.
- Kayra's `web_macros.py` (5,139 lines) and `common.py` (4,356 lines) are **not ported wholesale** — see browser.md/hands.md for what survives.

> **As built (v1.15, D97):** `brain/local/classifier.py` runs after T0 (control words, rules, learned) and before the model brains, only while `google/gemma-4-e4b` is **already loaded** in LM Studio (Jarvis never loads a model — your choice; checked through LM Studio's `/api/v1/models`, cached 10 s). It fills in a subset of Claude's grouped tools (apps, window, workspace, media, sound, display, connectivity, power, timer, computer_info, jarvis_voice, keyboard keys, screen describe/read/screenshot) as JSON, and every call goes through **Claude's own checks** (`brain/claude/tools.py`) and then the gate; anything else → the model brains. Measured: LM Studio does **not** reuse a cached prompt for gemma-4 here, so the prompt is short (~1 k tokens: one-line tool signatures, 36 compact examples); a JSON-schema constraint made gemma reason first (2.6–5 s), so there is none — the reply is parsed and checked in code. Two code guards: a window call narrower than "all/everything", and the screen tool without a screen word, are refused. Matrix (Kayra's 53 adapted to typed actions + 10 reworded): **63/63**, median **0.50 s**. Speculative classify (D50) on settled partials (0.25 s), used only when the final words match. "That was wrong" after a classifier answer keeps the classifier away from that sentence. The D46 smaller-model test was not run (no small model downloaded; `usertests/classifier.py --model` runs it on any loaded model). No separate `local/llm.py`: the LM Studio client is `brain/chat_api.py`.

> **Local-model control (v1.26 part 4, D161):** you can now load and unload models by voice: "which local model is loaded" (and whether it can see images), "load qwen model" (unloads the others first: an 8 GB GPU holds one 8-9B model), "unload the local model", "how fast is my local model" (`actions/local_model.py`, through LM Studio's `lms` and its server). Jarvis itself still never loads a model on its own; the classifier and the local backup brain use only `brain.local_model`, so they are off while you have another model loaded (the answer to "load …" says so).

## 2b. Local model details (D13)
| Item | Choice |
|---|---|
| Runtime | **LM Studio** server (OpenAI-compatible, `http://localhost:1234/v1`), `lms` CLI for load/unload |
| Model | `google/gemma-4-e4b` (already tuned: 12/12 interpreter cases, ~0.4 s DMM) |
| VRAM plan (RTX 4060 8 GB) | gemma-4-e4b resident; local STT fallback and TTS on CPU (D43). Never load all heavy models at once — a `ResourceBudget` object decides |
| Local vision | for "what's on my screen" without cloud (setting); thinking off (7.8 s → 1.8 s measured) |
| Embeddings | local embeddings for `semantic_match` (may only ASK, never decide) |
| Detection | live probe, blank env = unset (Kayra bug: blank `LOCAL_BASE_URL` dialled port 80) |

## 3. Kept intelligence features (D14)
| Feature | Source | Port notes |
|---|---|---|
| **Long-term memory** | `memory/conversation.py`, `memory/store.py` | JSON → move to **SQLite** (FTS5) for recall; "remember this" triggers, stable ids, delete-one/clear-all, UI. Atomic writes + backup. Local only. The cloud brain gets a short recalled-facts block per turn, not the whole store |
| **Proactive suggestions** | `services/proactive_agent.py` + `proactive_presence.py` | score = `0.30 habit + 0.25 temporal + 0.35 context + 0.10 recency − 0.5 annoyance`, threshold 0.60, context alone caps at 0.35 (screen alone can't trigger speech), 3 cooldowns + per-wording 360 min, one thread on an Event, safety gate (`speak_unprompted` holds lines during a turn, a call, standby). **Off by default**, `proactive on/off` as a control word |
| **Emotion / tone** | `intelligence/emotion_engine.py` | 8 states, lexical 0.62 / structural 0.20 / context 0.18, per-signal evidence normalisation, false-positive damping. Text-only today **because Chrome owned the audio**. In Jarvis we own PCM, so optional acoustic features (pitch/energy via lightweight DSP, not librosa) become possible later — behind a flag, off at first |
| **Deep research** | `services/deep_research.py` | keep the 6-stage pipeline (plan → search → fetch → extract → synthesize → report to `Reports/*.md`); **synthesis step runs on Sonnet (T3) when online**, local model offline; search via DuckDuckGo RAG as Kayra |
| Real-time search | `services/real_time_search.py` | DuckDuckGo RAG, streamed answer, page text treated as `<untrusted>` |

> **As built (v1.25, 2026-11-21, D138):** scenes (`actions/routines.py`, `~/.jarvis/data/scenes.json`): only instant
> commands (checked with `orchestrator.is_instant` when saved), run by the orchestrator as one rule request ("study
> mode", "run scene study"), each step through the gate in order. Morning briefing (time, events you saved for today
> and tomorrow, timers, a low battery; v1.41, D273: today's calendar events if `routines.briefing_calendar`, and the important unread mail
> of each profile in `routines.mail_profiles`), evening
> wrap-up (today's numbers + what was done most; saved as a memory so "what did we do yesterday" works). The loop in
> `services/routines.py` says them at `routines.briefing_at` / `wrapup_at` (empty = only when asked), and
> proactive alerts (battery ≤ 15 %, disk ≥ 95 %, CPU ≥ 90 °C, once an hour each) when `routines.proactive` is on (off by
> default); everything unprompted goes through `may_speak_unprompted()`. Tone: a text-only hint in the snapshot when
> the words sound frustrated or hurried (`orchestrator.tone`). Deep research (`actions/research.py`): plan (Haiku, up
> to 2 extra searches) → Google in a Jarvis tab → top 3 pages each (6K characters, secrets stripped, fenced as
> untrusted) → Sonnet writes a sourced report (`~/.jarvis/data/research/*.md`) → announced; without a model, a list of
> the pages; the Research page shows the reports (rendered line by line, never as HTML). Not built: the scored
> habit/temporal proactive suggestions and acoustic emotion (both off-by-default extras in the design), DuckDuckGo
> search (Google through your browser instead).

> **As built (v1.35, 2026-11-26, D183):** the proactive suggestions, made small. `services/proactive.py` watches the
> window in front every 30 s (`actions/day.py`: work / study / other by Chrome profile, away or not) and keeps the
> day's totals; it says at most one thing at a time: the daily work limit (`worktime.*`), then greeting, welcome back,
> repeated failures, breaks, late nights and the system warnings (`proactive.kinds`, under `routines.proactive`).
> Kayra's ideas kept: a gap between nudges, cooldowns, "not now" (learned: three in a week switch a kind off), a safe
> moment to speak, a model only to word a line (Haiku, for the greeting and the welcome). Not kept: the scored
> habit/temporal candidates and their 0.60 threshold (2,900 lines). Plan: planning/work-time-and-proactive.md.
>
> **Since v1.47 (2026-12-19, D325):** the kinds, their cooldowns and "not now" switching a kind off are gone. The
> watcher and the sensors only notice what changed; a Claude mind of its own (`services/mind.py`, Sonnet by default)
> reads a report of the moment (`services/senses.py`) and decides what to say, offer or do, and learns from your
> reactions. The work limit (`worktime.*`) is unchanged. Plan: planning/proactive-jarvis.md §0a.

## 4. Kept automation features (D15)
| Feature | Source | Port notes |
|---|---|---|
| **Scenes ("work mode") + triggers + morning briefing + recall** | `automation/workflows.py` (744 lines) | scenes = ordered typed actions run through the same policy gate; ONE `jarvis-watch` thread; briefing assembled from calendar/mail/weather via tools; spoken via `announce` rules |
| **Hand-gesture mouse** | `input/gesture/` — **archived verbatim in [archive/kayra-gesture](../../archive/kayra-gesture/README.md); integrate by swapping host imports, don't rewrite** | MediaPipe Tasks `HandLandmarker` (`mediapipe<1.0`, Kayra found 1.x SIGKILLs), One Euro filter, FSM; pointer = Hyprland `movecursor` + uinput buttons. Needs `/dev/uinput` access (udev rule in ops.md). Own threads, emits state, never touches voice state. Off by default |
| **Undo stack** | `AutomationRuntime` | last 10 actions / 5 min; "system undo"; bare "undo" stays Ctrl+Z |
| **Computer diagnosis + fixes** | `automation/diagnostics.py` (699 lines) | read-only checks first; fixes go through policy CONFIRM |
**Deferred (not selected):** meeting notes, form profile. Placeholder: skip now, revisit after browser.md.

## 5. Tech stack
| Concern | Choice |
|---|---|
| Local LLM | LM Studio + gemma-4-e4b (OpenAI-compatible) |
| Client | `openai` SDK, `max_retries=0`, per-attempt timeout via `with_options` |
| Memory DB | SQLite (stdlib `sqlite3`, FTS5), atomic backup |
| Embeddings | small local sentence-embedding model (CPU) |
| Gesture | `mediapipe<1.0`, `opencv-python`, `evdev` |
| Scheduling | single watcher thread + asyncio timers |
| Tests | Kayra tiers: unit (no host access), integration, live; DMM matrix test is a gate |

## 6. Open items
- Port plan for the typed-action schema (shared with MCP tools) — detailed in hands.md/BLUEPRINT.md.
- SQLite migration path for existing `data/conversation.json` memories (optional import).
- Confirm gemma-4-e4b structured-output support in LM Studio before relying on JSON schema.

## 6b. Approved optimizations (2026-11-12, D46, D49, D50, D65, D66)
- **Learned fast path (D49):** after the classifier or Haiku has resolved the same normalised sentence to the same action 3 times and each run verified OK, the pair is stored in `learning.db` `fastpath` and answered at T0 from then on. Only ALLOW-class actions whose meaning does not depend on context ("volume 40", "open Chrome on workspace 2"); never anything with "this/that/it", never CONFIRM-class. "That was wrong" deletes the entry. Listed and removable in the Memory screen.
- **Speculative classify (D50):** T1a runs on the latest STT partial; the result is used only when the final text is identical (stt.md §8b).
- **Smaller model test (D46):** run the 53-case matrix and the 12 interpreter cases against a 2–3 GB model. If it matches gemma-4-e4b, use it for classification and load the larger model only for local chat/vision.
- **Follow-ups (D65, M2):** conversation context keeps the last resolved target (window address, tab, file, chat) so "close it", "move it to workspace 3", "same for the other one" resolve by rule, without a model call.
- **Built after T2 (D65):** the classifier is added in M3, for command shapes the M2 logs show are frequent and not already covered by rules or the learned fast path.
- **One embedding model (D66):** a small CPU sentence-embedding model (ONNX) serves `semantic_match` and memory recall. The `nomic` model inside LM Studio is not used for this, so matching works with the local model unloaded.
- **Deferred (D45):** power-aware loading (AC = resident, battery = unload after idle and classify in the cloud). Marked for later implementation.

---

## 7. Comparison — why this local design, why others fail (research added 2026-11-12)
Tags: **[doc]** your docs · **[web]** secondary · **[judgment]** mine.

### 7.1 Why a local brain at all
Cloud-only assistants pay network + model latency on every command and die when the network or key does; local-only assistants can't plan multi-step tasks. A local tier gives **<1 ms (rules) / ~0.4 s (small model)** for the 80 % of daily commands, privacy, and an offline mode **[doc]**. Industry guides put the whole voice budget at ~800 ms (leaders <500 ms) **[web]** — impossible if every command makes a cloud agent call (1.3–3.9 s **[doc]**).

### 7.2 Intent-handling approaches compared
| Approach | Speed | Handles free wording | Handles novel tasks | Failure mode | Used by | Verdict |
|---|---|---|---|---|---|---|
| Exact rules / sentence templates | <1 ms | no | no | brittle to phrasing | Kayra T0, Home-Assistant-style intents [web] | **keep as T0** (only where whole utterance can't be conversation) |
| Small local LLM classifier (token/JSON out) | ~0.4 s | yes | no | prefix collisions, few-shot order, empty outputs [doc] | Kayra DMM | **T1a** |
| Embedding/semantic matcher | ms | partly | no | only *asks*, never decides [doc] | Kayra `semantic_match` | names/aliases only |
| Cloud agent with tools | 1.3–3.9 s/turn [doc] | yes | **yes** | slow, costly, injection surface | Auren | T2/T3 |
| Fine-tuned tiny classifier | ms | yes | no | needs training data [judgment] | — | later if logs justify |
Jarvis uses all four tiers because each fails where another succeeds. Kayra's lessons are encoded as invariants (§2): single-match parsing, few-shot ordering, no placeholder leakage, retry bounds, `funcs` as the acceptance gate.

### 7.3 Local model runtimes compared (you chose LM Studio)
- LM Studio and Ollama both run **llama.cpp** underneath on NVIDIA/AMD **[web]**; one benchmark found the speed gap on identical weights rarely exceeds **3–5 %** (older versions, treat cautiously) **[web]**.
- **Headless:** sources conflict — an older guide says LM Studio can't run headless, a 2026 post says a headless server mode (*llmster*) arrived in Jan 2026 **[web — verify]**; Ollama is usually described as the simplest headless option **[web]**.
- **Constrained output:** llama.cpp's **grammar-constrained generation** is the most direct way to force valid JSON from a small model and tends to arrive there first; LM Studio's 2026 SDK also exposes structured generation **[web]**.
- No reliable VRAM comparison found **[web]** → measure gemma-4-e4b on your 4060.
| | LM Studio | Ollama | llama.cpp `llama-server` |
|---|---|---|---|
| Setup | GUI + `lms` CLI (your current working setup [doc]) | CLI/service | manual |
| Headless/systemd | verify (llmster) | easiest | easy |
| Structured output | SDK support | yes | **grammar (GBNF)** |
| Control | medium | medium | highest |
| Verdict | **keep (D13)** | swap-in | use if JSON drift appears |
Because the app talks OpenAI-compatible HTTP, the runtime is replaceable in one config value.

### 7.4 Why the Kayra features you kept are worth their weight (honest ranking)
| Feature | Value | Cost | Note |
|---|---|---|---|
| Rules + fast intent | very high | low | speed and reliability |
| Local classifier | high | medium | needs matrix test gate |
| Long-term memory + learning | high | low-medium | survives reinstall |
| Deep research | medium | medium | could be delegated to cloud entirely |
| Proactive | medium | high (1,400-line service, tuning) | off by default, gated |
| Emotion/tone | **low** | tiny (14 µs) | cheap but marginal; keep as flag |
| Gesture | situational | medium + camera + uinput | archived, opt-in |
Recommendation: build in that order of value; don't let proactive/emotion delay M2–M5.

### 7.5 Sources
[Ollama vs LM Studio vs llama.cpp 2026](https://machinelearningmastery.com/ollama-vs-lm-studio-vs-llama-cpp-which-local-ai-runtime-should-you-use-in-2026/) · [honest 2026 comparison](https://bestllmfor.com/guides/ollama-vs-lm-studio-vs-llama-cpp-2026/) · [LM Studio vs Ollama 2026](https://www.kunalganglani.com/blog/lm-studio-vs-ollama) · [Ollama vs vLLM vs LM Studio](https://www.glukhov.org/llm-hosting/comparisons/hosting-llms-ollama-localai-jan-lmstudio-vllm-comparison/) · [Home Assistant Assist review](https://www.promptquorum.com/power-local-llm/home-assistant-assist-review) · [voice latency budget](https://soniox.com/wiki/voice-agent-latency-budget)
