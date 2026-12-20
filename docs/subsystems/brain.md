# brain.md — Cloud brain (and the routing that decides who thinks)

> ⚠ **Update 2026-11-12 (D37):** research found a terms-of-service risk for using a Claude *subscription* login through anything other than the official app. The CLI and the API-key SDK are now **both first-class**, switchable by one config value, and M0 includes confirming Anthropic's current terms — see §7.1.
> ✅ **Checked 2026-11-15 (D79):** `claude -p` signed in with your own plan is supported and draws from your subscription limits; only offering Claude.ai login inside a product for *other people* is not allowed. Personal use is fine; the API-key path stays first-class.

Decisions: D9 `claude -p` CLI transport (subscription, no API credit) + Anthropic SDK optional (**revised by D37: both first-class**); D10 hybrid routing by request type; D11 providers = Claude + Groq + local model only; D12 Haiku 5.5 default, Sonnet 5.5 for hard reasoning (e.g. your DL / GenAI / ML assignments on screen).

## 1. The routing design (the "practically best" version)
Not "cloud-up → agent, cloud-down → rules". Instead, **tiers by request type**, with every tier feeding one executor and one safety gate.

```
committed utterance
  │
  T0  Control + rules (exact match, <1 ms)        stop, sleep, volume 40, next tab, "use male voice", workspace N
  │     └─ Kayra voice_control.py + fast_intent + direct_tokens
  │ no match
  T1  Router (decides tier; cheap)
  │     ├─ simple known intent ─► T1a local classifier (gemma via LM Studio, ~0.4 s warm)
  │     │                          └─ if local down ─► Haiku w/ cached few-shot prefix (SDK optional, else T2)
  │     ├─ chat / question ─────► local chat (offline) or Haiku (default online)
  │     ├─ novel / multi-step / browser / "do this on the page" ─► T2
  │     └─ hard reasoning (assignment on screen, math, code, long analysis) ─► T3
  T2  Haiku 5.5 agent loop (claude -p, MCP tools, low effort, medium for complex requests: D224)       Auren brain
  T3  Sonnet 5.5 agent (on-demand process, brain.question_effort)   questions, when chosen (D226)
  │
  ▼
typed Action  ──► policy gate (ALLOW/CONFIRM/DENY + tokens)  ──► executor ──► verify ──► speak
```
Why this beats both originals:
- Speed of Kayra for ~80 % of daily commands (rules/local), flexibility of Auren for the rest.
- No double implementations: Claude's MCP tools **are** the same typed actions the rules produce (e.g. `volume(40)`), so a bug fixed once is fixed everywhere.
- Failure of any tier degrades gracefully: T3 → T2 → T1 → T0 → "I can't do that offline".

### Escalation to Sonnet (T3)

> **D148 (2026-11-21):** `brain.sonnet = false` pauses Sonnet: hard requests, escalation, the screen agent's second look and research reports all use Haiku, and no picture is asked for. Since F262 (2026-12-01) Haiku then also writes the full worked answer for the answer reader (D214) itself, with the same rules as Sonnet.

> **D226 (2026-12-02):** questions have their own model and effort (`brain.question_model`, `brain.question_effort`; web UI: Jarvis → Brain → Questions). The triggers below go to Sonnet only when it is chosen, and study questions do too; `brain.sonnet` now decides only the screen agent's second look and research. Each model is told what the other answered.

Triggers (any):
1. Voice/typed "think harder", "solve this", "explain step by step".
2. Router sees reasoning/vision work: "solve the assignment on my screen", "what's the answer to question 3".
3. Haiku calls the tool `escalate(task, why)` when it is unsure.
How: T3 is a **separate on-demand `claude -p --model sonnet` process** (changing model on the warm Haiku process restarts it and loses the conversation — Auren `set_claude`). It receives a compact hand-off: task text, last turns, optional screenshot(s) from `look_at_screen`, relevant file paths. Result returns to the Haiku thread as a tool result and is spoken in short form; the full worked solution goes to the screen / a markdown file, not read aloud. Process exits after idle timeout (saves RAM/usage).
Note: screenshots and page text go to the cloud on T3/T2; setting `privacy.screen_to_cloud = ask|always|never` (default ask the first time).

