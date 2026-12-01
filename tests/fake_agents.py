"""Fakes for the coding-agent tests (v1.34, D182): a herdr CLI and a ~/.claude folder, so no test ever touches your
real herdr session, your Claude Code sessions or your windows.

    FakeHerdr()                      tools.EXEC standing in for `herdr` (the `fake` fixture in conftest.py installs it)
    _session(home, pid, rows=ROWS)   a Claude Code session's status file and transcript in a fake ~/.claude
    prompted(fake)                   the (pane, text) of every prompt sent through the fake herdr
"""

import json
import subprocess

from jarvis.hands import claude_sessions

# a Claude Code screen as herdr's recent-unwrapped read returns it: an earlier exchange, the last prompt, the
# answer, then the TUI's prompt box and hints (which are never part of an answer)
CLAUDE_SCREEN = """> add a readme
⏺ Added README.md with the install steps.
> add a dark mode toggle to the header
⏺ Done. I added a theme toggle in header.tsx and saved the choice in localStorage.
  The colours come from theme.css.
╭──────────────────────────────────────╮
│ >                                    │
╰──────────────────────────────────────╯
  ? for shortcuts                       Context 12% used
"""
AGENTS = [{"name": "", "agent": "claude", "agent_status": "idle", "pane_id": "w1:p1",
           "cwd": "/home/me/Projects/site", "workspace_id": "w1", "tab_id": "w1:t1"},
          {"name": "", "agent": "codex", "agent_status": "blocked", "pane_id": "w1:p2",
           "cwd": "/home/me/Documents/Jarvis", "workspace_id": "w1", "tab_id": "w1:t2"}]


class FakeHerdr:
    """tools.EXEC standing in for the herdr CLI: answers list / read / focus from AGENTS, records each call."""

    def __init__(self, agents_=None, fail: str = ""):
        self.agents, self.fail, self.calls = AGENTS if agents_ is None else agents_, fail, []

    def __call__(self, args, timeout, stdin):
        assert args[0] == "herdr" and timeout > 0  # always an argument list with a timeout
        self.calls.append(args[1:])
        if self.fail:
            return subprocess.CompletedProcess(args, 1, "", self.fail)
        what = tuple(args[1:3])
        result = {("workspace", "list"): {"workspaces": [{"workspace_id": "w1", "label": "jarvis"}]},
                  ("tab", "list"): {"tabs": [{"tab_id": "w1:t1", "label": "site"}, {"tab_id": "w1:t2", "label": "1"},
                                             {"tab_id": "w1:t9", "label": "dark-mode"}]},
                  ("agent", "list"): {"agents": self.agents},
                  ("tab", "create"): {"tab": {"tab_id": "w1:t9"}, "root_pane": {"pane_id": "w1:p9"}},
                  ("agent", "get"): {"agent": {"interactive_ready": True}},
                  ("pane", "process-info"): {"process_info": {"foreground_processes": []}},
                  ("workspace", "create"): {"workspace": {"workspace_id": "w2"}}}.get(what, {})
        if what == ("pane", "read"):
            return subprocess.CompletedProcess(args, 0, CLAUDE_SCREEN, "")
        return subprocess.CompletedProcess(args, 0, json.dumps({"id": "x", "result": result}), "")


def prompted(fake: FakeHerdr) -> list[tuple[str, str]]:
    """(pane, text) of every prompt sent through the fake herdr."""
    return [(call[2], call[3]) for call in fake.calls if call[:2] == ["agent", "prompt"]]


# ---------- a fake ~/.claude (F185) ----------

def _session(home, pid, status="idle", entrypoint="cli", rows=(), session="s1", folder="/home/me/Projects/site"):
    """A fake ~/.claude: the session's status file and its transcript (JSON lines)."""
    (home / "sessions").mkdir(parents=True, exist_ok=True)
    (home / "sessions" / f"{pid}.json").write_text(json.dumps(
        {"pid": pid, "sessionId": session, "cwd": folder, "procStart": "77", "kind": "interactive",
         "entrypoint": entrypoint, "name": "site-1", "status": status, "startedAt": pid}))
    (home / "sessions" / f"{pid}.abc.key").write_text("SECRET")  # never read
    path = claude_sessions.transcript(folder, session)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n")


def _says(role, *blocks):
    """One transcript row: a user prompt (a string) or an assistant message with these content blocks."""
    if role == "user":
        return {"type": "user", "message": {"role": "user", "content": blocks[0]}}
    return {"type": "assistant", "message": {"role": "assistant", "content": list(blocks)}}


ROWS = [_says("user", "add a readme"), _says("assistant", {"type": "text", "text": "Added README.md."}),
        {"type": "ai-title", "aiTitle": "Dark mode for the site"},
        _says("user", "add a dark mode toggle"),
        _says("assistant", {"type": "thinking", "thinking": "hmm"}, {"type": "text", "text": "Let me look first."}),
        _says("assistant", {"type": "tool_use", "name": "Read", "input": {}}),
        {"type": "user", "message": {"role": "user", "content": [{"type": "tool_result", "content": "file"}]}},
        _says("user", "<local-command-stdout>ok</local-command-stdout>"),
        _says("assistant", {"type": "text", "text": "Done. The toggle is in header.tsx."})]
