# jarvis-features.md — what "Jarvis-like" means, and what we build

You want Jarvis to feel like Tony Stark's J.A.R.V.I.S. ("Just A Rather Very Intelligent System"). Source check (web search, 2026-11-12): the sources were fan wikis, vendor blogs and community projects — **no authoritative feature list exists**, and several popular claims are fan-wiki trivia. Treat the film capability list below as *inspiration*, not a spec. Sources: [Marvel fandom wiki](https://marvel.fandom.com/wiki/J.A.R.V.I.S._(Earth-199999)), [Vantiq: Jarvis made real with AI](https://vantiq.com/blog/bringing-fiction-to-reality-how-ai-and-generative-ai-are-making-iron-man-jarvis-a-reality/), [BairesDev: could we code Jarvis](https://bairesdev.com/blog/could-we-code-jarvis), [DEV: a Jarvis voice-first desktop assistant](https://dev.to/ritanshu_123/jarvis-my-journey-of-building-a-voice-first-action-taking-desktop-assistant-2oc3), [DEV: how close are we to Jarvis](https://dev.to/xhiena/how-close-are-we-to-having-our-own-jarvis-a-reality-check-on-ai-assistants-4i06), [DEV: fully local Jarvis on Gemma 4](https://dev.to/hitansu_parichha_6a28ea00/i-built-a-fully-local-iron-man-jarvis-on-gemma-4-auto-model-switching-screen-vision-wake-3j9f), [DZone: agentic voice assistants](https://dzone.com/articles/jarvis-agentic-ai-voice-assistants-future).

What the sources agree makes an assistant "Jarvis" (community write-ups): **proactive behaviour, unified memory, multimodal understanding, tool/agent delegation, voice-first interaction** — and the honest reality check that today's assistants are mostly reactive, with privacy and security as the big risks.

## 1. Film J.A.R.V.I.S. trait → our feature
Legend: ✅ already in the blueprint · ➕ new (added now) · 🕒 later · ⛔ deliberately not built.

| Jarvis trait (film / community) | Our feature | Status | Where |
|---|---|---|---|
| Natural voice conversation, wit, calm British-butler persona | **Persona system**: selectable personality ("J.A.R.V.I.S." dry-wit butler, "Plain"), addresses you by name/"sir" optionally; persona text lives in `instructions.md` (your data dir); applies to cloud + local brain; never changes safety rules | ➕ | brain.md prompt |
| Always-on, answers instantly | hands-free mode + wake word (name configurable: "Jarvis"/"Computer"), rules + cached acks | ✅ | stt.md, walkthrough |
| Controls the whole environment | full Linux OS automation, browser control, screen share | ✅ | automation-catalog.md |
| Suit/system diagnostics, "all systems nominal" | `diagnostics` + **status report** ("Jarvis, status report": CPU/GPU temps, battery, disk, network, services, pending updates, brain/STT/TTS health) with a HUD readout | ✅ + ➕ HUD | automation-catalog J, ui.md |
| Proactive alerts, situational awareness | proactive agent (scored, cooldowns, safety-gated), health watch, meeting reminders, battery/disk warnings, "who messaged me" | ✅ | localbrain.md |
| Briefings ("good morning, sir") | morning briefing + **evening wrap-up** ("what did you do today", unfinished tasks) | ✅ + ➕ | automation-catalog K |
| Holographic / HUD interface | **HUD overlay mode**: translucent arc-reactor-style orb + panels (status, captions, task progress, timings) in Qt Quick, GPU-rendered, themed to Omarchy; off by default; fits low RAM | ➕ | ui.md |
| Research and analysis on demand | deep research reports; study mode; data analysis via Sonnet (CSV/plots written to files) | ✅ + ➕ | localbrain.md, ideas |
| Remembers everything about you | long-term memory + learning, survives reinstall | ✅ | memory.md, data-and-persistence.md |
| Multitasking / delegating to agents | coding-agent delegation (herdr), background research tasks, async task list ("what are you working on?") | ✅ phase 2 + ➕ **task manager** (list/cancel/progress of background jobs) | hands.md §5 |
| Sees what you see | screen vision, OCR, optional camera vision (opt-in) | ✅ | hands.md §3 |
| Recognises people / presence | **opt-in only**: "who's at the desk" via local face matching of enrolled faces; wake/lock on presence | 🕒 (privacy-heavy; local-only, off by default) | later |
| Home / workshop automation | **Home integration**: Home Assistant / MQTT bridge as MCP tools (lights, plugs, sensors), same safety gate | 🕒 | later (after M8) |
| Security monitoring | **security check**: failed logins, open ports, outdated packages, new USB/BT devices, suspicious processes; alerts through the proactive gate | ➕ (defensive only) | diagnostics extension |
| Remote / multi-device access | phone control from anywhere | 🕒 **future** | remote-control-future.md |
| Scenario simulation, strategy advice | "plan my week / compare options / pros-cons" via Sonnet with your calendar & notes as context | ➕ (cheap, uses brain) | brain tier T3 |
| Hacking enemy / military systems, controlling armies of suits | — | ⛔ not building offensive tooling; defensive security checks only | — |