## 2. How the brain is built (copied from Auren, proven)
| Concern | Design |
|---|---|
| Runtime | persistent **`claude -p --input-format stream-json --output-format stream-json --verbose --tools "" --strict-mcp-config --no-session-persistence --model haiku --effort low --include-partial-messages --system-prompt "<Jarvis prompt>"`**, account auth via CLI login; spawned at key-down if not alive, exits after ~10 idle minutes (D47, D51; all flags confirmed on CLI 2.1.322) |
| Tools | **no built-in tools**; exactly one **stdio MCP server** (`mcp` Python SDK) exposing Jarvis's audited typed functions (`@tool` with docstrings → schemas auto-generated); **about 15–25 grouped tools** (`window(op, target)`, `media(op)`, `system_query(what)`…), not one per automation (D52) |
| State | all state in the daemon (Unix socket JSON-lines `tools.sock`), not in the model → brain is restartable/swappable |
| Isolation | cwd outside `$HOME`, `--setting-sources local` so your personal `CLAUDE.md` / Kayra's 45 KB `CLAUDE.md` are never loaded |
| Prompt | static system prompt (persona + voice rules + redacted machine profile + user instructions + routines) + per-message `<snapshot>` (focused window, workspaces, media, battery, vocabulary; since F258 also what Jarvis said by itself in the last 12 hours, from `~/.jarvis/data/said-lately.json`, so a question about an alert is understood after a restart) |
| Context | track `usage`, rollover at **~25 k tokens** with a short carried summary, and a fresh process after an idle gap longer than the prompt-cache lifetime (D53), led by the last 3 exchanges when the next request comes within an hour (F310); "start fresh" command clears |
| Interrupt | `control_request` interrupt, kill fallback; mapped to barge-in / key press |
| Untrusted data | web/page/screen text wrapped in `<untrusted>`; confirmations proven by the *user's* next message, never by the model |
| Judge | separate tool-less Haiku process, fresh per verdict, with screenshot input, for hands-free "send/post" (see safety.md) |
| Tests | stub CLI speaking stream-json (Auren `tests/fake_claude.py`) — never call Claude in tests |

> **Now (D181, 2026-11-26): v1 answers with Claude only.** The T1a local classifier and the local (LM Studio)
> backup brain are removed; Groq is built but paused (`brain.groq` = false). The chain is Claude Haiku (Sonnet for
> hard requests); when Claude can't answer, Jarvis says why. The plan below is the original design, kept for history.
> **After the Claude plan (v2, not decided):** Codex (`codex app-server`) and Antigravity (`agy`) were tested live as
> brains on Jarvis's tools on 2026-11-27; results and setups in [brain-options-v2.md](../planning/brain-options-v2.md).
> **Coding desk (D182, v1.34):** requests about coding agents go to a third Claude process with its own prompt
> (`brain/claude/prompts.py`), only the `coding_agent` tool and a 100 k context; it falls back to Haiku.

> **As built (v1.12, D93):** `brain/claude/agent.py` (the process: flags as above minus `--settings`; cwd `$XDG_RUNTIME_DIR/jarvis/brain`; rollover 25 k tokens carrying 3 exchanges; idle exit; interrupt + kill fallback; abandoned answers drained), `brain/claude/tools.py` (18 grouped tools → typed Actions; since D162 the tool texts themselves are in `brain/claude/schemas.py`, `result_text` back to Claude with `<untrusted>` screen text and "NOT DONE YET" for questions), `brain/claude/mcp_server.py` (stdlib MCP, relays to `jarvis.sock` command `tool`), `brain/orchestrator.py` (tier "claude" after control words and rules; `<snapshot>` with time, workspace, focused window and news such as your yes/no), `services/brain_turn.py` (streamed speech, tool calls through the gate). Measured: first text 0.8 s warm, ~1.6 s from a cold start; ~4.5 k tokens per request (prompt + tool schemas). Not built yet: Sonnet escalation and Groq/local failover (v1.14), the API-key provider (later), the judge.

> **As built (v1.14, D96):** `brain/router.py` (chain from `brain.providers` = claude → groq → local; Sonnet first for hard requests; failure kinds limited 30 min / auth 1 h / bad 10 min / down, timeout, server 1 min, Retry-After wins; Claude limited or down rests Sonnet too; a key or brain setting change clears it), `brain/chat_api.py` (Groq `openai/gpt-oss-120b` and LM Studio `google/gemma-4-e4b` through ONE OpenAI-style streaming client on aiohttp — no `openai` package; same grouped tools minus `escalate`; tool calls go through the gate with origin groq/local; last 3 exchanges re-sent; local thinking off), `brain/orchestrator.py` (`think()` tries each brain and moves on only before the answer started — no splice, no repeated action), Sonnet as a second `claude -p --model sonnet` process with its own prompt ending (short spoken answer, then `===FULL===` and the worked answer, shown on the Chat page and saved in `data/answers/`), Haiku's `escalate(task)` tool, phrase triggers ("think step by step", "solve this" …), and a picture of the focused window for Sonnet only with `privacy.screen_to_cloud` = ask (a yes/no each time, default) / always / never. Measured: local gemma first words 1.0–1.5 s warm (13 s when it must load), Sonnet first text 2.1 s. Not built: the judge. *(v1.15: the local backup brain is used only while the model is already loaded — Jarvis never loads it; T1 classification stays local-only, D97.)*

