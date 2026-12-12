"""Coding agents in ordinary terminal windows (v1.34, D195): start one, find its window, type into it, close it.

    coding_agents.start("claude", folder, "add dark mode", "dark-mode") -> Agent (a new terminal with the agent in it)
    coding_agents.find("claude code", "site", live)  -> the ONE agent meant (never a guess)
    coding_agents.show(agent)                         -> its terminal window to the front
    coding_agents.send(agent, "use blue")             -> typed into its window and Enter pressed
    coding_agents.choose(agent, 1, numbered=True)     -> one of the choices of its question picked, by key
    coding_agents.close(agent)                        -> its terminal window closed

D195 (owner, 2026-11-28): herdr is gone. A job is a new terminal window running `claude "<task>"` (or `codex
"<task>"`) in the project folder, the same as typing it yourself: the task goes in as the command's own argument,
so nothing waits for the agent to be "ready" and no first prompt is typed (the herdr path waited ~7 s and lost
prompts typed too early). Claude Code is given its session id (`--session-id`), so Jarvis knows its process and
its transcript exactly. Reading what an agent says stays in claude_sessions.py and codex_sessions.py (the agents'
own files). Typing goes only into a window that is checked to be in front (Kayra: keys once landed in the wrong
window) and never into a terminal multiplexer, where the focused pane may be another program.
"""

import re
import uuid
from dataclasses import dataclass
from pathlib import Path

from jarvis.core import platform
from jarvis.hands import apps, desktop, keymouse, macos_apps, macos_system, tools

START_S = 15.0  # the agent's process shows up within ~1 s; this only guards a terminal that never opens
OPEN_S = 8.0  # its terminal window is mapped well within this
FOCUS_S = 2.0  # how long a terminal may take to come to the front before Jarvis gives up (and types nothing)
# spoken names -> agent kinds (misheard "cloud code" included, as in Auren)
# D197: Antigravity means its CLI, `agy` (the owner, 2026-11-28); "antigravity ide" / "app" stays the app
KINDS = {"claude code": "claude", "cloud code": "claude", "claude": "claude", "codex": "codex",
         "antigravity": "agy", "anti gravity": "agy", "antigravity cli": "agy", "anti gravity cli": "agy",
         "agy": "agy", "a g y": "agy"}
SPOKEN = {"claude": "Claude Code", "codex": "Codex", "agy": "Antigravity"}  # agent kinds -> how Jarvis says them
# agent states -> how Jarvis says them
STATES = {"working": "is working", "blocked": "is waiting for you", "idle": "is ready for the next task",
          "unknown": "is open"}
# programs that run several panes in one window: the focused pane may not be the agent, so Jarvis never types there
MULTIPLEXERS = {"herdr", "tmux", "tmux: server", "zellij", "screen"}


@dataclass
class Agent:
    """One coding agent running in a terminal window."""
    name: str  # its name ('' when it has none): Jarvis names its own jobs ("dark-mode")
    kind: str  # claude | codex
    status: str  # working | blocked | idle | unknown
    folder: str  # the folder it works in
    pid: int = 0  # the agent's process (its terminal window is found from it)
    session: str = ""  # Claude Code's transcript file, when known: answers are read from it, not from a screen
    title: str = ""  # Claude Code's own title for the session ("Delegating work to Jarvis")
    waiting_for: str = ""  # what a waiting agent waits for, in its own words ("permission"), or "trust"

    @property
    def spoken(self) -> str:
        """How Jarvis names it: "Claude Code in Jarvis" (the folder's last part)."""
        where = Path(self.folder).name or self.folder
        return f"{SPOKEN.get(self.kind, self.kind)}" + (f" in {where}" if where else "")

    @property
    def label(self) -> str:
        """spoken, told apart from another agent in the same folder by Claude Code's title, else its name (a job's
        name, "dark-mode"): "Claude Code in Jarvis, on Dark mode"."""
        other = self.title or self.name
        return f"{self.spoken}, on {other}" if other else self.spoken


def kind_of(words: str) -> str:
    """The agent kind for spoken words ("cloud code" -> "claude"), or '' when they name no kind."""
    return KINDS.get(" ".join(words.lower().split()), "")


# "the second one", "number 2", "2": which of the agents in a "which one?" (F235)
_NTH = {"1": 1, "one": 1, "first": 1, "2": 2, "two": 2, "second": 2, "3": 3, "three": 3, "third": 3, "4": 4,
        "four": 4, "fourth": 4, "last": -1}


def nth(hint: str) -> int:
    """The position a hint names ("the second one" -> 2, "last" -> -1), 0 when it names none."""
    words = " ".join(hint.lower().split())
    words = re.sub(r"^(?:the )?(?:number |no\.? )?", "", words).removesuffix(" one").strip()
    return _NTH.get(words, 0)


