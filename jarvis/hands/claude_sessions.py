"""Claude Code sessions in any terminal (v1.34, F185): found and read from Claude Code's own files, not the screen.

    claude_sessions.sessions()          -> [Agent(kind="claude", pid=…, session=<transcript>, title=…)]
    claude_sessions.exchange(agent)     -> (the last prompt, the answer to it)
    claude_sessions.pending(agent)      -> what a waiting session wants to run ("Bash: npm install")
    claude_sessions.question(agent)     -> (its question, its choices, numbered?) for the owner to answer (F212)
    claude_sessions.trusted(folder)     -> has Claude Code's "do you trust this folder?" been answered yes there

Claude Code keeps a small status file per running session, `~/.claude/sessions/<pid>.json` (session id, folder,
name, status busy / idle / waiting), and the conversation in `~/.claude/projects/<folder, / as ->/<id>.jsonl`.
Jarvis reads:
  - only the `.json` status files (never the `.key` files next to them);
  - only the END of a transcript (TAIL_BYTES): transcripts reach 25 MB, and only the last exchange is wanted;
  - from `~/.claude.json`, only each folder's `hasTrustDialogAccepted` (D195).
A status file whose process is gone, or whose pid now belongs to another program (its start time differs), is
skipped. Jarvis's own brain (`claude -p`, entrypoint "sdk-cli") is never listed.

D195, checked live on 2026-11-28: in a folder it has not been trusted in, Claude Code shows "do you trust this
folder?" BEFORE it writes its status file. Such a process is listed too, as waiting for you ("trust").
"""

import json
from pathlib import Path

from jarvis.hands import coding_agents
from jarvis.hands.coding_agents import Agent

TAIL_BYTES = 512 * 1024  # the last exchange always fits; a 25 MB transcript is never read whole
# Claude Code's status words -> the states Jarvis says (coding_agents.STATES). Read from Claude Code 2.1 itself:
# busy = thinking, shell = running a command, waiting = a question or permission dialog is open for you (its
# "waitingFor" says which), idle = ready for the next prompt
STATUS = {"busy": "working", "shell": "working", "waiting": "blocked", "idle": "idle"}
# a `claude` process with one of these is not an interactive session (Jarvis's brain, Claude Desktop, --bg)
NOT_INTERACTIVE = {"-p", "--print", "--output-format", "--input-format", "--sdk-url", "--bg", "--background"}
TRUST_QUESTION = "Is this a project you created or one you trust?"
TRUST_CHOICES = ["No, exit", "Yes, I trust this folder"]  # Claude Code's own words; the cursor starts on "No"
# a permission dialog's choices (Claude Code 2.1, read live 2026-11-28); the second one's own words name the command
PERMISSION_CHOICES = ["Yes", "Yes, and don't ask again", "No, and tell Claude what to do differently"]


def home() -> Path:
    """Claude Code's folder (~/.claude; its ~/.claude.json is next to it). Tests point it at a temporary folder."""
    return Path.home() / ".claude"


def transcript(folder: str, session_id: str) -> Path:
    """Where Claude Code keeps a session's conversation: every character but letters and digits becomes '-'."""
    encoded = "".join(c if c.isalnum() else "-" for c in folder)
    return home() / "projects" / encoded / f"{session_id}.jsonl"


def sessions() -> list[Agent]:
    """Every live, interactive Claude Code session, newest first; then (D195) those still asking whether you trust
    their folder, which have no status file yet."""
    found, listed = [], set()  # (started at, agent); the pids with a status file
    for file in (home() / "sessions").glob("*.json"):
        try:
            info = json.loads(file.read_text())
            pid = int(info["pid"])
        except (OSError, ValueError, KeyError, TypeError):
            continue  # being written, or not a session file
        if info.get("entrypoint") != "cli" or info.get("kind") != "interactive":
            continue  # Jarvis's own brain is "sdk-cli"; a `claude -p` run is not a session you work in
        start = coding_agents.started(pid)
        if not start or start != str(info.get("procStart", "")):
            continue  # gone, or the pid was reused
        listed.add(pid)
        folder = str(info.get("cwd") or "")
        path = transcript(folder, str(info.get("sessionId") or ""))
        agent = Agent(name=str(info.get("name") or ""), kind="claude",
                      status=STATUS.get(str(info.get("status")), "unknown"), folder=folder, pid=pid,
                      session=str(path), title=_title(_tail(path)),
                      waiting_for=str(info.get("waitingFor") or "") if info.get("status") == "waiting" else "")
        found.append((float(info.get("startedAt") or 0), agent))
    newest = [agent for _, agent in sorted(found, key=lambda pair: -pair[0])]
    return newest + _asking_trust(listed)