> **As built (v1.19, D103–D110): WhatsApp.** Claude's `whatsapp` tool (Claude and Sonnet only, never Groq or the local model): op `check` / `summary` answer at once and run in the background (Claude waits 60 s at most; Jarvis speaks the digest itself), op `sent` lists today's sends, op `send` takes the user's own words (or `style` funny/contextual for a reply Jarvis writes) plus the words for the group and person, op `delete` deletes the user's own last message there. Claude never sees message text, never writes the message itself and never answers a question; `run_action` refuses `whatsapp.*`. Three **tool-less one-shot Haiku jobs** (`orchestrator.ask_once`, it can only propose): sorting a group (JSON: categories, drafts, deadlines), tidying dictated words, writing a funny or contextual reply (`services/whatsapp_compose.py`); messages always go in through `untrusted()`.

### 2b. Persona (D34)
A persona block in `instructions.md` (data dir) — "Jarvis" (dry-wit, courteous, optionally addresses you as "sir"/your name) or "Plain" — is appended to the system prompt for the cloud **and** local brain, and shapes the phrase-cache wording. It can't change safety rules, levels or tool permissions; it is user-editable text, never model-editable. See [jarvis-features](../future/jarvis-features.md).

## 3. Providers and failover (D11)
Chain: **Claude (CLI) → Groq → local model**. One retry/fallback authority (Kayra `provider_router.py`: 8 failure kinds, HTTP status first, `Retry-After` wins, per-provider cooldowns, `max_retries=0` on SDK clients, no sleeps).
| Role | Primary | Fallback 1 | Fallback 2 |
|---|---|---|---|
| Agent loop (tools) | Claude CLI Haiku/Sonnet | Groq `openai/gpt-oss-120b` via OpenAI-compatible tool calling *(verify tool-call reliability)* | local model → rules-only "limited mode" |
| Classification (T1 without local) | Haiku (SDK optional) | Groq `gpt-oss-20b` low effort | local |
| Chat | Haiku | Groq `gpt-oss-120b` | local |
Rules that must hold:
- **Failover only before side effects**; a failover never repeats an action that already ran (`Runtime.acted` + `@tool(repeatable)`).
- Streaming may fall back only **before the first chunk** (never splice two answers).
- Usage-limit on the CLI → mark limited, retry after 30 min (Auren), meanwhile Groq/local. F491 (2026-12-20): the
  CLI's newer wording ("You've hit your 5-hour limit · resets 11:30pm (Asia/Kolkata)") counts too
  (`agent.is_limit`), and the rest lasts until the reset time it names, plus a minute (`router.reset_in`; a reset
  that only just passed, or none readable, is the usual 30 minutes). The reason always says "usage limit".
