# comparisons.md — Why each choice, why others fail (index + scorecard)

Every subsystem doc now ends with a **"Comparison"** section: why the topic matters, the options side by side, why other assistants fail at that point, best practice, and sources. This page is the map and the one-page summary. Research date: **2026-11-12** (web search; most sources are blogs, vendor pages and forum threads — **indicative, not authoritative**).

## 1. Where to read each comparison
| Topic | Doc and section | Main question answered |
|---|---|---|
| Speech-to-text, VAD, wake word, PTT vs hands-free | [stt.md §9](../subsystems/stt.md) | Which engine is accurate for an Indian accent and names? Why Whisper-only and Web Speech fail |
| Text-to-speech | [tts.md §9](../subsystems/tts.md) | Supertonic vs Kokoro vs Piper vs Kitten; why first-audio time is the real metric |
| Cloud brain, transport, agent vs classifier, **terms-of-service risk** | [brain.md §7](../subsystems/brain.md) | CLI vs API key; why agent-only assistants are slow/unreliable |
| Local brain, runtimes, intent approaches | [localbrain.md §7](../subsystems/localbrain.md) | LM Studio vs Ollama vs llama.cpp; rules vs LLM vs embeddings |
| Browser control | [browser.md §12](../subsystems/browser.md) | Macros vs agents vs AX-tree vs vision; Playwright/Browser Use/Stagehand |
| Screen sharing on Wayland | [screen-share.md §10](../subsystems/screen-share.md) | Why it breaks (portal regressions); picker vs keypresses vs vision |
| Desktop control mechanisms | [hands.md §9](../subsystems/hands.md) | Wayland tools that work vs X11 tools that silently fail |
| Safety | [safety.md §10](../subsystems/safety.md) | The "lethal trifecta"; why deterministic gates beat classifiers |
| UI toolkit | [ui.md §7](../subsystems/ui.md) | Qt Quick vs Electron/Tauri/GTK4/PySide6 (with the honest data gap) |
| Ops, config, IPC, packaging | [ops.md §11](../subsystems/ops.md) | Why daemon + thin clients, TOML, keyring |
| Where learning is stored | [data-and-persistence.md §10](../subsystems/data-and-persistence.md) | XDG vs in-repo; SQLite vs JSON |
| Testing approach | [dev-testing.md §9](../planning/dev-testing.md) | Why per-component probes |
| Latency vs industry | [walkthrough-and-performance.md §9](walkthrough-and-performance.md) | How Jarvis compares with 800 ms/500 ms targets |
| Remote access | [remote-control-future.md §9](../future/remote-control-future.md) | Tailscale vs relay vs exposing ports |
| "Jarvis" builds | [jarvis-features.md §5](../future/jarvis-features.md) | What others build; where they fall short |
| Automation breadth | [automation-catalog.md §5](../planning/automation-catalog.md) | Coverage vs Auren/Kayra/open-source |

## 2. Scorecard — Jarvis vs Auren vs Kayra vs typical open-source
Scores are **my judgment from your docs + research** (1 = weak, 5 = strong), not measurements. "Jarvis" is the *design target*, not a built system.
| Dimension | Auren | Kayra | Typical OSS (HA Assist, OVOS, Rhasspy-style) | **Jarvis (target)** | Evidence |
|---|---|---|---|---|---|
| Speed on simple commands | 2 | 4 | 2–3 | **5** | rules + cached ack; [walkthrough §9](walkthrough-and-performance.md) |
| Speech accuracy on *your* voice | 4 | 2 | 2–3 | **4** (to be proven in M0) | Kayra's logs; STT bake-off |
| Novel/multi-step tasks | 5 | 2 | 1–2 | **4–5** | agent tier |
| Browser reliability (no getting stuck) | 4 | 2 | 1 | **4** (to be proven in M5) | escalation ladder |
| Screen share | 4 | 2 | 1 | **4** (portal risks) | [screen-share §10](../subsystems/screen-share.md) |
| Breadth of OS automation | 3 | 5 | 2 | **5** | [automation-catalog](../planning/automation-catalog.md) |
| Safety | 5 | 4 | 1–2 | **5** | [safety §10](../subsystems/safety.md) |
| Offline ability | 1 | 3 | 4 | **3–4** | local tier |
| Resource use | 3 | 2 | 3 | **4** | [walkthrough §5](walkthrough-and-performance.md) |
| Maintainability | 4 | 1 | 3 | **4** (if phased) | Kayra's 66k lines |
| Persistence across reinstall | 3 | 1 | 3 | **5** | [data-and-persistence](../subsystems/data-and-persistence.md) |
| Maturity today | 4 | 3 | 4 | **0** (not built) | honest |