def find(target: str, hint: str, live: list[Agent]) -> Agent:
    """The ONE agent meant by `target` (its name or a kind such as "codex") and `hint` (words of its folder, name or
    title, or its number in a "which one?"). Never guesses: none -> LookupError naming what runs; two or more ->
    LookupError "which one?"."""
    wanted = " ".join(target.lower().split())
    exact = [a for a in live if wanted and wanted == a.name.lower()]
    if exact:
        return exact[0]
    kind = kind_of(wanted)
    # words that are neither a kind nor a name (another agent, such as "gemini") match nothing
    pool = [] if wanted and not kind else [a for a in live if not kind or a.kind == kind]
    pool.sort(key=lambda a: a.pid)  # the oldest first: the same order every time Jarvis asks "which one?"
    if (n := nth(hint)) and len(pool) > 1 and n <= len(pool):
        return pool[n - 1] if n > 0 else pool[-1]  # F235: the answer to a numbered "which one?"
    if hint.strip():
        pool = [a for a in pool if hint.lower() in f"{a.folder} {a.name} {a.title}".lower()]
    if len(pool) == 1:
        return pool[0]
    if not pool:
        running = ", ".join(a.label for a in live)
        named = SPOKEN.get(kind) or (f"agent called {target.strip()}" if wanted else "coding agent")
        what = named + (f" matching {hint}" if hint.strip() else "")
        raise LookupError(f"No {what} is running" + (f". Running: {running}." if running else "."))
    labels = [a.label for a in pool]
    if len(set(labels)) < len(labels):
        # F235 (11-28): two untitled sessions in one folder read the same ("Which one? Claude Code in alex or
        # Claude Code in alex"), so no answer could pick one. They are numbered, oldest first
        raise LookupError("Which one? " + " or ".join(f"{i}: {label}" for i, label in enumerate(labels, 1))
                          + ". Say the number.")
    raise LookupError("Which one? " + " or ".join(labels) + ".")


# ---------- processes ----------
# Linux reads /proc. F421 (12-12): a Mac has none, so every helper below asks ps and lsof there instead
# (hands/macos_system.py); before that, no Claude Code session was ever seen on a Mac.

def _mac() -> bool:
    """Is this a Mac (no /proc)?"""
    return platform.system() == "macos"


def processes() -> list[dict]:
    """Every process now: {"pid", "comm", "args"}. Tests swap this for a small table."""
    if _mac():
        return macos_system.processes()
    found = []
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            comm = (proc / "comm").read_text().strip()
            args = [w.decode(errors="replace") for w in (proc / "cmdline").read_bytes().split(b"\0") if w]
        except OSError:
            continue  # the process ended while we looked
        found.append({"pid": int(proc.name), "comm": comm, "args": args})
    return found


def parent(pid: int) -> int:
    """The parent of a process (0 when it is gone)."""
    if _mac():
        return macos_system.parent(pid)
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return 0
    found = re.search(r"^PPid:\s*(\d+)", status, re.M)
    return int(found.group(1)) if found else 0


def comm(pid: int) -> str:
    """A process's short name ('' when it is gone)."""
    if _mac():
        return macos_system.comm(pid)
    try:
        return Path(f"/proc/{pid}/comm").read_text().strip()
    except OSError:
        return ""


def cwd(pid: int) -> str:
    """The folder a process works in ('' when it is gone or not ours)."""
    if _mac():
        return macos_system.cwd(pid)
    try:
        return str(Path(f"/proc/{pid}/cwd").readlink())
    except OSError:
        return ""


def started(pid: int) -> str:
    """The process's start time (field 22 of /proc/<pid>/stat), '' when it is gone. A pid and its start time
    together name one process: a reused pid has another start time. On a Mac: Claude Code's own procStart text."""
    if _mac():
        return macos_system.started(pid)
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return ""
    return stat.rsplit(")", 1)[-1].split()[19]  # after the command name, which may hold spaces


def has_tty(pid: int) -> bool:
    """Does the process have a terminal (field 7 of /proc/<pid>/stat)? An agent you talk to always has one; a
    passing `codex --version` from another program has none (live test 2026-11-28)."""
    if _mac():
        return bool(macos_system.tty(pid))
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return stat.rsplit(")", 1)[-1].split()[4] != "0"


def multiplexed(pid: int) -> bool:
    """Does this process run inside herdr, tmux, zellij or screen (whose focused pane may be another program)?"""
    for _ in range(8):
        pid = parent(pid)
        if pid <= 1:
            return False
        if comm(pid) in MULTIPLEXERS:
            return True
    return False


# ---------- windows ----------

