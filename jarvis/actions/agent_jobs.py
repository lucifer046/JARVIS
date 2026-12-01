"""Coding agents, acting (v1.34 part 2, D182): new jobs, prompts, stop, close, and the record of input and output.

    agent.start {project, task?, agent?, workspace?}  a NEW herdr tab = a new session for a new task;
                                                      workspace: herdr's window is moved there (F189)
    agent.prompt {text, agent?, hint?}    a prompt to a running agent (read back first: D182, see policy.py)
    agent.stop {agent?, hint?}            Escape: the agent stops its current step and keeps the session
    agent.close {agent?, hint?}           close a job's tab, only one Jarvis started itself

What is kept is input and output only (the owner's design): the jobs Jarvis started, the prompts it sent and the
start of each answer, in ~/.jarvis/data/agents.json; the coding desk's snapshot is built from it (`context`).
Split out of agents.py at its size limit; that file has the agent list and picking one (`live`, `pick`).
"""

import json
import re
import time
from difflib import SequenceMatcher
from pathlib import Path

from jarvis.actions.agents import ARGS, STATE, key, live, named, pick
from jarvis.actions.registry import Spec, register
from jarvis.core import config, paths
from jarvis.hands import claude_sessions, herdr, tools

KEPT_PROMPTS = 200  # prompts remembered in agents.json (input only; a few hundred tokens a day)
OMARCHY_AGENT = Path.home() / ".config/omarchy/defaults/agent"  # Omarchy's default coding agent ("claude")
# words never worth a job's name ("add a dark mode toggle to the header" -> "dark-mode")
FILLER = {"a", "an", "the", "to", "of", "in", "into", "for", "and", "on", "with", "please", "add", "make", "create",
          "write", "fix", "this", "that", "my", "me", "it", "is", "can", "you", "new", "some", "all", "up"}


# ---------- projects, the job record ----------

def _store() -> Path:
    """~/.jarvis/data/agents.json: Jarvis's jobs and the prompts it sent (never the agents' answers or screens)."""
    return paths.folder("data") / "agents.json"


def _load() -> dict:
    """The job record ({"jobs": {name: job}, "prompts": [...]}); empty when missing or unreadable."""
    try:
        found = json.loads(_store().read_text())
    except (OSError, ValueError):
        found = {}
    return {"jobs": dict(found.get("jobs") or {}), "prompts": list(found.get("prompts") or [])}


def _save(record: dict) -> None:
    """Write the job record (private to you: 0600, like every Jarvis file)."""
    record["prompts"] = record["prompts"][-KEPT_PROMPTS:]
    paths.write_text_atomic(_store(), json.dumps(record, indent=1))


def _note_prompt(agent: herdr.Agent, text: str) -> None:
    """Remember a prompt Jarvis sent (input only; the answer stays in the agent's own session)."""
    record = _load()
    record["prompts"].append({"at": time.strftime("%Y-%m-%d %H:%M"), "agent": agent.spoken, "key": key(agent),
                              "folder": agent.folder, "text": text})
    _save(record)


ANSWER_CHARS = 300  # an answer kept for the coding desk: its first sentences (the agent keeps the whole of it)


def note_answer(agent_key: str, said: str) -> None:
    """Keep the start of an agent's answer with the prompt it answered (the output half of input and output)."""
    record = _load()
    asked = next((p for p in reversed(record["prompts"]) if p.get("key") == agent_key and not p.get("answer")), None)
    if asked is not None:
        asked["answer"] = " ".join(said.split())[:ANSWER_CHARS]
        _save(record)


def context(prompts: int = 8) -> str:
    """For the coding desk's snapshot (D182): the agents now, the one used last, and the latest prompts with their
    answers. '' when there is nothing to tell."""
    try:
        running = live()
    except (tools.Unavailable, RuntimeError, LookupError, OSError):
        running = []
    lines = [f"agent: {a.label}; {herdr.STATES.get(a.status, a.status)}"
             + (" (used last)" if key(a) == STATE["last"] else "") for a in running]
    for asked in _load()["prompts"][-prompts:]:
        lines.append(f"{asked['at']} asked {asked['agent']}: {asked['text']}"
                     + (f" -> {asked['answer']}" if asked.get("answer") else ""))
    return "\n".join(lines)


