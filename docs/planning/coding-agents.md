# Coding agents and Claude Desktop (v1.34, D182) — status and handoff

**Start here when you come back to this feature.** One page with what was decided, what is built, how it works,
every bug found and fixed, what is still open, and how to pick it up again. Step log with test numbers:
[updates/v1/v1.34.md](../../updates/v1/v1.34.md). Decision: D182 in [decisions.md](../overview/decisions.md).
Bugs: F185-F193 in [BUGS.md](../fixes/BUGS.md).

| | |
|---|---|
| **Last updated** | 2026-11-26 |
| **Status** | parts 1-3 of 4 built and tested; part 4 (Claude Desktop) not started |
| **Tests** | `uv run pytest`: 1223 passed (59 of them in `test_agents.py` + `test_agent_jobs.py`); app: 91 passed |
| **Committed?** | no: everything since commit `0ea411f` is in the working tree, uncommitted |
| **Needs from you** | restart Jarvis on the new code; install the phone app; the live checks in §9 |

---

## 1. What this is (the owner's design, decided 2026-11-26)

Moved out of v2 (M8, D22) into v1 at the owner's request. Jarvis is a **voice remote control** for coding agents,
not a second coder: Claude Code or Codex do the work in their own sessions; Jarvis starts them, passes your words
on, says when they finish, and remembers only what was asked and what was answered.

The owner's rules, as decided in conversation:
1. **Cheapest first, three layers.** Instant rules with no model for most commands; talk mode; a separate coding
   context (the "coding desk") only when a request needs thinking. Jarvis's everyday brain is not used to pass
   words to or from an agent.