def _interactive(args: list[str]) -> bool:
    """Is this `claude` command line a session you work in (not `claude -p`, Claude Desktop's SDK run, or --bg)?"""
    return not NOT_INTERACTIVE.intersection(args)


def _asking_trust(listed: set[int]) -> list[Agent]:
    """Claude Code processes with no status file whose folder isn't trusted: they show "do you trust this folder?"
    (D195; the live check found no status file is written until it is answered)."""
    asking = []
    for proc in coding_agents.processes():
        pid = proc["pid"]
        if proc["comm"] != "claude" or pid in listed or not _interactive(proc["args"]):
            continue
        if not coding_agents.has_tty(pid):  # a session you work in always has a terminal
            continue
        folder = coding_agents.cwd(pid)
        if folder and not trusted(folder):
            name = proc["args"][proc["args"].index("--name") + 1] if "--name" in proc["args"][:-1] else ""
            asking.append(Agent(name=name, kind="claude", status="blocked", folder=folder, pid=pid,
                                waiting_for="trust"))
    return asking


def trusted(folder: str) -> bool:
    """Has "do you trust this folder?" been answered yes for this folder or a folder above it? Read from Claude
    Code's own ~/.claude.json, only the `projects` table's hasTrustDialogAccepted (nothing else in it is used)."""
    try:
        projects = json.loads((home().parent / ".claude.json").read_text()).get("projects") or {}
    except (OSError, ValueError, AttributeError):
        return False  # unreadable: Jarvis says it may ask, never that it won't
    path = Path(folder)
    return any(bool((projects.get(str(p)) or {}).get("hasTrustDialogAccepted")) for p in (path, *path.parents))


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


def exchange(agent: Agent) -> tuple[str, str]:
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


def _waiting_call(agent: Agent) -> dict:
    """The transcript's last tool call that has no result yet ({} when there is none)."""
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
    return waiting[-1] if waiting else {}


def pending(agent: Agent) -> str:
    """What a waiting session wants to do, from its transcript's last tool call that has no result yet
    ("Bash: npm install"), or ''. Shown with its question, so the owner knows what they are allowing."""
    call = _waiting_call(agent)
    if not call:
        return ""
    given = call.get("input") or {}
    detail = given.get("command") or given.get("file_path") or given.get("url") or given.get("description") or ""
    return f"{call.get('name', 'a tool')}: {' '.join(str(detail).split())[:160]}".rstrip(": ")

def question(agent: Agent) -> tuple[str, list[str], bool]:
    """(question, choices, numbered?) a waiting session shows, for the owner to pick from (F212), or ("", [], False)
    when Jarvis can't know its choices. Read from Claude Code's own files, never its screen (D195):
      - "trust": Claude Code's fixed trust prompt (no numbers);
      - AskUserQuestion: its first question and the labels of its options, from the tool call in the transcript;
      - any other tool waiting for permission: "Do you want to proceed?" and Claude Code's three usual choices.
    A plan to approve (ExitPlanMode) has choices of its own: left to its window."""
    if agent.waiting_for == "trust":
        return TRUST_QUESTION, list(TRUST_CHOICES), False
    if agent.status != "blocked" or not agent.session:
        return "", [], False
    wants = _waiting_call(agent)
    name, given = str(wants.get("name") or ""), wants.get("input") or {}
    if name == "AskUserQuestion":
        asked = (given.get("questions") or [{}])[0]
        labels = [str(o.get("label") or "") for o in asked.get("options") or [] if isinstance(o, dict)]
        return str(asked.get("question") or ""), [label for label in labels if label], True
    if not name or name == "ExitPlanMode":
        return "", [], False
    return "Do you want to proceed?", list(PERMISSION_CHOICES), True