def default_kind() -> str:
    """agents.default, else Omarchy's default coding agent, else Claude Code."""
    chosen = str(config.get("agents.default") or "")
    if not chosen:
        try:
            chosen = OMARCHY_AGENT.read_text().strip()
        except OSError:
            chosen = ""
    return herdr.kind_of(chosen) or (chosen if chosen in herdr.SPOKEN else "claude")


def _flat(words: str) -> str:
    """'My Portfolio-Site' -> 'myportfoliosite' (for comparing spoken words with folder names)."""
    return "".join(c for c in words.lower() if c.isalnum())


# "… folder which is in documents folder", "… in my documents": where it is, not part of its name (F188)
_PLACE = re.compile(r"\b(?:which|that) (?:is|are|s) (?:in|inside|under) (?:the |my )?(\w+)(?: folder| directory)?\b|"
                    r"\b(?:in|inside|under) (?:the |my )?(\w+) (?:folder|directory)\b")
_NOT_NAME = {"the", "my", "project", "folder", "repo", "directory", "called", "named"}
CLOSE = 0.8  # how alike a spoken word and a word of a folder's name must be ("northwend" ~ "northwind": 0.9)


def _alike(said: str, word: str) -> bool:
    """A spoken word matches a word of a folder's name: the same, its start ("dl" ~ "dl"), or one or two letters
    off (speech: "Northwend" for "northwind")."""
    return said == word or (len(said) >= 3 and word.startswith(said)) or \
        (len(said) >= 4 and SequenceMatcher(None, said, word).ratio() >= CLOSE)


def project(words: str) -> Path:
    """The project folder `words` name: a path, or a folder directly inside one of agents.roots whose name
    matches. "… which is in documents" only picks the root. Tried in order: the whole name, then every spoken
    word close to a word of the name (F188). Never a guess: none or several -> LookupError (several are named)."""
    given = Path(words.strip()).expanduser()
    if words.strip().startswith(("/", "~")):
        if given.is_dir():
            return given.resolve()
        raise LookupError(f"There's no folder {words.strip()}.")
    roots = [Path(str(r)).expanduser() for r in config.get("agents.roots")]
    lowered = words.lower()
    places = [g for found in _PLACE.finditer(lowered) for g in found.groups() if g]
    picked = [r for r in roots if any(_flat(r.name) == _flat(place) for place in places)] or roots
    said = [w for w in re.findall(r"[a-z0-9]+", _PLACE.sub(" ", lowered)) if w not in _NOT_NAME]
    if not said:
        raise LookupError("Which project should it work in?")
    folders = [f for r in picked if r.is_dir() for f in [r, *sorted(r.iterdir())] if f.is_dir()]
    wanted = "".join(said)
    found = [f for f in folders if _flat(f.name) == wanted] or [f for f in folders if wanted in _flat(f.name)]
    if not found:  # word by word, each close to a word of the name ("northwend email" -> northwind_email_template)
        found = [f for f in folders
                 if all(any(_alike(w, part) for part in re.findall(r"[a-z0-9]+", f.name.lower())) for w in said)]
    if len(found) == 1:
        return found[0].resolve()
    if not found:
        raise LookupError(f"I can't find a project called {' '.join(said)} in {' or '.join(r.name for r in picked)}.")
    raise LookupError("Which one? " + " or ".join(str(f).replace(str(Path.home()), "~") for f in found[:4]) + ".")


def _where_folder(args: dict) -> str:
    """The folder a start will use, for the read-back ("~/Documents/northwind_email_template"), or the words."""
    try:
        return str(project(str(args.get("project") or ""))).replace(str(Path.home()), "~")
    except LookupError:
        return str(args.get("project") or "")


def _job_name(task: str, folder: Path, taken: set[str]) -> str:
    """A short, unique tab and agent name from the task ("dark-mode"), herdr's rule: [a-z][a-z0-9_-]{0,31}."""
    words = [w for w in re.findall(r"[a-z0-9]+", task.lower()) if w not in FILLER and not w.isdigit()]
    base = "-".join(words[:2]) or re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-") or "job"
    base = (base if base[0].isalpha() else f"j-{base}")[:24]
    name, n = base, 2
    while name in taken:
        name, n = f"{base}-{n}", n + 1
    return name


