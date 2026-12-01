"""Claude Code sessions in any terminal (v1.34, F185): found and read from Claude Code's own files, not the screen.

    claude_sessions.sessions()        -> [herdr.Agent(kind="claude", pid=…, session=<transcript>, title=…)]
    claude_sessions.exchange(agent)   -> (the last prompt, the answer to it)
    claude_sessions.transcript_of(pid) -> the transcript of the Claude Code running as `pid` (herdr jobs too)
    claude_sessions.show(agent)       -> the session's terminal window to the front
    claude_sessions.send(agent, text) -> typed into that window and Enter pressed (part 2)

Part 1 only asked herdr, so a Claude Code working in an ordinary terminal was "nothing running" (F185). Claude Code
keeps a small status file per running session, `~/.claude/sessions/<pid>.json` (session id, folder, name, status
busy / idle), and the conversation in `~/.claude/projects/<folder with / as ->/<session id>.jsonl`. Jarvis reads:
  - only the `.json` status files (never the `.key` files next to them);
  - only the END of a transcript (TAIL_BYTES): transcripts reach 25 MB, and only the last exchange is wanted.
A status file whose process is gone, or whose pid now belongs to another program (its start time differs), is
skipped. Jarvis's own brain (`claude -p`, entrypoint "sdk-cli") is never listed. Sessions running inside herdr
are left to herdr's list, so each agent is listed once.
"""

import json
from pathlib import Path

from jarvis.hands import herdr, hyprland, keymouse, tools

TAIL_BYTES = 512 * 1024  # the last exchange always fits; a 25 MB transcript is never read whole
FOCUS_S = 2.0  # how long a terminal may take to come to the front before Jarvis gives up (and types nothing)
# Claude Code's status words -> the states Jarvis says (herdr.STATES). Read from Claude Code 2.1 itself (part 3):
# busy = thinking, shell = running a command, waiting = a question or permission dialog is open for you (its
# "waitingFor" says which), idle = ready for the next prompt
STATUS = {"busy": "working", "shell": "working", "waiting": "blocked", "idle": "idle"}


def home() -> Path:
    """Claude Code's folder (~/.claude). Tests point Path.home() at a temporary folder."""
    return Path.home() / ".claude"


def _start_time(pid: int) -> str:
    """The process's start time (field 22 of /proc/<pid>/stat), '' when it is gone."""
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return ""
    return stat.rsplit(")", 1)[-1].split()[19]  # after the command name, which may hold spaces


def _inside_herdr(pid: int) -> bool:
    """Is this process running inside herdr (herdr lists it itself)?"""
    for _ in range(8):
        pid = herdr.parent(pid)
        if pid <= 1:
            return False
        try:
            if Path(f"/proc/{pid}/comm").read_text().strip() == "herdr":
                return True
        except OSError:
            return False
    return False


def transcript(folder: str, session_id: str) -> Path:
    """Where Claude Code keeps a session's conversation: every character but letters and digits becomes '-'."""
    encoded = "".join(c if c.isalnum() else "-" for c in folder)
    return home() / "projects" / encoded / f"{session_id}.jsonl"


def transcript_of(pid: int) -> tuple[str, str]:
    """(transcript file, title) of the Claude Code session running as `pid`, or ('', '') when unknown. Used for
    Claude Code inside herdr too: its answer is read exactly from here instead of from herdr's screen."""
    try:
        info = json.loads((home() / "sessions" / f"{pid}.json").read_text())
    except (OSError, ValueError):
        return "", ""
    path = transcript(str(info.get("cwd") or ""), str(info.get("sessionId") or ""))
    return (str(path), _title(_tail(path))) if path.exists() else ("", "")


