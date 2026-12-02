# Brain options for v2: what can answer when the Claude plan ends (research, 2026-11-27)

The owner (2026-11-27): Jarvis's brain is Claude Haiku on the Claude plan, and it stops working when that
subscription ends. The owner also has an Antigravity subscription for about 1.5 years and a free ChatGPT account.
"Document all of this for version 2. I will decide it later."

**Status: research only, nothing decided, no code changed.** v1 still answers with Claude only (D181, which already
says a CLI brain "such as Antigravity through MCP may be tried after v1"). A choice made from this page gets the
next D-number in [decisions.md](../overview/decisions.md) and its own v2 step in
[BUILD-ORDER.md](../overview/BUILD-ORDER.md).

## 1. Short answer

| Rank | Brain | Right on the 6 tool tests | First word, actions (warm) | First word, plain question (warm) | Cost / limit |
|---|---|---|---|---|---|
| 1 | **Claude Haiku 5.5** (`claude -p`, today's brain) | 6 / 6 | **1.5-3.1 s** | **0.6-0.7 s** | Claude plan; ends with the subscription |
| 2 | **Codex `gpt-5.6-terra` low** (`codex app-server`) | 6 / 6 | 4.5-6.7 s | 1.8 s | ChatGPT plan; **free plan ≈ 400-500 short turns a month** |
| 3 | **Antigravity `gemini-4-hydrogen-low`** (`agy`) | 5 / 6 (said a folder was empty) | 9.8-16.0 s | 2.0-3.7 s (no tools) | Antigravity plan, ~1.5 years left |

- Keep Haiku as the main brain while the Claude plan lasts.
- Codex terra is the best replacement: correct and about twice as fast as agy. On the **free** ChatGPT plan it can
  only be an emergency backup for a few days; daily use needs a paid ChatGPT plan.
- agy Hydrogen low is correct but slow (about 10 s per action). It is the long-term fallback because its plan lasts.
- Ruled out: Gemini CLI (refuses personal logins), GitHub Copilot (no allowed way to use it as a brain), Antigravity
  IDE (no headless mode), Claude for speech-to-text (no audio input).

## 2. How the tests were run

All tests ran on 2026-11-27 on the owner's PC, live, through each tool's own login. **Nothing on the machine was
changed:**

- **A fake Jarvis tool server.** A 30-line stdio MCP server served Jarvis's real tool list (the 26 tools of
  `brain/claude/schemas.py`) and only logged each call, answering every call with "Done.". So the tests show which
  tool and arguments each model picks, not real results.
- **Jarvis's real system prompt** (`brain/claude/prompts.py` `system_prompt(False)`, the Haiku one, ~5.3 k characters).
- **Each CLI's own tools blocked** (§4 and §5 say how), in an empty folder under the session's temporary directory.
- **Warm** = one process kept open across turns, as Jarvis runs Claude (`agent.py` warms at key-down). **Cold** = a new
  process for every request.
- Timings: **first word** = until the first piece of reply text arrives (what decides when Jarvis can start
  speaking); **total** = until the turn ends.

The six tool requests: "Set the volume to 40 percent." · "Move my browser windows to workspace 3." · "Remind me in
10 minutes to drink water." · "Spotify kholo aur gaana chalao." · "What files are in my Downloads folder?" · "What is
15 percent of 240?" (no tool needed).

The test scripts lived in the session's temporary folder and were not kept in the project. §4 and §5 hold every
setting needed to build them again.

## 3. Results

### 3.1 Talk only, no tools, cold (one new process per question)

Four questions (15 % of 240, a Mars fact, a Hinglish sleep question, coffee or walk), a short "two spoken sentences"
prompt. First word / total, the range over the four:

| Model | First word | Total |
|---|---|---|
| Claude Haiku 5.5 | 1.1-1.8 s | 3.6-4.7 s |
| agy gemini-4-hydrogen-low | 8.3-10.5 s | 9.5-11.4 s |
| agy gemini-4-hydrogen-medium | 8.7-14.0 s | 9.6-15.4 s |
| agy gemini-3.8-flash-low | 9.1-9.8 s | 9.6-10.7 s |
| agy gemini-3.8-flash-medium | 10.4-11.9 s | 11.0-12.7 s |

Every answer was correct, including the Hinglish one (7.5 hours of sleep). agy adds the time of day to its context
("since it's already past four…"). Cold agy is too slow for a voice assistant; it must be kept warm.