# ---------- the actions ----------

def _start(args: dict) -> str:
    """A new task = a new herdr tab in Jarvis's workspace = a new agent session, given its first prompt."""
    kind = herdr.kind_of(str(args.get("agent") or "")) or default_kind()
    folder = project(str(args.get("project") or ""))
    task = " ".join(str(args.get("task") or "").split())
    record, alive = _load(), herdr.tab_ids()  # herdr not running: unavailable, said plainly
    record["jobs"] = {n: j for n, j in record["jobs"].items() if j.get("tab") in alive}  # closed by hand: forgotten
    name = _job_name(task, folder, set(record["jobs"]) | {a.name for a in herdr.agents()})
    tab, pane = herdr.new_tab(name, str(folder))
    record["jobs"][name] = {"tab": tab, "pane": pane, "folder": str(folder), "kind": kind, "task": task,
                            "started": time.strftime("%Y-%m-%d %H:%M")}
    _save(record)
    agent = herdr.Agent(name=name, kind=kind, status="idle", pane=pane, folder=str(folder), workspace="", tab=name)
    STATE["last"] = key(agent)
    try:
        herdr.start(kind, name, pane)
    except LookupError as error:
        if "blocked" not in str(error):
            raise
        # live test 2026-11-26: in a folder it hasn't seen, Claude Code first asks "Do you trust this folder?". That
        # question is the owner's (a security check), never Jarvis's: show it, and send the task once it's answered
        if task:
            STATE["waiting"][key(agent)] = task
        herdr.show(agent)
        return (f"{agent.spoken} is asking whether you trust this folder. Answer it in its window"
                + ("; I'll send your task right after." if task else "."))
    if task:
        herdr.prompt(pane, task)
        _note_prompt(agent, task)
    shown = herdr.show(agent)
    if args.get("workspace"):
        herdr.move_to(_workspace(args))
        shown = f"Showing it on workspace {_workspace(args)}."
    said = f"Started {agent.spoken}" + (" with your task. I'll tell you when it's done." if task else ".")
    return f"{said} {shown}" if args.get("workspace") or not shown.startswith(("Showing", "Opened")) else said


def _workspace(args: dict) -> str:
    """The workspace a start puts herdr's window on: a number (ValueError otherwise, said plainly)."""
    found = re.fullmatch(r"(?:workspace )?(\d{1,2})", str(args.get("workspace") or "").strip().lower())
    if not found:
        raise ValueError(f"{args.get('workspace')} isn't a workspace number")
    return found.group(1)


def _check_start(args: dict) -> None:
    """F190: before the read-back, the project must exist and the workspace be a number."""
    project(str(args.get("project") or ""))
    if args.get("workspace"):
        _workspace(args)


def _check_prompt(args: dict) -> None:
    """F190: before the read-back, the agent must be running and not waiting for the owner's own answer."""
    agent = pick(args)
    if agent.status == "blocked":
        raise LookupError(f"{agent.spoken} is waiting for your answer to its own question; answer it in its window")


def send_waiting(agent_key: str) -> bool:
    """Send a new job's first task that waited for the owner's answer to the agent's start-up question.
    True when one was sent (services/coding.py calls this once the agent is ready)."""
    task = STATE["waiting"].pop(agent_key, "")
    if not task:
        return False
    agent = pick({"key": agent_key})
    herdr.prompt(agent.pane, task)
    _note_prompt(agent, task)
    return True


def _prompt(args: dict) -> str:
    """Send a prompt to a running agent: through herdr, or typed into the terminal a Claude Code session runs in."""
    text = " ".join(str(args.get("text") or "").split())
    if not text:
        raise ValueError("there's nothing to send")
    agent = pick(args)
    if agent.status == "blocked":  # its own question is the owner's to answer, never Jarvis's
        raise LookupError(f"{agent.spoken} is waiting for your answer to its own question; answer it in its window")
    if agent.pane:
        herdr.prompt(agent.pane, text)
    else:
        claude_sessions.send(agent, text)
    _note_prompt(agent, text)
    return "Done." if STATE["talk"] else f"Sent to {agent.spoken}."  # talk mode: a sound, not a sentence each time


