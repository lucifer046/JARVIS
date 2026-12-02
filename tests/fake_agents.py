"""Fakes for the coding-agent tests (v1.34, D182; D195: terminal windows, no herdr): agents in terminal windows,
a ~/.claude folder and the keys typed, so no test ever touches your real sessions, processes or windows.

    FakeDesk(monkeypatch)            the `fake` fixture in conftest.py: two agents, each in its own window
    _session(home, pid, rows=ROWS)   a Claude Code session's status file and transcript in a fake ~/.claude
    desk.typed                       (pid of the window in front, text or key) for everything typed
"""

import json
import sqlite3

from jarvis.hands import antigravity_sessions, apps, claude_sessions, coding_agents, hyprland, keymouse

SITE, JARVIS = "/home/me/Projects/site", "/home/me/Documents/Jarvis"


class _Window:
    """Just enough of hyprland.Window for the code under test (its address)."""

    def __init__(self, address: str):
        self.address = address
        self.selector = f"address:{address}"


class FakeDesk:
    """Agents in terminal windows: Claude Code (pid 101, idle in site, with a transcript) and Codex (pid 102, in
    Jarvis). Each pid has a window "0x<pid>"; typing goes to the window in front; a launch opens a new agent."""

    def __init__(self, monkeypatch):
        self.procs = [{"pid": 102, "comm": "codex", "args": ["codex"]}]
        self.cwds = {102: JARVIS}
        self.alive = {101, 102}
        self.front, self.typed, self.launched, self.closed, self.moved = 0, [], [], [], []
        self.trusted = True  # Claude Code's "do you trust this folder?" answered yes everywhere (a test turns it off)
        self.trust_on_enter = True  # like Claude Code: Enter on its trust question saves the folder as trusted
        self.agy_trusted = True  # Antigravity's own trusted list (D197)
        self.conversations: dict[int, str] = {}  # an agy pid -> the conversation database it has open
        self.home = claude_sessions.home()
        _session(self.home, 101, rows=ROWS, folder=SITE)
        monkeypatch.setattr(coding_agents, "processes", lambda: list(self.procs))
        monkeypatch.setattr(coding_agents, "cwd", lambda pid: self.cwds.get(pid, ""))
        monkeypatch.setattr(coding_agents, "started", lambda pid: "77" if pid in self.alive else "")
        monkeypatch.setattr(coding_agents, "parent", lambda pid: 0)
        monkeypatch.setattr(coding_agents, "has_tty", lambda pid: pid != 199)  # 199: a run with no terminal
        monkeypatch.setattr(coding_agents, "window_above", self.window_above)
        monkeypatch.setattr(coding_agents, "bring_up", lambda found: setattr(self, "front", int(found["address"][2:])))
        monkeypatch.setattr(coding_agents, "FOCUS_S", 0.05)
        monkeypatch.setattr(claude_sessions, "trusted", lambda folder: self.trusted)
        monkeypatch.setattr(antigravity_sessions, "trusted", lambda folder: self.agy_trusted)
        monkeypatch.setattr(antigravity_sessions, "conversation_of", lambda pid: self.conversations.get(pid))
        monkeypatch.setattr(hyprland, "active", lambda: _Window(f"0x{self.front}") if self.front else None)
        monkeypatch.setattr(hyprland, "find", lambda address: _Window(address))
        monkeypatch.setattr(hyprland, "hide_special", lambda: False)
        monkeypatch.setattr(hyprland, "close", lambda window: self.closed.append(window.address))
        monkeypatch.setattr(hyprland, "move_to_workspace", lambda window, name: self.moved.append(name))
        monkeypatch.setattr(hyprland, "go_to_workspace", lambda name: None)
        monkeypatch.setattr(hyprland, "focus", lambda window: None)
        monkeypatch.setattr(keymouse, "type_text", lambda text: self.typed.append((self.front, text)))
        monkeypatch.setattr(keymouse, "press_keys", self.press)
        monkeypatch.setattr(apps, "launch", self.launch)

    def press(self, keys: str) -> None:
        """A key in the window in front; Enter on a trust question answers it (when trust_on_enter)."""
        self.typed.append((self.front, keys))
        if keys == "Return" and self.trust_on_enter:
            self.trusted = self.agy_trusted = True

    def window_above(self, pids: set[int]) -> dict | None:
        """Each running agent's own window."""
        pid = next((p for p in pids if p in self.alive), 0)
        return {"address": f"0x{pid}", "workspace": {"name": "1"}} if pid else None

    def launch(self, args: list[str]) -> None:
        """A new terminal: `uwsm-app -- xdg-terminal-exec --dir=<folder> <agent command>` starts the agent as the
        next pid (300, 301 …). Claude Code in a trusted folder writes its status file, as the real one does."""
        assert args[:3] == ["uwsm-app", "--", "xdg-terminal-exec"] and args[3].startswith("--dir=")
        self.launched.append(args)
        folder, command = args[3].removeprefix("--dir="), args[4:]
        pid = 300 + len(self.launched) - 1
        self.procs.append({"pid": pid, "comm": command[0], "args": command})
        self.cwds[pid] = folder
        self.alive.add(pid)
        if command[0] == "claude" and self.trusted:
            name = command[command.index("--name") + 1]
            _session(self.home, pid, status="busy" if len(command) > 5 else "idle", folder=folder, name=name,
                     session=command[command.index("--session-id") + 1])

    def sent(self) -> list[tuple[int, str]]:
        """(pid, prompt) of every prompt typed: text followed by Return in the same window."""
        return [(pid, text) for (pid, text), (_, key) in zip(self.typed, self.typed[1:], strict=False)
                if key == "Return" and text not in ("Return", "Down")]


