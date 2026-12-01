"""Coding agents in herdr (v1.34, D182): find the running agents, read what they said, show one on screen.

    herdr.agents()                    -> [Agent(name, kind, status, pane, folder, workspace, tab, focused)]
    herdr.find("claude code", "site") -> the one Claude Code agent whose folder or tab mentions "site"
    herdr.last_reply(agent)           -> the agent's last answer, without the TUI's footer
    herdr.show(agent)                 -> herdr's view switches to the agent and its window comes to the front

herdr (https://herdr.dev) is a terminal workspace for coding agents (Claude Code, Codex …) with a JSON CLI that
works from outside herdr. Jarvis only drives that CLI; the agents keep their own sessions and contexts, and
Jarvis never reads their screen while they work (the owner's rule: Jarvis keeps only what was asked and what
was answered). Ported from Auren's hands/herdr.py, which measured ~9 s from start to Codex's first answer.

Part 1 is looking only: list, read, show. Starting jobs and prompting come in part 2. Every herdr call goes
through tools.EXEC (shell=False, an argument list, a timeout), so tests swap in a fake herdr.
"""

import json
import re
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from jarvis.hands import apps, hyprland, tools

TIMEOUT_S = 10  # herdr answers list and read requests in well under a second; this only guards a hang
READ_LINES = 200  # enough of the recent screen to hold a long last answer
# spoken names -> herdr's agent kinds (misheard "cloud code" included, as in Auren)
KINDS = {"claude code": "claude", "cloud code": "claude", "claude": "claude", "codex": "codex",
         "open code": "opencode", "opencode": "opencode", "gemini": "gemini", "antigravity": "agy", "cursor": "cursor"}
# herdr's agent kinds -> how Jarvis says them
SPOKEN = {"claude": "Claude Code", "codex": "Codex", "opencode": "OpenCode", "gemini": "Gemini",
          "agy": "Antigravity", "cursor": "Cursor"}
# herdr's agent states -> how Jarvis says them
STATES = {"working": "is working", "blocked": "is waiting for you", "idle": "is ready for the next task",
          "done": "has finished", "unknown": "is open"}
# lines agent TUIs draw around the conversation (the prompt box, its borders, hints, usage); never part of an answer
# live test 2026-11-26: Claude Code 2.1 marks prompts with ❯ and answers with ●, says "✻ Brewed for 1s" under an
# answer, draws its logo (▐▛███▛█) at the top and "⏵⏵ auto mode on" at the bottom
FOOTER = re.compile(r"^\s*(?:[>›❯]\s*$|[─━╭╰│▐▝▜▛✻⏵]|\?\s+for shortcuts|←|⚠\s+\d+h limit|Worked for |"
                    r".*\b(?:Context \d+% used|esc to interrupt|for shortcuts|bypass permissions|accept edits)\b)")
PROMPT_ECHO = re.compile(r"^\s*[>›❯]\s+\S")  # a prompt the user sent, as the agent's screen echoes it


@dataclass
class Agent:
    """One coding agent: in a herdr pane, or (F185) a Claude Code session in any terminal (hands/claude_sessions.py)."""
    name: str  # herdr's name for it ('' when it has none)
    kind: str  # claude, codex …
    status: str  # working | blocked | idle | done | unknown
    pane: str  # herdr's pane id, e.g. "w3:p2" ('' outside herdr)
    folder: str  # the folder it works in
    workspace: str  # herdr workspace label
    tab: str  # herdr tab label
    pid: int = 0  # outside herdr: the agent's process (its terminal window is found from it)
    session: str = ""  # Claude Code's transcript file, when known: answers are read from it, not from a screen
    title: str = ""  # Claude Code's own title for the session ("Delegating work to Jarvis")
    waiting_for: str = ""  # what a waiting Claude Code waits for, in its own words ("input needed"), part 3

    @property
    def spoken(self) -> str:
        """How Jarvis names it: "Claude Code in Jarvis" (the folder's last part)."""
        where = Path(self.folder).name or self.folder
        return f"{SPOKEN.get(self.kind, self.kind)}" + (f" in {where}" if where else "")

    @property
    def label(self) -> str:
        """spoken, told apart from another agent in the same folder: "Claude Code in Jarvis, the dark-mode tab"."""
        if self.pane and self.tab and not self.tab.isdigit() and self.tab.lower() != Path(self.folder).name.lower():
            return f"{self.spoken}, the {self.tab} tab"
        return f"{self.spoken}, on {self.title}" if self.title else self.spoken