- Keys in keyring (`secret-tool`), never logged.
- Anthropic SDK is optional: only enabled if an API key with credit exists (your Kayra logs showed a 400 "credit balance too low" with a claude.ai plan and no credit — detect and say so plainly, don't retry).

## 4. Exact tech stack
| Concern | Choice |
|---|---|
| Orchestrator | Python 3.13 asyncio daemon, systemd user service |
| Claude | `claude` CLI (stream-json) — Haiku 5.5 default, Sonnet 5.5 escalation |
| Tool protocol | MCP via `mcp` Python SDK (stdio) |
| Tool relay | Unix socket JSON-lines (daemon ↔ MCP server) |
| Groq | `openai` SDK pointed at Groq base URL, `max_retries=0` |
| Local | LM Studio / Ollama OpenAI-compatible endpoint (see localbrain.md) |
| Router | Kayra `ProviderRouter` pattern ported |
| Config | TOML + keyring |

## 5. Latency budget (targets, voice)
rules < 1 ms · local classify ~0.4 s · Haiku turn 1.3–3.9 s (Auren log) · Sonnet turn several seconds → always speak an ack ("On it.") from the TTS phrase cache and stream partial results clause by clause.

## 6. Open items
- Verify Groq gpt-oss tool-calling reliability before relying on it as agent fallback.
- Measure real Haiku vs Sonnet latency/usage on your assignment-style prompts.
- Decide exact `escalate` heuristics after collecting ~50 real requests.

## 6b. Approved optimizations (2026-11-12, D47, D51–D53, D57, D65)
- **Token streaming (D51):** without `--include-partial-messages` the CLI emits whole messages, so the clause streamer in tts.md would wait for the full reply. With it, text deltas feed the splitter as they arrive.
- **Own system prompt (D51):** `--system-prompt` replaces the default Claude Code prompt, which is long and written for coding. Shorter prompt = faster first token and less of the subscription's usage per turn.
- **Grouped tools (D52):** every tool schema is sent each turn and many near-identical tools make the model pick wrongly. Group by domain with an `op` argument; rare automations are reached through `find_action(query)` + `run_action(name, args)`, which return and run entries of the typed-action registry through the same gate.
- **Context (D53):** the prompt cache lasts minutes. After a break, a large conversation is re-read uncached on the next turn (slow, and heavy on usage limits). Hence the low rollover and the fresh start after idle; the per-message `<snapshot>` is sent only when it changed.
- **Lifecycle (D47, D57):** spawn at key-down, exit after ~10 idle minutes, restart after suspend/resume. Sonnet stays a separate on-demand process.
- **Build order (D65):** this tier is built in M2 in minimal form, before the local classifier — see BLUEPRINT §10.
- **Deferred (D45):** power-aware routing (battery → unload local model, classify via Groq/Haiku). Not built now.

---

## 7. Comparison — why this design, why others fail (research added 2026-11-12)
Tags: **[doc]** your Auren/Kayra docs · **[web]** secondary web source (blogs, forums, vendor pages — indicative only) · **[judgment]** mine. Links in §7.6.

### 7.1 ⚠ Important finding: the subscription (`claude -p`) path has a terms-of-service risk
Earlier I made `claude -p` on your subscription (D9) the primary transport. Research changes how much weight that can carry:
- Multiple secondary sources report that in **Feb 2026 Anthropic's docs stated that using OAuth tokens from Free/Pro/Max accounts in any other product — including the Agent SDK — violates the terms**, with server-side blocking of subscription auth in third-party tools starting around **Jan 9, 2026** **[web]**.
- The same sources say **running the official Claude Code binary itself is within terms**, and Anthropic staff advised API keys for SDK-based products **[web]**.
- One newer page claims the explicit Agent-SDK/OAuth wording was removed from the terms **[web, conflicting]**. Nothing I found addresses `claude -p` scripted by a personal app. **It is a grey area; I could not read Anthropic's current legal page.**
**What this means for Jarvis (decision D37, replaces the "optional SDK" wording in D9):**
1. The transport is a **plug-in**: `ClaudeCliProvider` (spawns the official binary, your own login, personal use) and `ClaudeApiProvider` (Anthropic SDK + API key, prompt caching, streaming) are **both first-class and tested**; switching is one config value.
2. **M0 task: you read Anthropic's current Consumer/Commercial terms and confirm.** If the CLI path is unclear, default to the API-key path (you'd need API credit — your Kayra logs showed you had none).
3. Never ship/share Jarvis with subscription login built in; each user brings their own login or key.
4. Keep Groq/local failover as designed — it also covers a CLI path that stops working.
Latency note **[web]**: a reported regression in headless first-stream latency (Linux arm64, versions ~2.1.198–2.1.222, closed "not planned") → **pin the CLI version**, measure `claude -p "Hi"` startup yourself in M0, and don't assume an init event arrives immediately.

