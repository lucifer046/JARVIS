# walkthrough-and-performance.md — What happens when you ask Jarvis something, how long it takes, how accurate it is, what it costs

**Read this first.** Nothing here was measured on Jarvis (it doesn't exist yet). Every number is **theoretical**, built by adding stage latencies taken from your own docs. Each constant carries a source tag:
- **[doc]** measured by you in Auren/Kayra logs or docs · **[vendor]** a vendor/benchmark claim · **[est]** my engineering estimate, no data behind it · **[target]** a goal, not a result.
M0 (BLUEPRINT §10) replaces every **[est]** with a measurement on your machine (Ryzen 9 8945HS, RTX 4060 8 GB). Until then treat totals as ±40 %.

Time zero = **the moment you stop speaking** (push-to-talk: key release). Hands-free adds ~+0.4 s (see §1).

---

## 1. Latency constants (the building blocks)

### 1.1 Hearing
| Stage | Typical | Range | Tag |
|---|---|---|---|
| PTT key release → final text (cloud streaming, ForceEndpoint) | **450 ms** | 300–800 | [doc] Auren `heard_s` 0.3–0.8 s |
| Hands-free extra: VAD silence + two-signal endpoint (short command) | **+420 ms** | 420–1400 | [doc] Kayra `fastEndpointMs 420`, grace 1400 |
| Wake-word detect | +100 ms | 50–250 | [est] openWakeWord not researched |
| Local STT fallback (faster-whisper large-v3-turbo, GPU, ~3 s clip) | 600 ms | 400–1000 | [est] unverified, accent accuracy unknown |
| Vocabulary bias + repair + confidence gate | 10 ms | 5–30 | [est] |

### 1.2 Deciding (the router)
| Tier | Typical | Range | Tag |
|---|---|---|---|
| **T0** control words / exact fast-intent / direct rules | **1 ms** | <1–2 | [doc] Kayra "<1 ms" |
| **T1a** local classifier (gemma-4-e4b, cached prompt) | **400 ms** | 300–600 | [doc] Kayra "~0.4 s warm" |
| Understanding layer (only after a miss) | 500 ms | 400–800 | [doc] Kayra ~0.5 s |
| T1b Haiku classify (local model down) | 1200 ms | 800–2000 | [est] from Groq DMM 1.7–2.0 s [doc] |
| **T2** Haiku agent turn (thinking on, low effort) | **2500 ms** | 1300–3900 | [doc] Auren `think_s` 1.3–3.9 s |
| First chat token, Haiku | 1300 ms | 800–3000 | [est] |
| First chat token, local gemma | 400 ms | 300–700 | [doc-ish] same as classify |
| **T3** Sonnet escalation (vision/reasoning, low effort) | **8000 ms** | 4000–25000 | [est] no data at all |
| Page-agent step, local model | 700–1400 ms | | [doc] Kayra bench |

### 1.3 Gate, resolve, act, verify
| Stage | Typical | Range | Tag |
|---|---|---|---|
| Safety gate + target resolve (incl. Hyprland query) | 10 ms | 3–30 | [est] |
| Hyprland IPC action (focus/move/close/workspace) | 5 ms | 2–20 | [est] |
| CLI tool (`wpctl`, `brightnessctl`, `nmcli`, `playerctl`) | 30 ms | 15–150 | [est] |
| sysfs / `psutil` read (battery, RAM…) | 1 ms | | [doc] "~1 ms" Kayra telemetry |
| SQLite memory read/write | 5 ms | | [est] |
| App focus (already running) | 30 ms | | [est] |
| App launch + wait for window | 1000 ms | 400–2500 | [est] (Kayra once waited 8 s on a mis-detected window) |
| Verify poll (window/state re-read) | 150 ms | 100–300 | [doc] Kayra polls 0.1–0.2 s |
| `grim` screenshot | 100 ms | 60–200 | [est] |
| Tesseract OCR (focused monitor) | 600 ms | 300–1500 | [est] |
| Local vision "what's on screen" (thinking off) | 1800 ms | | [doc] Kayra 7.8 s → 1.8 s |
| Cloud vision (Haiku + image) | 2500 ms | 1500–4000 | [est] |
| Browser bridge command | 80 ms | 30–300 | [est] |
| Wait for a web page to be ready (Gmail/Sheets) | 2500 ms | 1000–6000 | [est] |
| WhatsApp `chat.search` settle | 600 ms | 350–1600 | [doc] Kayra hold 350 ms, cap 1.6 s |
| Local summarize of page text | 2100 ms | | [doc] Kayra 10.1 s → 2.1 s |
| Full computer diagnosis + AI summary | 16500 ms | | [doc] Kayra measured |

### 1.4 Speaking
| Stage | Typical | Range | Tag |
|---|---|---|---|
| Ack from **phrase cache** ("Done.", "On it.") | **40 ms** | 20–80 | [est] |
| First audio of a freshly synthesised clause (Supertonic 3, CPU) | **500 ms** | 300–900 | [est] from Picovoice core-hour 0.52× [vendor, Supertonic 2] |
| Model warm start (boot) | 700 ms | | [doc] Auren log |
| Clause streaming benefit | 6.9 s → 1.4 s to first word | | [doc] Kayra (Kokoro; includes LLM time) |

**Perceived-latency rule:** Jarvis plays a cached ack at ≈ (hearing + route + 40 ms) while the action is still running, so for slow tasks you hear "On it." at ~0.5–1.0 s even if the result takes 10 s.

---

## 2. The universal pipeline (what the backend does for EVERY request)

```
 you speak ─► [1] capture + VAD (+AEC, wake word if hands-free)
          ─► [2] STT router: cloud streaming (keyterms)  ⇄  local CPU model (fallback only, D43)
          ─► [3] vocab bias · repair · confidence gate      ── low confidence on a name? → ASK ("Did you mean X?")
          ─► [4] committed utterance
          ─► [5] T0: control words → fast-intent → direct rules ──── hit? ─► typed Action
                     │ miss
          ─► [6] router decides a tier:
                     simple known intent ........ T1a local classifier (LM Studio gemma) ──► typed Action
                                                   (local down → T1b Haiku with cached few-shot)
                     chat / question ............ local gemma (offline) or Haiku (online)
                     novel · multi-step · browser  T2 Haiku agent loop (claude -p + MCP tools)
                     hard reasoning / assignment . T3 Sonnet (separate process, screenshot hand-off)
          ─► [7] typed Action ─► SAFETY GATE (ALLOW / CONFIRM / DENY, level ask/task/free, tokens)
                     CONFIRM ─► speak the question ─► your yes/no (daemon parses it, no LLM) ─► continue
                     DENY    ─► refuse with reason
          ─► [8] resolver (exact identity; ambiguous → "Which one?")
          ─► [9] executor → hands (Hyprland, CLI tools, uinput) / browser layers L1→L2→L3 / services
          ─► [10] VERIFY (re-read state) ─► undo stack push
          ─► [11] reply text ─► clause streamer ─► Supertonic ─► speaker (epoch-cancellable)
 (parallel, always) UI state feed · audit log · per-turn timing log · memory/proactive services
```
**Total time ≈ [1–3 hearing] + [5–6 deciding] + [7–8 gate] + [9 act] + [10 verify] + [11 first audio]**, with the ack overlapping [9].

Who decides what, in one line each:
- **Rules** decide when the whole sentence is a known command (cheapest, exact).
- **Local AI (gemma)** decides when it's a known *kind* of command with free wording or a casual question; also the offline brain.
- **Cloud AI (Haiku)** decides when the task is open-ended, multi-step, browser-heavy or needs web/page reasoning; it calls the same typed tools.
- **Sonnet** only when reasoning/vision is hard (your assignments, "think harder").
- **Code, never an AI, decides** whether an action is allowed.

---

## 3. Walkthrough: 24 things you'd actually ask

Format: **You say → tier → backend steps → time (typical, range) → what you hear.** Times assume push-to-talk and cloud STT; "HF" = add ~0.4 s for hands-free. Sums are shown so you can audit them.

### Group A — instant commands (rules, no AI)
**1. "Volume 40"** → T0 direct rule.
`STT 450 + repair 10 + rule 1 + gate 10 + wpctl 30 + verify 30` = **~530 ms** to action. Ack "Done." from cache at ~0.55 s (synthesised short reply ≈ 1.0 s). Range 0.4–1.1 s. HF ≈ 0.95 s.

**2. "Go to workspace 5" / "move this to workspace 2"** → T0. (Pattern runs **before** profile/scene parsing — fixes your B2.)
`450 + 10 + 1 + 10 + IPC 5 + verify 50` = **~530 ms**.

**3. "What's my battery?"** → T0 deterministic answer, no AI.
`450 + 10 + 1 + sysfs 1` → text ready at 465 ms; first audio after one synthesised clause 500 ms = **~1.0 s**; the sentence (~4 s of speech) finishes ~5 s.

**4. "Undo that"** / **"Set a timer for 5 minutes"** / **"Remember my exam is on Friday"** → T0 rules (undo stack pop; timer service; SQLite insert).
`450 + 10 + 1 + action ≤ 30 + cached ack 40` = **~0.55 s**.

**5. "Open Chrome"** → T0 direct rule (exact app via XDG entry).
Already running: `450+10+1+10+focus 30+verify 150` = **~650 ms**. Not running: `… + launch 1000` = **~1.7 s** (1.1–3.5 s). If the phrase isn't a direct rule it falls to T1a: +400 ms.

### Group B — a known kind of command, free wording (local AI)
**6. "Put Chrome on the left and VS Code on the right"** → T0 miss → **T1a local classifier** emits two typed actions.
`450+10+400 (classify)+10 gate/resolve + 2×focus/place 40 + verify 150` = **~1.1 s** if both are open; if one must launch **~2.1 s**. The planner runs them **sequentially** (race fix from Kayra).

**7. "Close Chrome"** with two windows → T1a → resolver says AMBIGUOUS.
Turn 1: `450+10+400+10` → question "Work or Personal?" (synth 500) = **~1.4 s**. You answer ("both" / "the Gmail one"); turn 2: `450+10+1+close 10+verify 150` = **~0.65 s**. Machine total ≈ 2.1 s + your speaking time. (Fixes B4.)

**8. "Click on Save"** → T1a → OCR click.
`450+10+400+grim 100+OCR 600+uinput 30+verify 150` = **~1.7 s**; risky words (Delete/Send/Pay) add a confirmation turn.

**9. "Play lo-fi beats"** → T1a → first YouTube result.
`450+10+400+search/top result ~1000+tab/focus 100+page ready 1500` = **~3.5 s** (2.5–6 s).

**10. "What's on my screen?"** → T1a → vision.
Local vision: `450+10+400+grim 100+vision 1800+first audio 500` = **~3.3 s**. Cloud vision (better, privacy setting `ask`): vision 2500 → **~4.0 s**.

**11. "Run my tests" / "git status"** → T1a → shell classifier (ALLOW for read-only; tests detected command in a terminal).
`450+10+400+10+exec ~100 (git status)` = **~1.0 s** + spoken result; tests run in a terminal tab and Jarvis reports on finish.

### Group C — browser (skills first, escalate if stuck)
**12. "Open email"** → T0 rule (`email_words`: inbox + unread count).
Browser running with the extension: `450+10+1+PRECHECK profile 50+tab activate 100+Gmail ready 2500+read 80` = **~3.2 s**; ack "Opening Gmail." at ~0.55 s; spoken result at ~3.7 s ("Gmail is open. You have 3 unread."). Chrome closed → started in the profile that has control: **~6–8 s**.

**13. "Open the first result on screen"** (Google Sheets list, your real failure) → T0 → `page.results`.
L1: `450+10+1+bridge 80+click 50+page ready 1500+verify 150` = **~2.3 s** (1.5–4 s).
If L1 stalls: L2 Haiku reads the page tree (+2.5 s), clicks (+0.15) → **~5–8 s**; if still stuck L3 screenshot + vision + uinput click (+~3 s) → **~8–15 s**. Hard budget 25 s, then it tells you exactly what it saw. It **cannot** end in "nothing opened" without trying L2 and L3.

**14. "Share my entire screen"** (Meet) → T0 → screen-share state machine.
`450+10+1+PRECHECK 100+ARM 5+PRESS 100+portal answered by helper ~600+VERIFY stable 1000+DND 50` = **~2.3 s** (2.0–3.0); "You're sharing your entire screen" at ~2.8 s. First time (whole-screen question naming private apps open): +1 confirm turn ≈ +2 s machine time. Worst case through the vision ladder: **≤ 25 s then a precise report**. Named window ("share LM Studio"): same, +10 ms resolve.

**15. "Read the last three messages from Rahul on WhatsApp"** → T0 rule.
`450+10+1+bridge 80+chat.search 600+read 100` = **~1.25 s** to text; first audio **~1.75 s**; read-out ~10 s. With a local summary (private mode): +2.1 s → **~3.9 s**.

**16. "Send 'I'll be late' to Rahul on WhatsApp"** → rule + confirmation (sends **always** ask).
Turn 1: `450+10+1+resolve chat 600+confirm question synth 500` = **~1.6 s** ("Send 'I'll be late' to Rahul Sharma?"). You say yes (450 + parse 1 ms); re-check chat 100 + type/send 300 + arrival check 300 → **~1.15 s**. Machine total ≈ 2.8 s + your reply.

**17. "Open the budget sheet, total column C and tell me"** → T0 split into two complete commands.
Open sheet (name match local, no model) `~2.5 s` + `page.fetchText` + Python sum `~0.6 s` → **~4–5 s** to first audio.

### Group D — thinking tasks (cloud AI)
**18. "What's gradient descent?"** → router: chat.
Online (Haiku, streamed, clause streaming): `450+10+ route 400 + first token 1300 + first clause synth 500` = **~2.7 s** (2.0–5.0 s), then it keeps talking while generating. Offline (local gemma): `450+10+400+400+500` ≈ **1.8 s**, lower quality.

**19. "What's the latest news on …?"** → router: realtime search.
`450+10+400+DuckDuckGo 1000+fetch 1500+Haiku 1500+first clause 500` = **~5.4 s** (4–9 s). Page text treated `<untrusted>`.

**20. "Open my college portal, find my attendance and tell me"** (novel, multi-step) → **T2 Haiku agent loop**.
`450+10+400 (route)+turn 1 2500 (plan→tool)+open page 1500+snapshot 200+turn 2 2500+click 100+page 1000+snapshot 200+turn 3 2500+first clause 500` ≈ **~13 s** (8–25 s). You hear "On it." at ~0.9 s and progress lines if it runs > ~6 s. Recipe saved afterwards → repeat takes **~3 s** with no model call.

**21. "Solve question 3 of the assignment on my screen"** (DL / GenAI / ML) → router sees reasoning + screen → **T3 Sonnet**.
`450+10+ trigger/route 1–400 + ack 40 + grim 100 + upload ~500 + Sonnet 8000 (4–25 s) + summary first clause 500` ≈ **~10 s** typical (6–28 s). Ack audible at ~0.9 s. You get a **short spoken summary**; the full worked solution is written to the screen / a markdown file (not read aloud). ⚠ **Correctness of the answer is a Sonnet question, not something this design guarantees** — check it.

**22. "Do a deep research on X"** → service (6 stages) → runs in background.
Ack at ~0.55 s; typical **1–4 min** [est] (Sonnet synthesis); spoken notification + `Reports/*.md` when done. You can keep using Jarvis meanwhile.

### Group E — scenes, system, diagnostics
**23. "Work mode"** → T0 scene (typed actions run sequentially through the gate).
`450+10+1+ DND 30 + power profile 40 + volume 30 + brightness 30 + 3 app launches 3×1000 + workspace placement 30 + verify 150` = **~3.8 s** (2.5–8 s). "Setting up work mode." at ~0.55 s.

**24. "Diagnose my computer"** → T1a → diagnostics service.
Read-only probes in parallel ~4 s + Haiku summary 2.5 s + `450+10+400` = **~7.5 s** (6–17 s; Kayra measured 16.5 s with a local-model summary). Ack at ~0.9 s; 2–4 spoken sentences; full report saved.

### Modes that change the numbers
- **Hands-free:** +~0.4 s on everything (0.3–1.4 s for longer utterances) + wake-word 0.1 s.
- **Cloud down:** local STT (+150 ms vs cloud), local gemma for classification/chat; agent loop and Sonnet unavailable → "limited mode" (rules + classifier + local chat + L1 skills + recipes).
- **Cold start (after boot/idle):** first Haiku process spawn est. +1–3 s once; Sonnet process spawn est. +1–3 s per escalation.

---

## 4. Summary table — time to **action** / time to **first audio**
| Class | Examples | Action done | First audio (ack or result) |
|---|---|---|---|
| Instant (T0) | volume, workspace, timer, undo, remember, battery | **0.5–0.65 s** | 0.55 s (cached) – 1.0 s |
| Open/focus app | open Chrome | 0.65 s (running) / 1.7 s (launch) | 0.7 s |
| Local-AI command (T1a) | layout, click text, close Chrome, git | 1.0–2.1 s | ~1.5–2.6 s |
| Vision/screen | what's on my screen | 3.3–4.0 s | same |
| Browser skills (L1) | open email, first result, WhatsApp read | 1.3–4 s | 1.7–4.5 s |
| Screen share | entire screen / window | **2.3 s** (≤25 s worst, then report) | ~2.8 s |
| Confirmed actions | send message, close with ambiguity | 2.1–2.8 s machine + your reply | question at 1.4–1.6 s |
| Chat answer | explain a concept | streams | **2.7 s** online / 1.8 s local |
| Agent loop (T2) | portal task | 8–25 s | ack 0.9 s |
| Hard reasoning (T3) | assignment on screen | 6–28 s | ack 0.9 s, summary ~10 s |
| Background | deep research, diagnosis | 7 s / 1–4 min | ack 0.55–0.9 s |

**Versus today (from your docs):** Auren pays 1.3–3.9 s of model thinking even for simple commands (so ~1.7–4.7 s for "volume 40"); Kayra's STT session start took ~1.3 s on Edge and an unmatched command waited ~0.47 s on the classifier before the V9 rules. Jarvis's design target for simple commands is **~0.5 s**, ~3–8× faster than Auren, because rules and cached acks bypass the model.

---

## 5. Resource budget ("how much does it use", all **[est]** unless noted)
| Resource | Idle | Active peak | Notes |
|---|---|---|---|
| **RAM** | ~1.2–1.8 GB | ~2.5–3.5 GB | daemon 250–400 MB; Supertonic ~450 MB [vendor, v2]; `claude -p` Haiku ~300–500 MB; Sonnet +300–500 MB only when escalating; Quickshell overlay ~80 MB; LM Studio process 0.5–1 GB; Auren's whole daemon peaked ~1.5 GB [doc] |
| **VRAM (RTX 4060, 8 GB)** | 3.5–5 GB (gemma-4-e4b resident) | 5–7 GB | + Whisper large-v3-turbo fp16 ≈ 1.6 GB **only when loaded** (fallback/cross-check); TTS/UI use 0 (CPU/iGPU). **Tight**: a `ResourceBudget` must unload Whisper after idle; Kayra notes one 8–9B model fits the GPU [doc] |
| **CPU** | <3 % | 1–4 cores burst during TTS synth and OCR | Ryzen 9 8945HS has 8 cores |
| **Disk (models)** | ~7–10 GB | | Supertonic 383 MB [doc]; Whisper turbo ~1.6 GB; gemma-4-e4b ~3–5 GB; Silero/openWakeWord/embeddings < 0.5 GB; tesseract |
| **Network** | none idle | PTT: audio only while key held; hands-free: stream only after wake word | continuous streaming would waste money (below) |
| **Cloud STT cost** | $0 idle | AssemblyAI ≈ $0.15/h + $0.04/h keyterms [vendor] | PTT ~20 min/day ≈ **$0.05–0.07/day**; always-streaming 8 h ≈ **$1.2–1.5/day** → **gate streaming behind wake word/VAD** |
| **Claude usage** | none idle | subscription limits (no per-token bill) | Haiku low effort for most; Sonnet only on escalation; limit hit → Groq/local failover [doc design] |
| **Battery** | local Whisper/LLM on GPU drain faster | | provide `eco` mode: local models off, cloud on |

---

## 6. Accuracy model (theoretical — **planning assumptions, not measurements**)
Success of a request = product of stage success rates. I can't measure your STT accuracy; these are the assumptions I'd plan with and M0 must replace:

Anchors that **are** real: Kayra's classifier 53/53 on its matrix (a test set, not real life) [doc]; understanding layer 12/12 [doc]; local page agent 27–30/30 on Kayra's own benchmark [doc]; AssemblyAI claims 14.4 % entity-error vs 26–30 % for rivals **without** your keyterm biasing [vendor, own test]. Your real-world misheard logs (B2, B6, B7) say STT is the weak link.

| Request class | Stages multiplied (Expected) | Optimistic | **Expected** | Pessimistic |
|---|---|---|---|---|
| Rule / typed command | STT 0.96 × route 0.99 × parse 0.98 × exec+verify 0.97 | 95 % | **90 %** | 80 % |
| Browser skill with escalation | 0.96 × 0.98 × skill+ladder 0.93 × verify 0.98 | 92 % | **86 %** | 66 % |
| Screen share (state machine) | 0.96 × 0.98 × 0.92 × 0.99 | 93 % | **84 %** | 58 % |
| Novel browser task (agent) | 0.96 × 0.97 × 0.80 × 0.98 | 86 % | **73 %** | 50 % |
| Hard reasoning answer | STT 0.96 × route 0.95 × (Sonnet correctness: unknown) | — | — | — |
(Optimistic = STT 0.98; Pessimistic = STT 0.92 and weaker stages.)

What the design does about it (this is why accuracy ≠ the product above):
1. **Confidence gate:** a share of STT failures becomes a 3-second clarifying question ("Did you mean Rekha Verma?") instead of a wrong action. The metric that matters is **wrong-action rate**, not success rate; target < 1 %, to be measured.
2. **Pre-bias + repair** raise the STT term, especially on names; **two recognisers** disagree → ask.
3. **Escalation ladder** raises the browser term (skill 0.80 → ~0.93 once L2/L3 rescue stalls).
4. **Verify-or-say-so:** nothing is reported "Done" unless the state check passed, so failures are honest, not silent.
5. **Never auto-run risky actions** (send/delete/pay/power) — they ask regardless of accuracy.
**Acceptance targets [target]** to check in M0/M5: command-level STT ≥ 96 %, entity (names) ≥ 95 % with bias, wrong-action < 1 %, screen-share 10/10 over 3 days, personal browser benchmark ≥ 85 %.

---

## 7. Where the time goes, and the 5 levers to cut it
1. **Rules first** (1 ms vs 400 ms vs 2500 ms) — grow `direct_tokens` from your real logs, only for shapes that can't be conversation.
2. **Phrase cache + ack** — hides 90 % of perceived latency on slow tasks.
3. **Clause streaming from the LLM into TTS** — first word before the reply is finished.
4. **Warm everything** — gemma resident, Haiku process warm, Supertonic warm, bridge connected, vocabulary pre-built.
5. **Parallelise read-only work** (diagnosis probes, vocabulary refresh); keep **mutating** actions sequential (Kayra's race fix).
Biggest un-cuttable costs: network/model thinking for T2/T3 (1.3–25 s), page load (1–6 s), app launch (0.4–2.5 s), STT endpoint (~0.45 s).

## 8. What to measure first (M0, so these numbers become real)
Per-turn timing log fields: `t_release→t_final`, `final→route`, `route→action_start`, `action→verify`, `text→first_audio`, plus which tier ran. Run the 24 examples above 10× each on your machine; replace every **[est]**; recompute §3–§6 automatically from the log.

## 8b. Approved changes that move these numbers (2026-11-12) — still theoretical
| Change | Effect on the sums above |
|---|---|
| Speculative classify on partials (D50) | T1a examples (6–11, 24): up to −400 ms when the final text equals the last partial |
| Learned fast path (D49) | a repeated T1a/T2 sentence drops to the T0 row (~1 ms route) from its 4th use |
| Warm on key-down (D47) | the "cold start +1–3 s" for the Haiku process overlaps your speaking instead of following it |
| Earcons (D67) | first feedback for T0 commands is a sound at action time; the 40 ms cached ack applies only when speech is wanted |
| Token streaming flag (D51) | the chat example (18) depends on it; without it first audio waits for the whole reply |
| Follow-ups by rule (D65) | "close it" after example 7 is a T0 turn (~0.5 s), not T1a |
| Local STT on CPU (D43) | "local STT fallback 600 ms on GPU" in §1.1 becomes a CPU figure — unmeasured, replace in M0; no VRAM used by speech |
| No runtime cross-check (D44) | "local Whisper (fallback / cross-check)" in §2 and §6 reads "local CPU fallback"; the "two recognisers disagree → ask" lever in §6 is removed, phonetic repair + confidence gate remain |
| Google API read lane (D56) | "open email" unread count and the briefing no longer wait for a Gmail page (2.5 s → an API call) |
**Not changed (D68, user will handle later):** the VRAM and RAM figures in §5. Known to be optimistic: `gemma-4-e4b` is 6.33 GB on disk and the machine has 14 GiB RAM.
**Deferred (D45):** power-aware model loading, including the `eco` mode in §5.

---

## 9. How these numbers compare with industry targets and other assistants (research added 2026-11-12)
Tags: **[web]** vendor-heavy blogs (directional only) · **[doc]** your docs · **[judgment]** mine.

### 9.1 Why latency is the feature
Human conversation turn gaps are ~**200 ms**; voice-AI builders typically target **<800 ms end-to-end** for natural feel, with leaders aiming **<500 ms**; one vendor sets a hard line of ~700 ms to first audio **[web]**. A suggested split of the 800 ms: STT 100–200 ms, LLM first token 150–300 ms, TTS first chunk 100–200 ms, network 50–150 ms **[web]**. Production reality is worse: one vendor dataset reports **median 1.4–1.7 s** across 4M+ calls (unverified) **[web]**. No standards body defines "responsive" — these are practitioner conventions **[web]**.

### 9.2 Jarvis against that yardstick (theoretical, from §3–§4)
| Request class | Jarvis (typical) | vs 800 ms target | Comment |
|---|---|---|---|
| T0 rules (volume, workspace, timer, undo) | **0.5–0.65 s** to action | ✅ inside | beats the budget because no LLM is in the path |
| Open/focus app | 0.65 s (running) | ✅ | launch 1.7 s is app-bound |
| T1a local classifier commands | 1.0–2.1 s | ⚠ above | classifier 0.4 s + hearing + action; acceptable because action is verified |
| Chat first audio | 2.7 s online / 1.8 s local | ❌ above | LLM-bound; clause streaming + ack mitigate |
| Agent tasks | 8–25 s | ❌ | not conversational; ack at ~0.9 s + progress lines |
The design principle is the industry's: **treat latency as a budget, not a target** — spend it where the user perceives it, hide the rest behind acks and streaming.

### 9.3 Against the other assistants (from your docs and the web)
| | Typical cloud voice agent | Auren | Kayra | Jarvis target |
|---|---|---|---|---|
| Simple command | ~1.4–1.7 s median [web, unverified] | ~1.7–4.7 s [doc] | ~0.5–1 s [doc] | **~0.5 s** |
| Long task feedback | often silence | status lines | spoken progress | ack + progress + HUD |
| Offline | no | no | partial | limited mode |
| Why slower | serial chain, always-LLM | LLM on everything | Chrome-STT start ~1.3 s, classifier wait before V9 rules | rules first, own audio, cache |

### 9.4 What is *not* in the numbers
Network jitter, cold starts, CPU spikes (Silero VAD showed >8× p95 spikes in one test **[web]**), Wayland/portal delays, page-load variance, Claude CLI start-up (a reported first-stream latency regression **[web]**). M0 measures all of these and replaces every **[est]**.

### 9.5 Sources
[Voice agent latency budget](https://soniox.com/wiki/voice-agent-latency-budget) · [Sub-500 ms voice AI guide 2026](https://futureagi.com/blog/sub-500ms-voice-ai-guide-2026/) · [Latency paradox: a budget, not a target](https://www.parloa.com/labs/insights/the-latency-paradox/) · [Voice AI in production: 300 ms budget](https://tianpan.co/blog/2026-04-09-voice-ai-production-300ms-latency-budget) · [Deepgram: why pauses read as hesitation](https://deepgram.com/blog/voice-ai-latency-why-pauses-read-as-hesitation) · [Why home voice assistants feel slow](https://shop.zimaspace.com/blogs/tech-ai-hub/home-voice-assistant-slow-when-llm-fast)