# ---------- talking to herdr ----------

def call(*args: str, timeout: float = TIMEOUT_S, text: bool = False):
    """Run `herdr <args>`; the JSON `result` (or the plain output with text=True).

    Raises tools.Unavailable when herdr isn't installed or its server isn't running, and LookupError with
    herdr's own message for anything else it refuses (agent_not_found, pane_not_found …).
    """
    if tools.EXEC is tools._exec and not tools.have("herdr"):
        raise tools.Unavailable("herdr isn't installed")
    try:
        done = tools.EXEC(["herdr", *args], timeout, None)
    except OSError as error:
        raise tools.Unavailable(f"herdr couldn't start ({error})") from error
    except subprocess.TimeoutExpired as error:  # herdr hung
        raise RuntimeError(f"herdr didn't answer in {timeout:g} s") from error
    if done.returncode != 0:
        raise _error(done.stderr or done.stdout or "")
    if text:
        return done.stdout or ""
    out = (done.stdout or "").strip()
    return json.loads(out).get("result", {}) if out else {}


class Refused(LookupError):
    """herdr refused a request; `code` is herdr's own (agent_blocked, agent_prompt_stalled, pane_not_found …)."""

    def __init__(self, message: str, code: str = ""):
        """Keep herdr's message (speakable) and its code (for the caller's decisions)."""
        super().__init__(message)
        self.code = code


def _error(output: str) -> Exception:
    """herdr's error output -> a speakable exception. herdr writes {"error": {"code", "message"}} on stderr."""
    try:
        error = json.loads(output).get("error") or {}
        code, message = str(error.get("code", "")), str(error.get("message", ""))
    except (ValueError, AttributeError):
        code, message = "", output.strip().splitlines()[-1] if output.strip() else "no details"
    if not code and any(word in message.lower() for word in ("connect", "socket", "not running")):
        return tools.Unavailable("herdr isn't running (open it with Super+Ctrl+Return, then type herdr)")
    return Refused(message or code, code)


# ---------- the agents ----------

def agents() -> list[Agent]:
    """Every coding agent herdr knows about, with its workspace and tab labels."""
    found = call("workspace", "list")["workspaces"]
    workspaces = {w["workspace_id"]: w.get("label") or w["workspace_id"] for w in found}
    tabs = {t["tab_id"]: t.get("label") or t["tab_id"] for t in call("tab", "list")["tabs"]}
    return [Agent(name=a.get("name") or "", kind=a.get("agent") or "unknown", status=a.get("agent_status") or "unknown",
                  pane=a["pane_id"], folder=a.get("foreground_cwd") or a.get("cwd") or "",
                  workspace=workspaces.get(a.get("workspace_id"), ""), tab=tabs.get(a.get("tab_id"), ""))
            for a in call("agent", "list")["agents"]]


def kind_of(words: str) -> str:
    """The herdr kind for spoken words ("cloud code" -> "claude"), or '' when they name no kind."""
    return KINDS.get(" ".join(words.lower().split()), "")


def find(target: str = "", hint: str = "", live: list[Agent] | None = None) -> Agent:
    """The ONE agent meant by `target` (a name, pane id or kind such as "codex") and `hint` (words of its folder,
    tab). Never guesses: none -> LookupError naming what runs; two or more -> LookupError "which one?"."""
    live = agents() if live is None else live
    wanted = " ".join(target.lower().split())
    exact = [a for a in live if wanted and wanted in (a.name.lower(), a.pane.lower())]
    if exact:
        return exact[0]
    kind = kind_of(wanted)
    pool = [a for a in live if not kind or a.kind == kind]
    if hint.strip():
        words = hint.lower()
        # not the workspace label: Jarvis's own workspace is called "jarvis", like the owner's Jarvis project
        pool = [a for a in pool if words in f"{a.folder} {a.tab} {a.name} {a.title}".lower()]
    if len(pool) == 1:
        return pool[0]
    if not pool:
        running = ", ".join(a.label for a in live)
        what = SPOKEN.get(kind, "coding agent") + (f" matching {hint}" if hint.strip() else "")
        raise LookupError(f"No {what} is running" + (f". Running: {running}." if running else "."))
    raise LookupError("Which one? " + " or ".join(a.label for a in pool) + ".")


def screen(agent: Agent, lines: int = READ_LINES) -> str:
    """The agent pane's recent text, with long lines joined back together (herdr's recent-unwrapped)."""
    return screen_of(agent.pane, lines)