2. **One chat per task.** New task = new herdr tab = new agent session with a clean context. Follow-ups go to the
   same session; the agent manages its own context (Claude Code's own window, compacting).
3. **Input and output only.** Jarvis keeps the prompts it sent and the start of each answer. Never the agent's
   screen while it works, its tool calls, commands, file contents or diffs.
4. **The read-back.** At safety level `free` a prompt is *shown* on the screens for 3 seconds, not spoken, so you
   can read it and say "stop"; at `task` / `ask` it is read back and sent on your yes.
5. **Never answer an agent's own question** (a permission, "do you trust this folder?"): Jarvis tells you and
   leaves it to you.
6. Other v2 items (Bridge backend B, Spotify, judge-verified sending, updater, automations editor, mascot ports)
   stay in v2. A CLI brain such as Antigravity through MCP may be tried after v1 (D181).

## 2. What you can say now

| Say | What happens | How |
|---|---|---|
| "what are my agents doing", "what's Claude Code doing", "is Codex done" | each agent and its state | rule, no model |
| "what did Claude Code say", "read me what the agent in site said" | its last answer; long ones on the Chat page, the start spoken | rule |
| "show me Claude Code", "go to Codex on portfolio project" | its window comes up (herdr's, or the terminal it runs in) | rule |
| "open Claude Code in Jarvis", "start a new Codex session in my portfolio site project" | a new herdr tab and session in that project | rule |
| "have Claude Code add dark mode to my site", "open Claude Code in workspace 4 and in it open my … folder" | the same, with a task / a workspace; Claude picks out the project | the coding desk |
| "tell Claude Code to use blue instead", "tell it to …", "ask Codex …" | a prompt, read back first (§1.4) | rule |
| "stop Claude Code" | Escape: it stops its step and keeps the session | rule |
| "close that job" | closes a tab Jarvis started (never your own sessions) | rule |
| "connect me to Claude Code" … "back to Jarvis" | talk mode: everything you say goes to that agent | rule |
| (nothing) | when an agent finishes, Jarvis says its answer; when it waits for you, what it wants to run | the follower, no model |

Plain "Claude" always means the Claude Desktop app, never an agent. Web UI: the **Agents** tab. Phone: the
**Coding agents** card on Home (only while an agent runs).

## 3. How it works (where to look in the code)

```
 you ─► rules (fastpath/agent_rules.py) ──────────────┐
     └► Claude: the coding desk (orchestrator.is_coding ─► router.chain(coding=True)) ─► tool coding_agent
                                                       ▼
            safety gate (Spec.check, then read-back: policy.READ_BACK / controls.countdown(shown=True))
                                                       ▼
   actions/agents.py (list, read, show, talk)  +  actions/agent_jobs.py (start, prompt, stop, close, record)
                                                       ▼
   hands/herdr.py (herdr CLI: jobs in its "jarvis" workspace)  +  hands/claude_sessions.py (Claude Code anywhere)
                                                       ▼
   services/coding.py: follows an agent after a prompt, says when it's done; talk mode
```

| File | What it does |
|---|---|
| `jarvis/hands/herdr.py` | herdr's JSON CLI: agents, find (never guesses), last answer from a screen, show; Jarvis's workspace and tabs, start (waits until ready), confirmed prompts (resent once only if they never arrived), Escape, close, moving herdr's window to a workspace |
| `jarvis/hands/claude_sessions.py` | Claude Code sessions in **any** terminal from Claude Code's own files: `~/.claude/sessions/<pid>.json` (folder, status busy / shell / waiting / idle, `waitingFor`; never the `.key` files) and the end (512 KB) of the transcript (last prompt, final answer, title, what a waiting session wants to run); typing a prompt into its terminal only when its window is in front |
| `jarvis/actions/agents.py` | `agent.list`, `agent.read`, `agent.show`, `agent.talk`; the agent list (`live`), picking one (`pick`, "it" = the one used last), `brief()` (the spoken start of a long answer) |
| `jarvis/actions/agent_jobs.py` | `agent.start`, `agent.prompt`, `agent.stop`, `agent.close`; project folders (`project()`: roots, "which is in documents", small misspellings, never a guess); `~/.jarvis/data/agents.json`; the coding desk's snapshot (`context`); the page's data (`overview`) |
| `jarvis/brain/fastpath/agent_rules.py` | the instant rules (an agent word is always needed; a sentence with two requests is left to Claude) |
| `jarvis/brain/claude/prompts.py` | all system prompts, including the coding desk's (`coding_prompt`) |
| `jarvis/brain/claude/agent.py`, `mcp_server.py` | `Claude(coding=True)`: its own prompt, only the `coding_agent` tool (allow-list), 100 k-token context |
| `jarvis/brain/router.py`, `orchestrator.py` | coding requests go to the coding desk first, then Haiku; one Claude plan: a limit rests all three processes; `coding_snapshot()` |
| `jarvis/brain/claude/schemas.py`, `tools.py` | Claude's `coding_agent` tool (list, read, show, start, prompt, stop, close, talk); agent text marked `<untrusted>` |
| `jarvis/services/coding.py` | the follower (every 2 s, no model; says the answer or the question; sends a waiting first task after "trust this folder?"); talk mode |
| `jarvis/actions/policy.py`, `gate.py`, `services/controls.py` | the read-back; `Spec.check` (fail at once, before any question or countdown) |
| `ui/web/src/pages/Agents.vue` | the Agents page (command `agents`; buttons are gate actions) |
| `mobile/lib/home_cards.dart` | the phone's Agents card and the shared `Polling` mixin |
| `tests/test_agents.py`, `test_agent_jobs.py`, `fake_agents.py`; fixtures `fake`, `sessions` in `conftest.py` | 59 tests with a fake herdr, a fake Hyprland and a fake `~/.claude` |
| `usertests/agents.py` | the hand-run check on your real herdr and sessions (see §9) |

**Settings** (`~/.jarvis/config/config.toml`): `agents.default` (blank = Omarchy's default = Claude Code),
`agents.roots` (`["~/Documents", "~/Projects"]`: where a spoken project name is looked for).
**Data:** `~/.jarvis/data/agents.json` (jobs Jarvis started; the last 200 prompts with the start of each answer).

**Safety.** `agent.list` / `agent.read`: read. `agent.show`: view. `agent.start` / `agent.prompt`: the read-back
(§1.4); from the phone at `free`, the fingerprint (D174). `agent.stop`: change. `agent.close`: loss, only Jarvis's
own jobs. Agents start with no permission flags at all, so they behave as your own Claude Code / Codex settings say.

## 4. Built, part by part

- **Part 1, see (built):** list, read, show agents in herdr; the rules; Claude's tool; long answers shown, their
  start spoken.
- **Part 2, act (built, tried live):** start jobs (one session per task) with project matching, prompts with the
  read-back, follow-ups ("tell it …"), stop, close, talk mode, "it's done" spoken, the job record.
- **Part 3, know (built):** the coding desk (its own Claude process and context); "waiting for you" read exactly
  from Claude Code's status file with what it wants to run; Agents page (web); Agents card (phone).
- **Part 4, Claude Desktop (not started):** see §7.

## 5. Bugs found and fixed (all fixed 2026-11-26; details in BUGS.md)

| Bug | What went wrong | What changed |
|---|---|---|
| F185 | "Your agents are doing nothing" while Claude Code worked in an ordinary terminal (part 1 only asked herdr) | Claude Code sessions are found anywhere from Claude Code's own files (`hands/claude_sessions.py`) |
| F186 | "What my agents are doing?" wasn't an instant rule | the rule accepts that word order |
| F187 | Jarvis's warmed Claude process was stopped as "idle" seconds after key-down (82 times in the log), so a request after a long sentence waited ~5 s for a cold start (a v1.12 bug) | a started process counts as used at its start |
| F188 | "Northwend email folder which is in documents folder" found no project | "which is in …" picks where to look; small misspellings match; the read-back names the folder |
| F189 | "Open Claude Code in workspace 4 and in Claude Code open my … folder" was taken whole as a project name | two requests in one sentence go to Claude; `agent.start` takes a workspace |
| F190 | a start that could never run was counted down for 3 s first | `Spec.check`: the gate checks before any question or countdown |
| F191 | "close my agents" counted down a close of your own session before refusing it | refused at once |
| F192 | Claude searched files three times before starting a job (~5 s) | the tool says Jarvis finds the folder itself |
| F193 | Claude made up a task for "open Claude Code in … folder" | the tool says opening a project is no task |

Also found and fixed during the live tests (no F-number; part of building it):
- In a folder Claude Code hadn't seen, it asks "Do you trust this folder?" and the start failed: now Jarvis says so,
  shows the window, and sends the task after you answer it.
- The first prompt, sent the moment herdr said the agent started, was lost: now Jarvis waits until it is ready, lets
  the screen settle 1 s, and confirms the prompt arrived (resending once only if its words never appeared).
- Claude Code's own screen marks (❯, its logo, "✻ Brewed …", "⏵⏵ auto mode") leaked into answers read from a screen.
- A quick answer (under 2 s) was announced only after 20 s.
- Two agents in one folder sounded the same: now named with their tab or Claude Code's title.
- A folder hint also matched herdr's workspace label; Claude Code's prompt box slipped past the filter.

## 6. Known issues and what is still open

1. **Not tried live yet** (Jarvis must restart on the new code): the coding desk; the Agents page with real agents;
   "waiting for you" on a real permission prompt; talk mode by voice.
2. **The phone app** with the Agents card is built (APK 37.1 MB) but **not installed** (no phone was on USB).
3. **Codex is untested live.** Its answers are read from its own rollout files since D186
   (`hands/codex_sessions.py`); the screen only when none is found for its folder.
4. **Your Claude Code runs in "auto mode"** (your own setting): it rarely asks permission, so "waiting for you"
   will mostly be questions, not permissions.
5. **From the phone at `free`**, a prompt is shown for 3 seconds like at the PC, with no fingerprint (owner's answer,
   D186). Every other phone countdown is still the fingerprint (D174).
6. **File sizes:** `services/conversation.py` is at 597 lines (limit 600): split it before adding anything to it.
   `tests/test_hands.py` (603) and `tests/test_browser.py` (601) were already over the limit before this work.
7. **Herdr's window and the scratchpad:** "on workspace 4" moves herdr's window out of the scratchpad if you keep it
   there.
8. **Part 4 (Claude Desktop)** is not built.

## 7. Part 4, Claude Desktop (the plan, not started)

- "What's open in Claude Desktop?" -> read its window with OCR (`hands/screen.py`): the open chat and its last reply.
- "Ask Claude Desktop to …" -> focus its window (checked to be in front, as for terminals), click its message box
  (OCR, or the screen agent from v1.30 when OCR can't find it), type the prompt, Enter; with the same read-back
  (§1.4) and `Spec.check`.
- Kinds `claudedesktop.read` (read) and `claudedesktop.prompt` (in `policy.READ_BACK`); rules ("what's in Claude
  Desktop", "ask Claude Desktop to …"); in the coding desk's tool or its own; a usertest; tests with a fake window.
- Not chosen: the accessibility tree (needs a flag at Electron start and a new library) and a debug port (would let
  any program drive your Claude account).
- `claude-desktop` is installed at `/usr/bin/claude-desktop` (an Electron app).

## 8. How to pick this up again

1. Read §6. Check `docs/fixes/BUGS.md` for anything `open` (AGENTS.md §0: bugs first) and the latest log:
   `grep -E "agent\.|coding|WARNING" ~/.jarvis/logs/jarvis.log | tail -40`.
2. `uv run pytest -q tests/test_agents.py tests/test_agent_jobs.py` (should be 59 passed) and `uv run ruff check .`.
3. Look at your agents the way Jarvis does: `python usertests/agents.py` (read only).
4. Next work: the live checks (§9), then part 4 (§7). When part 4 is done, write it into `updates/v1/v1.34.md`
   (Part 4 section, tests, timings) and set v1.34 **done** in `updates/v1/README.md` and BUILD-ORDER.md.

## 9. Live checks for you

| Check | How | Should see |
|---|---|---|
| The list | restart Jarvis (`systemctl --user restart jarvis`), say "what are my agents doing" | your Claude Code sessions with their state, in under a second |
| A job | "open Claude Code in Jarvis", then "tell it to reply with the word ready" | the prompt shown for 3 s (free) or read back (task); then "Claude Code in Jarvis finished: ready" |
| The coding desk | "have Claude Code list the files in my northwind email template project" | the log shows `claude started … ` for the coding desk and the job starts; your everyday Claude is not used |
| Waiting | in a Claude Code session, ask for something that needs permission | "Claude Code in … is waiting for you. It wants to run …" |
| Talk mode | "connect me to Claude Code", say something, "back to Jarvis" | each sentence goes to it; its answers are spoken |
| Web | the Agents tab (or `python run.py ctl open_ui page=agents`) | each agent with its lamp; Read / Show / Stop |
| Phone | `python usertests/phone_app.py --install` (phone on USB), then Home | the Coding agents card while an agent runs |
| By hand, no voice | `python usertests/agents.py --read "claude code"`; `--start jarvis --task "Reply with just the word ready." --no-show --wait 120`; `--close "" --hint reply-just` | the exact answer; a job started, answered and closed |

## 10. Costs

Claude Code jobs use the same Claude plan as Jarvis's brain. The rules, talk mode and the follower use no model;
the coding desk is used only for requests that need thinking, and its context holds only prompts and answers
(~200 tokens an exchange). Each `claude` process takes about 400 MB of RAM (measured: 417 MB). No new library.