### 7.2 Transport options compared
| Option | Strengths | Weaknesses | Verdict for Jarvis |
|---|---|---|---|
| **`claude -p` persistent (CLI, subscription)** | no API bill; built-in tool loop, caching, interrupts; warm process pays init once [web] | ToS grey area (§7.1); process/version fragility; 1.3–3.9 s per thinking turn [doc]; usage limits shared with your normal Claude use | keep as **personal-use option** |
| **Anthropic Messages API + SDK (API key)** | clear terms; streaming, prompt caching (Kayra cached a 5.6K-token prefix [doc]); you control retries (`max_retries=0` lesson [doc]); no subprocess | per-token billing; you build the tool loop (or use the SDK's runner) | **first-class**, default if terms are unclear |
| **Agent SDK** | agent loop provided | same subscription-auth restriction reported [web] | use only with API key |
| **Groq / Gemini** | fast, cheap fallback [doc] | different tool-call behaviour; verify reliability | fallback only |
| **Local model only** | private, offline, ~0.4 s classify [doc] | weak at multi-step tools | offline tier only |

### 7.3 Why "agent-only" assistants feel slow or fail — and why Jarvis is hybrid
- **Speed:** benchmark write-ups note computer-use agents can take minutes for edits a person does in under 30 s (one study: ~12 min for a paragraph-spacing change vs <30 s) **[web]**; tasks in newer suites average ~318 tool calls vs ~30 originally **[web]** → long chains compound errors and time.
- **Reliability numbers are not comparable:** OSWorld-style scores range from **31.3 % (OpenAI's older computer-use model at 50 steps)** to **60–90 % claims for newer agents**, depending on leaderboard, step budget and who graded **[web]**. Practical meaning: **a pure agent loop is never your fastest or most predictable path for "volume 40".**
- **Latency stack:** a home voice assistant feels slow not because the LLM is slow but because capture, endpointing, tools, synthesis and playback add serial delays around it **[web]**; production voice agents often land at ~1.4–1.7 s median despite 500–800 ms targets (one vendor dataset, unverified) **[web]** → Jarvis removes the LLM from the common path (rules → local classifier) and hides slow tasks behind a cached ack.
- **Pure classifier (Kayra)** can't do novel tasks; **pure agent (Auren)** pays model latency on everything. Hybrid takes each side's strength **[doc]**.

### 7.4 Comparison of whole-assistant approaches
| | Auren | Kayra | Typical open-source (HA Assist, OVOS/Mycroft, Rhasspy-style) | **Jarvis** |
|---|---|---|---|---|
| Brain | cloud agent loop | cloud classifier + local | intent templates / optional LLM | rules → local → cloud agent → Sonnet |
| Computer control | strong (browser, screen) | very broad but brittle | mostly home/IoT, limited desktop | both, with escalation |
| Speed on simple commands | ~1.7–4.7 s | ~0.5–1 s | varies; slow when chain is serial [web] | ~0.5 s target |
| Offline | no | partial | often yes (core selling point) [web] | yes (limited mode) |
| Safety | strong gate | policy classes | little for desktop | one gate, levels, tokens |
| Why it fails | no fast path, cloud-only ears | sprawl, Chrome-STT, macros without recovery | open-source voice stacks repeatedly stumble on offline reliability and noisy-room use; Snips-type projects ended [web] | risk: scope — mitigated by phased build |
Home Assistant Assist is a voice layer inside Home Assistant, not a standalone desktop assistant **[web]**; I found no usable evidence on Leon, Open Interpreter or Talon, so I don't compare them.

### 7.5 What this changes in the plan
D37: API path first-class, terms check in M0; pin CLI version; measure startup; keep step budgets and escalation ladder; keep hybrid routing as the core idea.

### 7.6 Sources
[Anthropic bans subscription auth for third parties — HN](https://news.ycombinator.com/item?id=47069299) · [winbuzzer](https://winbuzzer.com/2026/02/19/anthropic-bans-claude-subscription-oauth-in-third-party-apps-xcxwbn/) · [alternativeto](https://alternativeto.net/news/2026/2/anthropic-officially-bans-using-subscription-authentication-for-third-party-claude-use) · [yage.ai analysis](https://yage.ai/share/claude-code-subscription-not-a-developer-credential-en-20260321.html) · [conflicting ToS summary](https://autonomee.ai/blog/claude-code-terms-of-service-explained/) · [headless latency regression issue](https://claudeissues.com/issue/87652-bug-headless-first-stream-latency-regresses-between-2-1-197-and-2-1-200-on-linux) · [Claude Code headless docs](https://code.claude.com/docs/en/headless) · [OSWorld-Verified leaderboard](https://yutori.com/leaderboards/osworld-verified.md) · [OSWorld-Human efficiency](https://arxiv.org/html/2506.16042v1) · [Why home voice assistants feel slow](https://shop.zimaspace.com/blogs/tech-ai-hub/home-voice-assistant-slow-when-llm-fast) · [LWN: open-source voice assistants](https://lwn.net/Articles/926484) · [voice latency budget](https://soniox.com/wiki/voice-agent-latency-budget)
