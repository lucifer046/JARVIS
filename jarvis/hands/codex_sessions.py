"""Codex sessions, read from Codex's own files instead of its screen (D186; Claude Code's are claude_sessions.py).

    codex_sessions.agents()             -> [Agent(kind="codex", pid=…, status=…)] for every Codex in a terminal (D195)
    codex_sessions.rollout_for(folder)  -> the newest Codex conversation file for that folder, or None
    codex_sessions.exchange(path)       -> (your last prompt, Codex's answer to it)

Codex has no status file like Claude Code's, so a running Codex is found from its process (`codex` with no
subcommand, coding_agents.interactive_codex) and the folder it works in; whether it is working is read from the
end of its rollout. Codex writes every conversation as a "rollout", one JSON object per line, in
`~/.codex/sessions/YYYY/MM/DD/rollout-<time>-<id>.jsonl`:
  - the first line is `{"type": "session_meta", "payload": {"cwd": <the folder it works in>, …}}`;
  - each prompt is an `event_msg` with `payload.type == "user_message"` (`message`), each answer an `event_msg`
    with `payload.type == "agent_message"` (`message`); older files have `response_item` messages instead
    (`role` user / assistant, `content` parts with `text`), which are read the same way.
Jarvis reads only the first line of the newest few files (to match the folder) and only the END of the one it picks
(claude_sessions.TAIL_BYTES), never Codex's auth or config files. Nothing is written. Codex is not tried live yet:
it has no "waiting for you" state here (its approval questions are answered in its window).
"""

import json
from pathlib import Path

from jarvis.hands import coding_agents
from jarvis.hands.claude_sessions import _tail
from jarvis.hands.coding_agents import Agent

NEWEST = 40  # only the newest rollouts are looked at: an old one is never the agent running now


def home() -> Path:
    """Codex's folder (~/.codex). Tests point it at a temporary folder."""
    return Path.home() / ".codex"


def _cwd(path: Path) -> str:
    """The folder a rollout works in (its session_meta line), '' when it can't be read."""
    try:
        with path.open("rb") as stream:
            first = json.loads(stream.readline() or b"{}")
    except (OSError, ValueError):
        return ""
    payload = first.get("payload") if isinstance(first, dict) else None
    return str(payload.get("cwd") or "") if isinstance(payload, dict) else ""


def rollout_for(folder: str) -> Path | None:
    """The newest conversation of a Codex working in `folder` (the one running there now), or None."""
    files = sorted((home() / "sessions").glob("*/*/*/rollout-*.jsonl"),
                   key=lambda p: p.stat().st_mtime, reverse=True)[:NEWEST]
    wanted = str(Path(folder).expanduser()).rstrip("/")
    return next((f for f in files if _cwd(f).rstrip("/") == wanted), None)


def _text(payload: dict) -> tuple[str, str]:
    """(who, words) of one row's payload: ("you", …), ("codex", …) or ("", "") for anything else."""
    kind = payload.get("type")
    if kind == "user_message":
        return "you", str(payload.get("message") or "")
    if kind == "agent_message":
        return "codex", str(payload.get("message") or "")
    if kind == "message":  # the older response_item form
        words = " ".join(str(part.get("text") or "") for part in payload.get("content") or []
                         if isinstance(part, dict))
        role = payload.get("role")
        return ("you" if role == "user" else "codex" if role == "assistant" else ""), words
    return "", ""


def exchange(path: Path) -> tuple[str, str]:
    """(the last prompt, everything Codex said after it) from the end of a rollout; ('', '') when unreadable.
    The event rows are used when there are any: the raw response_item rows repeat them and also hold Codex's own
    context notes as "user" messages (<environment_context> …), which are not your prompts."""
    rows = [r for r in _tail(path) if isinstance(r, dict) and isinstance(r.get("payload"), dict)]
    events = [r["payload"] for r in rows if r.get("type") == "event_msg"
              and r["payload"].get("type") in ("user_message", "agent_message")]
    payloads = events or [r["payload"] for r in rows if r.get("type") == "response_item"]
    prompt, answer = "", []
    for payload in payloads:
        who, words = _text(payload)
        words = words.strip()
        if not words or (who == "you" and words.startswith("<")):  # Codex's context notes, not your words
            continue
        if who == "you":
            prompt, answer = words, []
        elif who == "codex":
            answer.append(words)
    return prompt, "\n\n".join(answer)


# the rollout's last event of these says what Codex is doing: a prompt or a started turn = working
WORKING = {"user_message", "task_started"}
DONE = {"agent_message", "task_complete"}


def status(folder: str) -> str:
    """'working' or 'idle' for the Codex in `folder`, from the last turn event in its rollout ('idle' without one)."""
    path = rollout_for(folder)
    kinds = [r["payload"].get("type") for r in (_tail(path) if path else [])
             if isinstance(r, dict) and r.get("type") == "event_msg" and isinstance(r.get("payload"), dict)]
    last = next((k for k in reversed(kinds) if k in WORKING | DONE), "")
    return "working" if last in WORKING else "idle"


def agents() -> list[Agent]:
    """Every interactive Codex running now, with the folder it works in and whether it is working."""
    found = []
    for proc in coding_agents.processes():
        if coding_agents.interactive_codex(proc) and (folder := coding_agents.cwd(proc["pid"])):
            found.append(Agent(name="", kind="codex", status=status(folder), folder=folder, pid=proc["pid"]))
    return found