def _stop(args: dict) -> str:
    """Escape to the agent: it stops the current step and keeps its session."""
    agent = pick(args)
    if agent.pane:
        herdr.interrupt(agent.pane)
    else:
        claude_sessions.interrupt(agent)
    return f"Stopped {agent.spoken}. Its session is kept; tell it to go on when you want."


def _own_job(args: dict) -> tuple[herdr.Agent, str, dict]:
    """(the agent, its job name, the job record) for a job Jarvis started; LookupError for any other agent."""
    agent = pick(args)
    record = _load()
    name = next((n for n, j in record["jobs"].items() if j.get("pane") == agent.pane and agent.pane), "")
    if not name:
        raise LookupError(f"I only close jobs I started; {agent.spoken} is yours, so I left it open")
    return agent, name, record


def _close(args: dict) -> str:
    """Close a job's tab: only tabs Jarvis started (the owner's own sessions are never closed)."""
    agent, name, record = _own_job(args)
    herdr.close_tab(record["jobs"].pop(name)["tab"])
    _save(record)
    if STATE["talk"] == key(agent):
        STATE["talk"] = ""
    return f"Closed the {name} job."



# ---------- registration ----------

register(Spec(kind="agent.start", title="Start a coding agent on a new task", risk="change", run=_start,
              describe=lambda a: f"start {herdr.SPOKEN.get(herdr.kind_of(str(a.get('agent') or '')) or default_kind())}"
              f" in {_where_folder(a)}" + (f" on workspace {a['workspace']}" if a.get("workspace") else "")
              + (f' with: "{a["task"]}"' if a.get("task") else ""), check=_check_start,
              args={"task": "the first prompt (optional)", "agent": "claude code or codex (optional: the default)",
                    "project": "the project folder: its name or a path",
                    "workspace": "optional: the workspace number to show it on"},
              example={"project": "no folder has this jarvis usertest name"}))  # stops at "I can't find a project"
register(Spec(kind="agent.prompt", title="Send a prompt to a coding agent", risk="change", run=_prompt,
              describe=lambda a: f'send "{a.get("text", "")}" to {named(a)}', args={**ARGS, "text": "the prompt"},
              check=_check_prompt,
              example={"agent": "no agent has this jarvis usertest name", "text": "hello"}))
register(Spec(kind="agent.stop", title="Stop a coding agent's current step", risk="change", run=_stop,
              describe=lambda a: f"stop {named(a)}", args=ARGS,
              example={"agent": "no agent has this jarvis usertest name"}))
register(Spec(kind="agent.close", title="Close a coding job Jarvis started", risk="loss", run=_close,
              check=_own_job,  # F191: your own session is refused at once, never counted down first
              describe=lambda a: f"close {named(a)}'s tab", args=ARGS,
              example={"agent": "no agent has this jarvis usertest name"}))


# ---------- the Agents page (web and phone, part 3) ----------

def overview() -> dict:
    """Every coding agent with its state, and the latest prompts with their answers (newest first): the Agents page
    on the web and the phone. Read-only: its buttons go through the gate as agent.* actions."""
    try:
        running = live()
    except (tools.Unavailable, RuntimeError, LookupError, OSError):
        running = []
    record = _load()
    ours = {job.get("pane") for job in record["jobs"].values()}
    home = str(Path.home())
    return {"agents": [{"key": key(a), "kind": herdr.SPOKEN.get(a.kind, a.kind), "label": a.label, "status": a.status,
                        "state": herdr.STATES.get(a.status, a.status), "folder": a.folder.replace(home, "~"),
                        "title": a.title, "waiting_for": a.waiting_for, "where": "herdr" if a.pane else "terminal",
                        "own": bool(a.pane) and a.pane in ours} for a in running],
            "prompts": [{k: p.get(k, "") for k in ("at", "agent", "text", "answer")}
                        for p in reversed(record["prompts"][-15:])]}