## 3. Ten things the research changed or sharpened
1. **Subscription CLI has a terms risk** → API-key transport is first-class (D37). Check Anthropic's current terms in M0.
2. **Whisper alone is risky for Indian-accented audio** (19 % WER and repetition loops in one small study) → local fallback is a Parakeet-vs-Whisper bake-off, and Whisper only after VAD.
3. **TEN VAD joins the bake-off** next to Silero (vendor claims faster speech-end detection).
4. **Wake word: judge by false-reject at fixed false-accept on your own hours of audio**, not by marketing.
5. **Piper is the speed alternative, Kokoro the quality alternative** to Supertonic; none independently compared on v3 — audition by ear.
6. **Screen share may be a portal/environment problem** (June 2026 regression threads) → `doctor` checks added; trace records versions (H8).
7. **The "lethal trifecta" applies to Jarvis's browser agent** → trifecta-breaking modes + always-confirm sends, not classifier trust.
8. **Browser frameworks have no trustworthy reliability ranking** → your own 20–50 task benchmark decides; AX-tree + skills + vision layers stay.
9. **Industry latency target is ~800 ms (leaders <500 ms)**; Jarvis meets it only on rules-tier commands, so acks/streaming matter everywhere else.
10. **I found no usable data on Qt Quick/Quickshell memory or Supertonic 3 quality** → both are explicit M0 measurements.

## 4. What I could not verify (so you know)
Anthropic's current legal text on subscription use · any independent head-to-head of AssemblyAI/Deepgram/Parakeet/Whisper on Indian English · Supertonic 3 quality · Qt/Quickshell idle RAM · LM Studio headless status · Playwright/Browser Use reliability · wake-word accuracy on your audio · evidence about Leon, Open Interpreter or Talon Voice (nothing usable returned).

## 5. Optimization round (2026-11-12, decisions D42–D68)
A practical review against the real machine changed several choices compared above. Each subsystem doc has a section ending in "b" with the details; the list is in [BLUEPRINT §12](BLUEPRINT.md).
| Earlier choice | Now | Why |
|---|---|---|
| Local STT on the GPU (Whisper or Parakeet) | CPU via `sherpa-onnx`, Parakeet first candidate | keeps the 8 GB GPU for the LLM; removes PyTorch |
| Two recognisers cross-checking at runtime | eval harness only | double work for little gain |
| Repair by N-best | phonetic match against vocabulary | cloud streaming likely gives no alternatives |
| Three UI stacks incl. a C++ app | one Quickshell QML tree | one codebase, no build step |
| WebSocket bridge | Native Messaging | keeps the MV3 worker alive, no open port |
| Gmail/Calendar reads through the page | Google API read lane | does not break with markup changes |
| Shell deny list decides | allowlist decides, deny list backs it | deny lists get bypassed |
| Local classifier before cloud agent | cloud agent first, classifier where logs justify | usable sooner; rules grow from real use |
| Context rollover at 80 k | ~25 k and fresh after idle | prompt cache expires in minutes |
Things in this round I could not check and marked "verify": Parakeet v3 in `sherpa-onnx`, whether the cloud STT returns alternatives, Quickshell's socket reconnect behaviour, Hyprland's no-screen-share rule for layer surfaces, refresh-token lifetime for a personal Google OAuth app.