def sessions() -> list[herdr.Agent]:
    """Every live, interactive Claude Code session outside herdr, newest first."""
    found = []  # (started at, agent)
    for file in (home() / "sessions").glob("*.json"):
        try:
            info = json.loads(file.read_text())
            pid = int(info["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            continue  # being written, or not a session file
        if info.get("entrypoint") != "cli" or info.get("kind") != "interactive":
            continue  # Jarvis's own brain is "sdk-cli"; a `claude -p` run is not a session you work in
        if not _start_time(pid) or _start_time(pid) != str(info.get("procStart", "")) or _inside_herdr(pid):
            continue  # gone, the pid was reused, or herdr already lists it
        folder = str(info.get("cwd") or "")
        path = transcript(folder, str(info.get("sessionId") or ""))
        agent = herdr.Agent(name=str(info.get("name") or ""), kind="claude",
                            status=STATUS.get(str(info.get("status")), "unknown"), pane="", folder=folder,
                            workspace="", tab="", pid=pid, session=str(path), title=_title(_tail(path)),
                            waiting_for=str(info.get("waitingFor") or "") if info.get("status") == "waiting" else "")
        found.append((float(info.get("startedAt") or 0), agent))
    return [agent for _, agent in sorted(found, key=lambda pair: -pair[0])]


def _tail(path: Path) -> list[dict]:
    """The rows at the end of a transcript (JSON lines); [] when it can't be read."""
    try:
        with path.open("rb") as stream:
            size = stream.seek(0, 2)
            stream.seek(max(0, size - TAIL_BYTES))
            data = stream.read()
    except OSError:
        return []
    lines = data.split(b"\n")[1 if size > TAIL_BYTES else 0:]  # the first line may be cut in half
    rows = []
    for line in lines:
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue
    return rows


def _title(rows: list[dict]) -> str:
    """Claude Code's latest title for the session ('' when it has none yet)."""
    return next((str(r.get("aiTitle")) for r in reversed(rows) if r.get("type") == "ai-title"), "")


def _prompt_text(message: dict) -> str:
    """What the user typed, from a user row ('' for tool results and Claude Code's own notes)."""
    content = message.get("content")
    if isinstance(content, list):
        if any(isinstance(c, dict) and c.get("type") == "tool_result" for c in content):
            return ""
        content = " ".join(str(c.get("text", "")) for c in content if isinstance(c, dict) and c.get("type") == "text")
    text = str(content or "").strip()
    return "" if text.startswith("<") else text  # <command-name>, <local-command-stdout> …: not typed by the user


def exchange(agent: herdr.Agent) -> tuple[str, str]:
    """(the last prompt, the answer to it). The answer is the text written after the last tool call: the
    narration before tool calls is not the answer. Thinking is never included."""
    prompt, answer = "", []
    for row in _tail(Path(agent.session)):
        message = row.get("message") or {}
        if row.get("isSidechain"):
            continue  # a subagent's own conversation
        if row.get("type") == "user" and (typed := _prompt_text(message)):
            prompt, answer = typed, []
        elif row.get("type") == "assistant":
            for block in message.get("content") or []:
                if block.get("type") == "tool_use":
                    answer = []
                elif block.get("type") == "text" and str(block.get("text", "")).strip():
                    answer.append(str(block["text"]).strip())
    return prompt, "\n\n".join(answer)


def pending(agent: herdr.Agent) -> str:
    """What a waiting session wants to do, from its transcript's last tool call that has no result yet
    ("Bash: npm install"), or ''. Shown with its question, so the owner knows what they are allowing."""
    calls, done = {}, set()
    for row in _tail(Path(agent.session)):
        for block in (row.get("message") or {}).get("content") or []:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                calls[block.get("id")] = block
            elif block.get("type") == "tool_result":
                done.add(block.get("tool_use_id"))
    waiting = [c for i, c in calls.items() if i not in done]
    if not waiting:
        return ""
    call = waiting[-1]
    given = call.get("input") or {}
    detail = given.get("command") or given.get("file_path") or given.get("url") or given.get("description") or ""
    return f"{call.get('name', 'a tool')}: {' '.join(str(detail).split())[:160]}".rstrip(": ")


def show(agent: herdr.Agent) -> str:
    """Bring the session's terminal window to the front."""
    _focus(agent)
    return f"Showing {agent.spoken}."


def _focus(agent: herdr.Agent) -> None:
    """Bring the session's terminal to the front and make sure it really is in front: keys must never land in
    another window (Kayra: a batch once typed into the wrong window)."""
    found = herdr.window_above({agent.pid})
    if found is None:
        raise tools.Unavailable(f"I can't find the window {agent.spoken} runs in")
    herdr.bring_up(found)
    if not tools.wait_for(lambda: (hyprland.active() or _NONE).address == found["address"], FOCUS_S):
        raise RuntimeError(f"{agent.spoken}'s window didn't come to the front, so I typed nothing")


def send(agent: herdr.Agent, text: str) -> None:
    """Type a prompt into the session's terminal and press Enter. One line: a newline would send it early."""
    _focus(agent)
    keymouse.type_text(" ".join(text.split()))
    keymouse.press_keys("Return")


def interrupt(agent: herdr.Agent) -> None:
    """Escape to the session: Claude Code stops the current step and keeps the session."""
    _focus(agent)
    keymouse.press_keys("Escape")


class _Nothing:
    """Stands in for "no focused window" in the check above."""
    address = ""


_NONE = _Nothing()