### 3.2 Talk only, warm (one process, three short turns)

| Model | First word per turn |
|---|---|
| Claude Haiku 5.5 | 0.7 / 0.7 / 0.7 s |
| agy gemini-4-hydrogen-low | 2.0 / 2.6 / 3.7 s |
| agy gemini-3.8-flash-low | 2.1 / 6.3 / 2.3 s |
| agy gemini-3.8-flash-medium | 2.4 / 3.0 / 3.9 s |

### 3.3 Jarvis's tools, warm: first word, then what it did

✅ right tool and valid arguments · ⚠️ worked, but with extra or odd calls · ❌ wrong.

| Request | Haiku | Codex terra low | Codex 6-luna low | Codex 5.6-luna low | agy Hydrogen low | agy Flash low | agy Flash medium |
|---|---|---|---|---|---|---|---|
| Volume 40 % | 1.5 s ✅ | 5.9 s ✅ | 4.4 s ✅ | 4.4 s ✅ | 10.1 s ✅ | 5.6 s ❌ made-up arguments | 10.8 s ✅ |
| Browser → workspace 3 | 1.9 s ✅ | 4.5 s ✅ | 4.2 s ✅ | 3.9 s ✅ | 11.8 s ✅ | 15.8 s ⚠️ 2 invalid calls first | 21.0 s ⚠️ extra lookup |
| Reminder in 10 min | 1.7 s ✅ | 5.0 s ✅ | 4.5 s ✅ | 4.6 s ✅ | 9.8 s ✅ | 7.9 s ✅ | 9.9 s ✅ |
| "Spotify kholo aur gaana chalao" | 2.3 s ✅ | 6.7 s ✅ | 6.4 s ✅ | 7.3 s ⚠️ play key, not `media` | 16.0 s ✅ | 11.3 s ✅ | 17.7 s ✅ |
| Files in Downloads | 3.1 s ✅ | 6.4 s ✅ | 2.8 s ✅ | 8.5 s ⚠️ 3 tries | 11.8 s ⚠️ "appears empty" | 12.9 s ⚠️ tried `run_command` | 52.9 s ❌ |
| 15 % of 240 | 0.6 s ✅ | 1.8 s ✅ | 1.0 s ❌ "I can't calculate that" | ❌ escalated, said nothing | 9.8 s ✅ | 2.6 s ✅ | 33.6 s ❌ escalated |

Notes on the table:

- **Downloads:** the fake server only answers "Done.", so there was no real file list. The right answer is to say the
  list didn't come back. Haiku, Codex terra and Codex 6-luna said so; agy Hydrogen and Flash said the folder was
  empty, which they could not know.