def window_above(pids: set[int]) -> desktop.Window | None:
    """The window of the terminal process that is an ancestor of one of `pids` (terminal -> agent, or terminal ->
    shell -> agent), or None. A terminal that draws all its windows from one process (a terminal server) is
    ambiguous: then None, so Jarvis never types into the wrong one of them."""
    by_pid: dict[int, list[desktop.Window]] = {}
    for window in desktop.windows(hidden=True):  # a terminal on a hidden scratchpad too
        by_pid.setdefault(window.pid, []).append(window)
    if _mac():  # F421: Terminal draws all its windows from one process; it says itself which one has the agent
        for pid in pids:
            address = macos_apps.terminal_window(macos_system.tty(pid))
            found = next((w for ws in by_pid.values() for w in ws if w.address == address), None) if address else None
            if found is not None:
                return found
    for pid in pids:
        for _ in range(6):  # a few generations up is always enough
            pid = parent(pid)
            if pid <= 1:
                break
            if pid in by_pid:
                return by_pid[pid][0] if len(by_pid[pid]) == 1 else None
    return None


def bring_up(found: desktop.Window) -> None:
    """Focus the agent's window, showing the hidden scratchpad it may be on first."""
    desktop.bring_forward(found)


def _window_of(agent: Agent) -> desktop.Window:
    """The agent's terminal window, or tools.Unavailable said plainly."""
    found = window_above({agent.pid})
    if found is None:
        raise tools.Unavailable(f"I can't find the window {agent.spoken} runs in")
    return found


def show(agent: Agent) -> str:
    """Bring the agent's terminal window to the front."""
    bring_up(_window_of(agent))
    return f"Showing {agent.spoken}."


def _focus(agent: Agent) -> None:
    """Bring the agent's terminal to the front and make sure it really is in front: keys must never land in another
    window (Kayra: a batch once typed into the wrong window), nor in a multiplexer's other pane."""
    if multiplexed(agent.pid):
        raise RuntimeError(f"{agent.spoken} runs inside a terminal multiplexer, so I typed nothing: type it there")
    found = _window_of(agent)
    # a Mac: the agent's tab must be the front tab of its Terminal window, or the keys would go to another tab; when
    # Terminal can't be asked (not allowed yet), nothing is typed
    if _mac() and found.app.lower() == macos_apps.TERMINAL \
            and not macos_apps.terminal_window(macos_system.tty(agent.pid), select=True):
        raise RuntimeError(f"I couldn't pick {agent.spoken}'s tab in Terminal, so I typed nothing (allow Jarvis to "
                           "control Terminal in System Settings, Privacy & Security, Automation)")
    bring_up(found)
    if not tools.wait_for(lambda: (desktop.active() or _NONE).address == found.address, FOCUS_S):
        raise RuntimeError(f"{agent.spoken}'s window didn't come to the front, so I typed nothing")


class _Nothing:
    """Stands in for "no focused window" in the check above."""
    address = ""


_NONE = _Nothing()


def send(agent: Agent, text: str) -> None:
    """Type a prompt into the agent's terminal and press Enter. One line: a newline would send it early."""
    _focus(agent)
    keymouse.type_text(" ".join(text.split()))
    keymouse.press_keys("Return")


def interrupt(agent: Agent) -> None:
    """Escape to the agent: Claude Code, Codex and Antigravity stop the current step and keep the session."""
    _focus(agent)
    keymouse.press_keys("Escape")


def choose(agent: Agent, choice: int, numbered: bool) -> None:
    """Pick choice number `choice` (0 = the first) of the question the agent shows. Numbered choices (a permission,
    Claude Code's own question) by their number key; the trust prompt has no numbers, so there the arrow keys go
    from its first choice (where its cursor starts) and Enter confirms, as a person does it (F212)."""
    _focus(agent)
    if numbered:
        keymouse.press_keys(str(choice + 1))
        return
    for _ in range(choice):
        keymouse.press_keys("Down")
    keymouse.press_keys("Return")


def close(agent: Agent) -> None:
    """Close the agent's terminal window (the caller checks it is one of Jarvis's own jobs); the agent ends with it,
    as when you close the window yourself. Its session stays on disk (`claude --resume` finds it)."""
    found = desktop.find(_window_of(agent).address)
    if found is not None:
        desktop.close(found)


# ---------- starting a job ----------

def command(kind: str, task: str, name: str, session_id: str) -> list[str]:
    """The agent's command line. Normal permission mode always: Jarvis never passes --dangerously-skip-permissions
    or the like, so the agent asks before risky commands as your own settings say (D182). The task is the
    command's last argument; a leading "-" is dropped so it can never be read as an option."""
    task = task.lstrip("-").strip()
    if kind == "claude":
        return ["claude", "--session-id", session_id, "--name", name, *([task] if task else [])]
    if kind == "codex":
        return ["codex", *([task] if task else [])]
    if kind == "agy":  # Antigravity's CLI: -i runs the first prompt and stays interactive (`agy --help`)
        return ["agy", *(["-i", task] if task else [])]
    raise ValueError(f"I can only start Claude Code, Codex or Antigravity, not {SPOKEN.get(kind, kind)}")


