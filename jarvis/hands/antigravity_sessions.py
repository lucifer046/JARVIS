"""Antigravity CLI (`agy`) sessions, read from Antigravity's own files instead of its screen (D197).

    antigravity_sessions.agents()             -> [Agent(kind="agy", pid=…, status=…)] for every agy in a terminal
    antigravity_sessions.conversation_of(pid) -> the conversation file that agy process has open, or None
    antigravity_sessions.exchange(path)       -> (your last prompt, Antigravity's answer to it)
    antigravity_sessions.trusted(folder)      -> has "Do you trust the contents of this project?" been answered yes
    antigravity_sessions.question(agent)      -> that question and its choices, while it is showing

Antigravity keeps each conversation as a small SQLite database, `~/.gemini/antigravity-cli/conversations/<id>.db`,
and a running `agy` holds `presence/<id>.lock` open all along (the database itself only while it works), so
Jarvis finds its conversation exactly from `/proc/<pid>/fd` (checked live on 2026-11-28). Its `steps` table holds
one row per step with a protobuf payload; the parts Jarvis reads, found by decoding real conversations (no schema
is published):
  - step_type 14 = your prompt: the text is field 19.2;
  - step_type 15 = Antigravity's reply: its words are field 20.1 (its thinking, 20.3, is never read);
  - step_type 132 = a tool call; status 3 = the step is done.
Jarvis opens the database read only and reads only the newest STEPS steps; never its settings beyond
`trustedWorkspaces`, its accounts or its logs. Nothing is written.
"""

import json
import sqlite3
import time
from pathlib import Path

from jarvis.hands import coding_agents
from jarvis.hands.coding_agents import Agent

STEPS = 200  # the newest steps hold the last exchange; a long conversation is never read whole
USER, REPLY, TOOL = 14, 15, 132  # step types (see above)
DONE = 3  # a step's status once it is finished
STILL_S = 60.0  # a conversation untouched this long is not working, whatever its last step says (an error)
TRUST_QUESTION = "Do you trust the contents of this project?"
TRUST_CHOICES = ["Yes, I trust this folder", "No, exit"]  # its own words; the cursor starts on "Yes" (unlike Claude)


def home() -> Path:
    """Antigravity CLI's folder (~/.gemini/antigravity-cli). Tests point it at a temporary folder."""
    return Path.home() / ".gemini" / "antigravity-cli"


def trusted(folder: str) -> bool:
    """Is `folder` itself in Antigravity's trusted list (its settings.json `trustedWorkspaces`)? Only the folder
    itself counts: a folder inside a trusted one is asked about again (checked live, 2026-11-28)."""
    try:
        listed = json.loads((home() / "settings.json").read_text()).get("trustedWorkspaces") or []
    except (OSError, ValueError, AttributeError):
        return False
    return folder.rstrip("/") in {str(f).rstrip("/") for f in listed}


def conversation_of(pid: int) -> Path | None:
    """The conversation of the `agy` process: the database it has open, or the one its presence lock names (it
    keeps only that lock open while idle). None before its first prompt, or when it's gone."""
    folder = home() / "conversations"
    try:
        fds = list(Path(f"/proc/{pid}/fd").iterdir())
    except OSError:
        return None  # gone
    for fd in fds:
        try:
            target = fd.readlink()
        except OSError:
            continue  # closed while we looked
        if target.parent == folder and target.suffix == ".db":
            return target
        if target.parent == home() / "presence" and target.suffix == ".lock":
            return folder / f"{target.stem}.db"
    return None


# ---------- the protobuf payloads (the wire format only: field numbers, no schema) ----------

def _varint(data: bytes, i: int) -> tuple[int, int]:
    """One varint at data[i:]: (its value, the index after it)."""
    value = shift = 0
    while True:
        byte = data[i]
        i += 1
        value |= (byte & 0x7F) << shift
        shift += 7
        if not byte & 0x80:
            return value, i


def _fields(data: bytes) -> list[tuple[int, object]]:
    """(field number, value) of one message's top-level fields: bytes for length-delimited ones."""
    i, found = 0, []
    while i < len(data):
        key, i = _varint(data, i)
        number, wire = key >> 3, key & 7
        if wire == 0:
            value, i = _varint(data, i)
        elif wire == 1:
            value, i = data[i:i + 8], i + 8
        elif wire == 5:
            value, i = data[i:i + 4], i + 4
        elif wire == 2:
            size, i = _varint(data, i)
            value, i = data[i:i + size], i + size
        else:
            raise ValueError("not a message")
        found.append((number, value))
    return found


def text_at(payload: bytes, path: tuple[int, ...]) -> str:
    """The text at a field path (19, 2), '' when it isn't there or isn't text."""
    try:
        data = payload
        for number in path[:-1]:
            data = next((v for n, v in _fields(data) if n == number and isinstance(v, bytes)), b"")
        found = next((v for n, v in _fields(data) if n == path[-1] and isinstance(v, bytes)), b"")
        return found.decode()
    except (ValueError, IndexError, UnicodeDecodeError):
        return ""


# ---------- a conversation ----------

def _steps(path: Path) -> list[tuple[int, int, bytes]]:
    """The newest steps as (type, status, payload), oldest first; [] when the database can't be read."""
    try:
        with sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=1) as db:
            rows = db.execute("select step_type, status, step_payload from steps order by idx desc limit ?",
                              (STEPS,)).fetchall()
    except sqlite3.Error:
        return []
    return [(int(t), int(s), bytes(p or b"")) for t, s, p in reversed(rows)]


def exchange(path: Path) -> tuple[str, str]:
    """(your last prompt, Antigravity's answer to it): the reply words written after its last tool call."""
    prompt, answer = "", []
    for kind, _status, payload in _steps(path):
        if kind == USER and (said := text_at(payload, (19, 2)).strip()):
            prompt, answer = said, []
        elif kind == TOOL:
            answer = []  # the words before a tool call are narration, not the answer
        elif kind == REPLY and (words := text_at(payload, (20, 1)).strip()):
            answer.append(words)
    return prompt, "\n\n".join(answer)


def status(path: Path | None) -> str:
    """'working' or 'idle': idle once the last step is a finished reply with words in it (or nothing was asked
    yet, or the conversation has been still for STILL_S)."""
    steps = _steps(path) if path else []
    if not steps:
        return "idle"
    kind, done, payload = steps[-1]
    if kind == REPLY and done == DONE and text_at(payload, (20, 1)).strip():
        return "idle"
    try:
        changed = max(p.stat().st_mtime for p in (path, path.with_name(path.name + "-wal")) if p.exists())
    except ValueError:
        changed = 0.0
    return "idle" if time.time() - changed > STILL_S else "working"


def agents() -> list[Agent]:
    """Every interactive Antigravity CLI running now, with its folder, conversation and whether it is working."""
    found = []
    for proc in coding_agents.processes():
        if coding_agents.interactive_agy(proc) and (folder := coding_agents.cwd(proc["pid"])):
            path = conversation_of(proc["pid"])
            agent = Agent(name="", kind="agy", status=status(path), folder=folder, pid=proc["pid"],
                          session=str(path or ""))
            if not trusted(folder):  # alive in a folder not trusted yet: its trust question is on screen ("No" exits)
                agent.status, agent.waiting_for = "blocked", "trust"
            found.append(agent)
    return found


def question(agent: Agent) -> tuple[str, list[str], bool]:
    """(question, choices, numbered?) while Antigravity asks whether you trust its folder, else ("", [], False):
    its other questions are answered in its window."""
    if agent.waiting_for == "trust":
        return TRUST_QUESTION, list(TRUST_CHOICES), False
    return "", [], False