# ---------- a fake ~/.claude (F185) ----------

def _session(home, pid, status="idle", entrypoint="cli", rows=(), session="s1", folder=SITE, name="site-1"):
    """A fake ~/.claude: the session's status file and its transcript (JSON lines)."""
    (home / "sessions").mkdir(parents=True, exist_ok=True)
    (home / "sessions" / f"{pid}.json").write_text(json.dumps(
        {"pid": pid, "sessionId": session, "cwd": folder, "procStart": "77", "kind": "interactive",
         "entrypoint": entrypoint, "name": name, "status": status, "startedAt": pid}))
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


# ---------- a fake Antigravity conversation (D197): a real SQLite file with protobuf payloads ----------

def _varint(n: int) -> bytes:
    """A protobuf varint."""
    out = b""
    while True:
        byte, n = n & 0x7F, n >> 7
        out += bytes([byte | (0x80 if n else 0)])
        if not n:
            return out


def _field(number: int, value: bytes) -> bytes:
    """One length-delimited protobuf field."""
    return _varint(number << 3 | 2) + _varint(len(value)) + value


def agy_step(kind: str, text: str = "", status: int = 3) -> tuple[int, int, bytes]:
    """A step as Antigravity stores it: "you" (type 14, text at 19.2), "agy" (type 15, words at 20.1, thinking at
    20.3), or "tool" (type 132)."""
    if kind == "you":
        return 14, status, _field(5, _field(12, b"x")) + _field(19, _field(2, text.encode()) + _field(3, b"\x0a\x01x"))
    if kind == "agy":
        return 15, status, _field(20, _field(3, b"thinking about it") + _field(1, text.encode()))
    return 132, status, _field(5, _field(4, _field(1, b"call_1")))


def agy_conversation(path, steps) -> str:
    """Write a conversation database with these steps (agy_step tuples); returns its path."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(path) as db:
        db.execute("create table steps (idx integer primary key, step_type integer, status integer, "
                   "step_payload blob)")
        db.executemany("insert into steps values (?, ?, ?, ?)", [(i, *s) for i, s in enumerate(steps)])
    return str(path)