def _launch(folder: str, args: list[str]) -> None:
    """Open a new terminal in `folder` running `args`, as Omarchy's own Super+Return does (uwsm-app runs it as an
    app of its own; xdg-terminal-exec picks your terminal). The scratchpad is hidden first, so the window opens on
    the normal workspace. F422 (12-12): a Mac has neither program; there a new Terminal window runs it."""
    if _mac():
        macos_apps.run_in_terminal(folder, args)
        return
    desktop.hide_scratchpad()
    apps.launch(["uwsm-app", "--", "xdg-terminal-exec", f"--dir={folder}", *args])


# Codex's subcommands (`codex --help`): a process running one of these is not a session you talk to
CODEX_COMMANDS = {"exec", "e", "review", "login", "logout", "mcp", "mcp-server", "plugin", "app-server",
                  "remote-control", "completion", "update", "sandbox", "debug", "apply", "a", "queue", "archive",
                  "delete", "migrate-rollouts", "doctor", "agents", "cloud", "help"}


def interactive_codex(proc: dict) -> bool:
    """Is this process an interactive Codex session (`codex` or `codex "task"` in a terminal, not `codex exec …`)?
    The outer one only, when a wrapper started the real binary as its child."""
    words = [w for w in proc["args"][1:] if not w.startswith("-")]
    subcommand = bool(words) and words[0] in CODEX_COMMANDS
    return (proc["comm"] == "codex" and not subcommand and comm(parent(proc["pid"])) != "codex"
            and has_tty(proc["pid"]))


# Antigravity CLI's subcommands and its one-shot flags (`agy --help`): not a session you talk to
AGY_COMMANDS = {"acp", "agent", "agents", "changelog", "help", "install", "mcp", "mic-serve", "models", "plugin",
                "plugins", "remote-control", "update"}
AGY_ONE_SHOT = {"-p", "--print", "--prompt", "--output-format", "--input-format"}


def interactive_agy(proc: dict) -> bool:
    """Is this process an interactive Antigravity CLI session (`agy` or `agy -i "task"` in a terminal)? Not a
    subcommand, not a one-shot `agy -p` (a brain run), never one without a terminal."""
    args = proc["args"][1:]
    words = [w for w in args if not w.startswith("-")]
    return (proc["comm"] == "agy" and not (words and words[0] in AGY_COMMANDS) and not AGY_ONE_SHOT.intersection(args)
            and has_tty(proc["pid"]))


INTERACTIVE = {"codex": interactive_codex, "agy": interactive_agy}  # how a running one is told from other runs


def _pids(kind: str, folder: str) -> set[int]:
    """Interactive Codex or Antigravity processes working in `folder`."""
    check = INTERACTIVE[kind]
    return {p["pid"] for p in processes() if check(p) and cwd(p["pid"]) == folder}


def start(kind: str, folder: str, task: str, name: str) -> Agent:
    """Start a new agent session in a new terminal window and wait until its process and window are there.
    Returns it as an Agent (status "working" with a task, else "idle"); RuntimeError when it never showed up."""
    session_id = str(uuid.uuid4())
    args = command(kind, task, name, session_id)
    before = _pids(kind, folder) if kind in INTERACTIVE else set()
    _launch(folder, args)

    def found() -> int:
        """The new agent's pid: Claude Code by the session id on its command line; Codex and Antigravity (which
        take no id) as the new one in that folder."""
        if kind == "claude":
            return next((p["pid"] for p in processes() if p["comm"] == "claude" and session_id in p["args"]), 0)
        return next(iter(_pids(kind, folder) - before), 0)

    pid = 0

    def appeared() -> bool:
        """True once the new agent's process is there (and remembers its pid)."""
        nonlocal pid
        pid = found()
        return bool(pid)

    if not tools.wait_for(appeared, START_S, 0.2):
        raise RuntimeError(f"{SPOKEN[kind]} didn't start (no terminal opened)")
    if not tools.wait_for(lambda: window_above({pid}) is not None, OPEN_S, 0.2):
        raise RuntimeError(f"{SPOKEN[kind]} started, but I can't find its window")
    # its transcript is found later from Claude Code's status file (claude_sessions), once the session is running
    return Agent(name=name, kind=kind, status="working" if task else "idle", folder=folder, pid=pid)


def move_to(agent: Agent, workspace: str) -> None:
    """Move the agent's window to a workspace and go there with it ("open Claude Code on workspace 4", F189)."""
    target = desktop.find(_window_of(agent).address)
    if target is None:
        raise RuntimeError(f"{agent.spoken}'s window closed, so I can't move it")
    desktop.move_to_workspace(target, workspace)
    desktop.go_to_workspace(workspace)
    desktop.focus(target)