def reply_of(text: str) -> str:
    """The last answer on an agent's screen: what follows the last prompt it echoed, minus the TUI's footer.
    With no prompt on screen, the last 40 lines (minus the footer)."""
    lines = [line.rstrip() for line in text.splitlines() if not FOOTER.match(line)]
    starts = [i for i, line in enumerate(lines) if PROMPT_ECHO.match(line)]
    body = lines[starts[-1] + 1:] if starts else lines[-40:]
    return "\n".join(body).strip()


def last_reply(agent: Agent) -> str:
    """What the agent said last (its answer to the last prompt), as plain text."""
    return reply_of(screen(agent))


# ---------- showing an agent ----------

def _herdr_clients() -> set[int]:
    """Process ids of herdr clients (`herdr` with no subcommand, or `herdr session attach`): one per window."""
    found = set()
    for proc in Path("/proc").glob("[0-9]*"):
        try:
            words = (proc / "cmdline").read_bytes().split(b"\0")
        except OSError:
            continue  # the process ended while we looked
        args = [w.decode(errors="replace") for w in words if w]
        if args and Path(args[0]).name == "herdr" and (len(args) == 1 or args[1:3] == ["session", "attach"]):
            found.add(int(proc.name))
    return found


def parent(pid: int) -> int:
    """The parent of a process (0 when it is gone)."""
    try:
        status = Path(f"/proc/{pid}/status").read_text()
    except OSError:
        return 0
    found = re.search(r"^PPid:\s*(\d+)", status, re.M)
    return int(found.group(1)) if found else 0


def window() -> dict | None:
    """Hyprland's client entry for the terminal window herdr is open in, or None."""
    return window_above(_herdr_clients())


def window_above(pids: set[int]) -> dict | None:
    """The window of the terminal process that is an ancestor of one of `pids` (terminal -> program, or
    terminal -> shell -> program), or None. A terminal running all its windows in one process is ambiguous; then
    the one on a special workspace (the scratchpad, where Omarchy users keep herdr) is taken, or none."""
    by_pid: dict[int, list[dict]] = {}
    for client in hyprland.ask("clients"):
        by_pid.setdefault(int(client.get("pid") or 0), []).append(client)
    for pid in pids:
        for _ in range(6):  # a few generations up is always enough
            pid = parent(pid)
            if pid <= 1:
                break
            if pid in by_pid:
                found = by_pid[pid]
                if len(found) > 1:
                    found = [c for c in found if str(c["workspace"]["name"]).startswith("special:")]
                return found[0] if len(found) == 1 else None
    return None


def show(agent: Agent) -> str:
    """Switch herdr's view to the agent and bring herdr's window to the front; opens herdr in a terminal
    (as Omarchy's Super+Ctrl+Return + herdr does) when it isn't open in any window. Returns what was done."""
    found = window()
    opened = found is None
    if opened:
        hyprland.hide_special()  # the new terminal must open on the normal workspace, not inside the scratchpad
        apps.launch(["omarchy-launch-terminal", "herdr"])
        if not tools.wait_for(lambda: window() is not None, 8, 0.2):
            raise RuntimeError("herdr's window didn't open")
        found = window()
    call("agent", "focus", agent.pane)
    bring_up(found)
    return f"Opened herdr on {agent.spoken}." if opened else f"Showing {agent.spoken}."


def move_to(workspace: str) -> None:
    """Move herdr's window to a workspace and go there with it ("open Claude Code in workspace 4", F189)."""
    found = window()
    target = hyprland.find(found["address"]) if found else None
    if target is None:
        raise RuntimeError("herdr's window isn't open, so I can't move it")
    hyprland.move_to_workspace(target, workspace)
    hyprland.go_to_workspace(workspace)
    hyprland.focus(target)


def bring_up(found: dict) -> None:
    """Focus a window from Hyprland's client list, showing the hidden special workspace (scratchpad) it is on."""
    workspace = str(found["workspace"]["name"])
    shown = {str((m.get("specialWorkspace") or {}).get("name") or "") for m in hyprland.ask("monitors")}
    if workspace.startswith("special:") and workspace not in shown:  # herdr lives in the hidden scratchpad
        name = workspace.removeprefix("special:")
        hyprland.dispatch(f"hl.dsp.workspace.toggle_special({hyprland.lua(name)})", f"togglespecialworkspace {name}")
    selector = f"address:{found['address']}"
    hyprland.dispatch(f"hl.dsp.focus({{ window = {hyprland.lua(selector)} }})", f"focuswindow {selector}")