- **Arguments:** the volume call should be `sound {"device": "speaker", "level": "40"}`. agy Flash low sent
  `{"op": "set", "percent": 40}` (fields the tool doesn't have, so the real gate would refuse it) and called `list`
  on `window` and `workspace`, which have no such operation.
- **Escalation:** Jarvis's Haiku prompt says to hand hard maths to the stronger model. Some models took simple maths as
  "hard" (Codex 5.6-luna, agy Flash medium) or refused it (Codex 6-luna). A non-Claude brain needs its own prompt
  ending (`prompts.system_prompt(None)`, already used for Groq, has no escalate rule).
- **Why agy is slow with tools:** each new tool costs an extra model step. agy reaches MCP tools only through its own
  `call_mcp_tool` (server + tool name) and first reads that tool's schema from a file it keeps in
  `~/.gemini/antigravity-cli/mcp/<server>/`. It also sends about 13-20 k tokens of its own prompt and 60 tool
  descriptions on every turn. Not measured: whether a tool used a second time in one conversation is faster.
- **Hindi:** every model understood "Spotify kholo aur gaana chalao" (open Spotify, play music).

## 4. Antigravity CLI (`agy`, version 1.5.18)

**Models on the owner's plan** (`agy models`): gemini-4-hydrogen (low / medium / high / xhigh), gemini-3.8-flash
(low / medium / high), claude-sonnet-4-6, claude-opus-4-6-thinking, gpt-oss-120b-medium. So the Antigravity plan
also gives Claude Sonnet and Opus 4.6. Not tested here.

**What fits Jarvis:**
- `agy -p "" --input-format stream-json --output-format stream-json --model <id>`: one process, one NDJSON message
  per turn on stdin, streamed reply pieces on stdout. This is the same shape as `claude -p` in `brain/claude/agent.py`.
- The input message is `{"event": "user", "message": {"role": "user", "content": "…"}}` (`event`, not `type`).
- Reply text arrives as `step_update` events with `step_type: "agent_response"` and `text_delta`. Tool steps are
  `step_type: "tool"` with `tool_info`. The turn ends with `{"event": "result", …}`.
- `--settings <json or file>`: settings for this session only, never saved.

**What doesn't fit, and the workarounds used in the test:**
- **No flag to turn its own tools off.** agy loads about 60 tools (`run_command`, file writing, browser control,
  sub-agents …), and `--settings '{"disabledTools": …}'` is refused ("unknown setting"). The owner's own
  `~/.gemini/antigravity-cli/settings.json` has `toolPermission: always-proceed`, which auto-approves them.
  **Workaround:** a `PreToolUse` hook (below) that allows only `call_mcp_tool` for the Jarvis server, plus reading
  that server's schema files, and denies everything else. In the test it blocked `run_command` twice and a
  `read_file` once. Without this hook, agy could change the machine outside Jarvis's safety gate (AGENTS.md §5).
- **No flag to replace its system prompt.** Jarvis's prompt was given as a plugin rule (`rules/AGENTS.md`), on top of
  agy's own coding-agent prompt. The binary has traces of custom agents with their own prompt and disabled tools
  (`--agent`, `CustomAgentSystemPromptConfig`, `disabledTools`), but how to define one was not found.
- **Permissions in print mode:** `toolPermission: strict` refused the schema read even with allow rules.
  `request-review` (agy's default) with session allow rules worked:
  `{"toolPermission": "request-review", "permissions": {"allow": ["read_file(~/.gemini/antigravity-cli/mcp/jarvis_jarvis/*)", "mcp(jarvis_jarvis/*)"]}}`
  (the `~` written out as the full home path).
- **Gemini CLI is not an alternative:** `gemini -p` (0.64.0) stops with "This client is no longer supported for
  Gemini Code Assist for individuals … migrate to the Antigravity suite".

**Test setup (a workspace plugin, so the owner's global agy config is untouched).** In the folder agy runs in (a
`git init` folder, so it is the workspace root):

```text
.agents/plugins/jarvis/
├── plugin.json        {"name": "jarvis"}
├── mcp_config.json    {"mcpServers": {"jarvis": {"command": "python3", "args": ["-I", "<mcp server>.py"]}}}
├── hooks.json         {"jarvis-gate": {"PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": "python3 -I ./gate.py", "timeout": 10}]}]}}
├── gate.py            reads the call on stdin; prints {"decision": "allow"} only for call_mcp_tool with ServerName jarvis…
│                      or a read of ~/.gemini/antigravity-cli/mcp/jarvis_jarvis/, else {"decision": "deny", "reason": …}
└── rules/AGENTS.md    Jarvis's system prompt
```

The plugin's server shows up as `jarvis_jarvis` (plugin name + server name). agy's own documentation is in
`~/.gemini/antigravity-cli/builtin/skills/agy-customizations/` (plugins, hooks, MCP, rules).

**Watch out:** agy writes each conversation to `~/.gemini/antigravity-cli/brain/` and `conversations/`. A plain
`agy -p` in `--mode plan` wrote an `implementation_plan.md` there instead of answering. The test left the fake schema
copies in `~/.gemini/antigravity-cli/mcp/jarvis_jarvis/` (harmless, can be deleted).

## 5. Codex CLI (version 0.172.0)

**Account:** logged in with ChatGPT, **plan: free**. Models offered: gpt-6-luna, gpt-5.6-luna, gpt-5.6-terra,
gpt-reserve (all with effort low … max).

**Free limit** (read from `account/rateLimits/read` on 2026-11-27): one limit per **30 days**
(`windowDurationMins` 43200), resetting around **2026-12-27**; **6 % used** after about 30 test turns; no credits on
the account. So roughly **400-500 short turns a month (about 15 a day)**. That is an estimate: turns with more tool
calls or a bigger model use more. OpenAI shows only a percentage, not a message count. At 100 % Codex stops until the
reset.

**What fits Jarvis (better than agy):**
- **`codex app-server`**: one warm process speaking JSON-RPC 2.0 over stdio (newline-delimited). Sequence:
  `initialize {clientInfo}` → notification `initialized` → `thread/start {model, cwd, sandbox: "read-only",
  approvalPolicy: "never", baseInstructions: <Jarvis prompt>, ephemeral: true}` → per request `turn/start {threadId,
  input: [{type: "text", text}], effort: "low"}`. Events: `item/agentMessage/delta` (reply pieces), `item/completed`
  (an item of type `mcpToolCall` with `tool` and `arguments`), `turn/completed`. The full protocol schema comes from
  `codex app-server generate-json-schema --out <dir>`.
- **`baseInstructions` replaces Codex's own coding prompt with Jarvis's**, which agy can't do.
- **Its own tools can be switched off** with feature flags: `--disable` shell_tool, unified_exec, image_generation,
  view_image, browser_use, computer_use, apps, sleep_tool, tool_suggest, multi_agent, hooks, memories, plus
  `-c web_search="disabled"`. In the test Codex never tried a tool of its own.
- **MCP server for this session only** with `-c` (no change to `~/.codex/config.toml`):
  `mcp_servers.jarvis.command="python3"`, `mcp_servers.jarvis.args=[…]`, and
  **`mcp_servers.jarvis.default_tools_approval_mode="approve"`** (without it every call failed: "MCP tool call requires
  approval, but approval policy is never"). The owner's own `rea` server was turned off with
  `mcp_servers.rea.enabled=false`.

**Catches:**
- **The "code mode" host must stay on** (feature `code_mode_host`). Codex reaches MCP tools through it; with it
  disabled, Jarvis's tools were connected but never called. It is a script runner, so the **read-only sandbox must
  stay on**: it can't change the machine then, but it can still read files.
- `codex exec --json` (one request per process) also works and needs the same flags; one cold request took about
  10 s.
- About 40-50 k input tokens per turn with Codex's own prompt (`codex exec`), most of it cached. Not measured with
  `baseInstructions`.

## 6. Other ideas looked at and dropped (same day)

- **Claude for speech-to-text, instead of Groq Whisper:** not possible. The Claude API takes text, images and PDFs,
  not audio. Claude could only take over the text step after transcription: the merge of two disagreeing
  transcripts (`stt/whisper.py`, today `gpt-oss-20b` on Groq in ~0.4 s), probably Haiku. Not tested. The Gemini API
  does take audio input; not tested either.
- **GitHub Copilot as the brain:** built for coding, no approved way to call it from an app (the private Copilot API
  through a login token breaks GitHub's terms). GitHub Models is the legal OpenAI-style route, but its free tier is
  for trying things out. It fits better as a coding agent (v1.34) than as the brain.
- **Antigravity IDE as the brain:** a desktop editor with no headless mode. `agy` (§4) is the usable part.
- **Using an Antigravity login token in other apps** (proxy tools that reuse its OAuth): not allowed by Google's
  terms; reportedly gets accounts suspended. Only Google's own `agy` was used.

## 7. If one of these is chosen: what it would take

The pieces already exist: `brain/router.py` picks the brain and rests one after a failure, `brain/claude/mcp_server.py`
serves Jarvis's tools over stdio MCP, and every tool call goes through the gate (origin per brain, as Groq does).

1. A new brain subfolder (AGENTS.md §3), e.g. `brain/codex/` or `brain/agy/`, with one warm process like
   `brain/claude/agent.py`, turning that CLI's events into Jarvis's ("text", "tool", "done").
2. Reuse `mcp_server.py` as the tool server (it already relays to the daemon and the gate).
3. Block the CLI's own tools: feature flags and the read-only sandbox for Codex; the gate hook for agy. A test must
   check that no built-in tool can run.
4. A prompt ending without the escalate rule, or with a clearer one (§3.3 notes).
5. A setting in `brain.providers` (today `claude, groq`) and the router's failure kinds, including "usage limit
   reached" words for each CLI.
6. Timings recorded (AGENTS.md §6) and a usertest (`usertests/brain.py`).

## 8. Open questions for the decision

- Will the ChatGPT plan stay free? On free, Codex only lasts a few days of real use a month.
- Is about 5-7 s (Codex) or about 10 s (agy) per action acceptable when Claude is gone?
- Try Claude Sonnet 4.6 through `agy`? It is on the Antigravity plan and might be closer to today's quality; its
  speed through agy was not measured.
- Can an agy custom agent (`--agent`) replace its prompt and drop its 60 tools? That would make agy faster and safer.
- Second use of the same tool in one agy conversation: does the schema read happen only once?
- Real results through the live daemon (the tests used a fake server) and longer conversations (context growth,
  rollover as D53).