## 2. The "feels like Jarvis" details (cheap, high impact)
- **Boot/wake sequence**: short spoken "Jarvis online. All systems nominal." from the phrase cache, with HUD flash (skippable, `quiet_boot`).
- **Status phrasing**: confirmations in persona voice ("Done, sir." / "Workspace five."), still from the cache so latency doesn't change.
- **Ambient readouts**: optional HUD tiles — time, weather, next calendar event, CPU/GPU/battery, active task progress — populated from existing services, **no new data collection**.
- **Interrupt-friendly**: barge-in ("stop", "never mind") and "continue" resume ([backlog-ideas](backlog-ideas.md)).
- **Names**: assistant name and wake word are config (`assistant.name`). You wrote "kyra" in this message and "Kaira" earlier; the project is now named **Jarvis** — it's one config value to change.
- **Added 2026-11-12 (D67):** earcons for instant commands (a system that says "Done, sir." after every volume change gets tiring; a soft tone does not) · follow-up window so a conversation continues without the wake word · it gets faster the more you use it (learned fast path, D49) · only answers to your voice in hands-free (speaker verification) · reaches your phone through KDE Connect and push notices long before the remote app exists.

## 3. Guardrails (the "reality check" part)
- Proactive ≠ pushy: the scoring/cooldown/safety-gate design stays; HUD alerts are the default, spoken alerts only when idle and not in a call.
- Persona never loosens safety, confirmations or privacy; the model can't change level or persona rules.
- Camera/face features are opt-in, local-only, with a visible indicator; no biometric data leaves the machine; deferred until the core is stable.
- No offensive security, no unattended money/publish actions.

## 4. Where it lands in the build
M0–M5 unchanged. Persona + status report + HUD overlay + task manager join **M6/M7**. Security check joins M6 (diagnostics). Home integration, presence/face recognition, remote control are **after M8**.

---

## 5. Comparison — how other "Jarvis" builds work and where they fall short (research added 2026-11-12)
Tags: **[web]** community write-ups and project pages (anecdotal; no repos verified) · **[doc]** your docs · **[judgment]** mine.

### 5.1 What people actually build
| Project style (examples from the search) | Stack seen | Strength | Typical gap |
|---|---|---|---|
| Voice-first desktop action assistant ([DEV write-up](https://dev.to/ritanshu_123/jarvis-my-journey-of-building-a-voice-first-action-taking-desktop-assistant-2oc3)) | wake word + LLM + OS actions | works end to end | reactive, narrow actions |
| **Fully local Jarvis on Gemma** with auto model switching, screen vision, wake word ([DEV](https://dev.to/hitansu_parichha_6a28ea00/i-built-a-fully-local-iron-man-jarvis-on-gemma-4-auto-model-switching-screen-vision-wake-3j9f)) | local Gemma 4, vision | private, offline | weaker multi-step reliability [judgment] |
| Cloud voice-agent stacks (LiveKit + Groq + Cartesia mentioned) | low-latency cloud voice | fast conversation | little desktop control |
| n8n + ElevenLabs + Lovable "Jarvis" ([post](https://growwstacks.com/blog/how-i-built-jarvis-from-iron-man-using-lovable-elevenlabs-and-n8n/)) | workflow automation | quick to assemble | shallow control, vendor stack |
| Always-on agent (OpenClaw-style, [DEV](https://dev.to/foodlbs/openclad-a-247-personal-ai-agent-that-actually-does-things-4amc)) | messaging-driven agent | 24/7 tasks | broad permissions = risk |
Common finding across write-ups: the key traits are **proactive behaviour, unified memory, multi-user/context awareness, multimodal response** — and today's systems are **fragmented and mostly reactive**; privacy and security are called "monumental" challenges **[web]**. One author recommends **composing specialized MCP servers behind a host agent** rather than one monolith **[web]** — which is what Jarvis's typed tools + MCP relay do.

### 5.2 Where Jarvis is different (and where it is not)
| Jarvis trait | Typical builds | Jarvis |
|---|---|---|
| Speed | cloud round trip on everything | rules + local tier first |
| Real desktop control | partial | full Linux automation catalog + browser + screen share |
| Safety | rarely discussed | one gate, levels, tokens, trifecta-breaking modes |
| Memory | session-only | long-term, survives reinstall |
| Proactive | rare | scored, cooled-down, safety-gated |
| Weak spot | — | **breadth is the risk**: Kayra's sprawl; hence phased milestones |
Honest caveat: none of these comparisons is a controlled benchmark; they describe architecture patterns, not measured quality.

### 5.3 Sources
[DEV: how close are we to Jarvis](https://dev.to/xhiena/how-close-are-we-to-having-our-own-jarvis-a-reality-check-on-ai-assistants-4i06) · [DZone: agentic voice assistants](https://dzone.com/articles/jarvis-agentic-ai-voice-assistants-future) · [Kent C. Dodds' Jarvis vision (DEV)](https://dev.to/om_shree_0709/please-make-jarvis-so-i-dont-have-to-vision-from-kent-c-dodds-564i) · [BairesDev: could we code Jarvis](https://bairesdev.com/blog/could-we-code-jarvis) · [Vantiq](https://vantiq.com/blog/bringing-fiction-to-reality-how-ai-and-generative-ai-are-making-iron-man-jarvis-a-reality/)