# ---------- jobs: Jarvis's own workspace, tabs and agents (part 2) ----------

WORKSPACE = "jarvis"  # Jarvis's own herdr workspace; the owner's workspaces are never renamed or closed
START_S = 90  # starting an agent: Auren measured ~9 s to Codex's first answer; herdr's own limit is 60 s
READY_S = 15  # after herdr detects the agent, how long it may take to say it is ready for input
SETTLE_S = 1.0  # the TUI draws its first screen just after it is ready; a prompt typed into that is lost
PROMPT_S = 20  # an agent shows "working" within this after a prompt arrives
SHELL_S = 10  # a new pane's shell needs a moment before it shows a prompt


def workspace(folder: str) -> str:
    """The id of Jarvis's own workspace, made in the background (--no-focus) when it doesn't exist (any more)."""
    for found in call("workspace", "list")["workspaces"]:
        if found.get("label") == WORKSPACE:
            return found["workspace_id"]
    made = call("workspace", "create", "--label", WORKSPACE, "--cwd", folder, "--no-focus")
    return made["workspace"]["workspace_id"]


def new_tab(label: str, folder: str) -> tuple[str, str]:
    """A new tab in Jarvis's workspace, in `folder`, without taking the focus: (tab id, its pane id)."""
    made = call("tab", "create", "--workspace", workspace(folder), "--label", label, "--cwd", folder, "--no-focus")
    return made["tab"]["tab_id"], made["root_pane"]["pane_id"]


def tab_ids() -> set[str]:
    """Every tab herdr has now (a job whose tab was closed by hand is forgotten)."""
    return {t["tab_id"] for t in call("tab", "list")["tabs"]}


def start(kind: str, name: str, pane: str) -> None:
    """Start an agent of `kind` (claude, codex …) in a new pane, once its shell is ready. Normal permission mode
    always: Jarvis never passes --dangerously-skip-permissions or the like, so the agent still asks before risky
    commands (D182)."""
    # text sent before the shell is ready would still arrive, but herdr wants the pane at its prompt
    tools.wait_for(lambda: bool(call("pane", "read", pane, "--lines", "5", text=True).strip()), SHELL_S, 0.2)
    call("agent", "start", name, "--kind", kind, "--pane", pane, "--timeout", str(START_S * 1000 - 30_000),
         timeout=START_S)
    # live test 2026-11-26: a prompt sent the moment herdr said "started" was lost (Claude Code was still drawing
    # its first screen). Wait until herdr calls it ready for input, then a moment for the screen to settle
    tools.wait_for(lambda: bool(call("agent", "get", pane).get("agent", {}).get("interactive_ready")), READY_S, 0.3)
    time.sleep(SETTLE_S)


def prompt(pane: str, text: str) -> None:
    """Send a prompt and make sure it arrived: herdr waits until the agent is seen working (or done). If it stalled,
    it is sent once more, but only when the words are not on the agent's screen already (never twice).
    herdr refuses with agent_blocked when the agent waits for the owner's own answer: Jarvis never answers it."""
    for attempt in (1, 2):
        try:
            call("agent", "prompt", pane, text, "--wait", "--until", "working", "--until", "blocked", "--until",
                 "done", "--timeout", str(PROMPT_S * 1000), timeout=PROMPT_S + 5)
            return
        except Refused as error:
            if error.code != "agent_prompt_stalled":
                raise
            if attempt == 2 or " ".join(text.split())[:40] in " ".join(screen_of(pane, 30).split()):
                raise RuntimeError("the agent didn't start on it; look at its window before sending it again") \
                    from error
            time.sleep(SETTLE_S)


def screen_of(pane: str, lines: int = READ_LINES) -> str:
    """A pane's recent text (herdr's recent-unwrapped)."""
    return call("pane", "read", pane, "--source", "recent-unwrapped", "--lines", str(lines), text=True)


def pid_of(pane: str, program: str) -> int:
    """The process id of `program` (e.g. "claude") running in a pane, or 0."""
    info = call("pane", "process-info", "--pane", pane).get("process_info") or {}
    return next((int(p["pid"]) for p in info.get("foreground_processes") or [] if p.get("name") == program), 0)


def interrupt(pane: str) -> None:
    """Escape to the agent: Claude Code and Codex stop the current step and keep the session."""
    call("agent", "send-keys", pane, "Escape")


def close_tab(tab: str) -> None:
    """Close one tab (the caller checks it is one of Jarvis's own)."""
    call("tab", "close", tab)
