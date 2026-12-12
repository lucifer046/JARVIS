"""Coding agents, acting (v1.34 part 2, D182): new jobs, prompts, stop, close, and the record of input and output.

    agent.start {project?, task?, agent?, workspace?}  a NEW terminal window = a new session for a new task
                                                      (D195); workspace: the window goes there (F189,
                                                      F211); "empty" = the lowest free one (F210);
                                                      no project: agents.home, your home folder (F203)
    agent.prompt {text, agent?, hint?}    a prompt to a running agent (read back first: D182, see policy.py)
    agent.stop {agent?, hint?}            Escape: the agent stops its current step and keeps the session
    agent.close {agent?, hint?}           close a job's window, only one Jarvis started itself

What is kept is input and output only (the owner's design): the jobs Jarvis started, the prompts it sent and the
start of each answer, in ~/.jarvis/data/agents.json; the coding desk's snapshot is built from it (`context`).
Split out of agents.py at its size limit; that file has the agent list and picking one (`live`, `pick`).
"""

import json
import re
import time
from difflib import SequenceMatcher
from pathlib import Path

from jarvis.actions.agents import ARGS, STATE, asking, key, live, named, pick
from jarvis.actions.registry import Spec, register
from jarvis.core import config, paths
from jarvis.hands import antigravity_sessions, claude_sessions, desktop, tools
from jarvis.hands import coding_agents as ca

KEPT_PROMPTS = 200  # prompts remembered in agents.json (input only; a few hundred tokens a day)
OMARCHY_AGENT = Path.home() / ".config/omarchy/defaults/agent"  # Omarchy's default coding agent ("claude")
# words never worth a job's name ("add a dark mode toggle to the header" -> "dark-mode")
FILLER = {"a", "an", "the", "to", "of", "in", "into", "for", "and", "on", "with", "please", "add", "make", "create",
          "write", "fix", "this", "that", "my", "me", "it", "is", "can", "you", "new", "some", "all", "up"}


# ---------- projects, the job record ----------

def _store() -> Path:
    """~/.jarvis/data/agents.json: Jarvis's jobs, the prompts it sent and their answers' text (never screens)."""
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


def _note_prompt(agent: ca.Agent, text: str) -> None:
    """Remember a prompt Jarvis sent (input only; the answer stays in the agent's own session)."""
    record = _load()
    record["prompts"].append({"at": time.strftime("%Y-%m-%d %H:%M"), "agent": agent.spoken, "key": key(agent),
                              "folder": agent.folder, "text": text})
    _save(record)


def prompts_since(stamp: str) -> list[dict]:
    """The prompts Jarvis sent since `stamp` ("2026-11-23 00:00", the record's own format), oldest first; each has
    "answer" once its agent answered (v1.36 part 15's weekly count of coding tasks done)."""
    return [p for p in _load()["prompts"] if str(p.get("at", "")) >= stamp]


ANSWER_CHARS = 300  # an answer kept for the coding desk: its first sentences (the agent keeps the whole of it)
# the answer as the Agents page shows it (D294): its lines kept, so headings and lists can be drawn; long enough for a
# full report (the crash check's answer was cut mid-word at 300). 200 prompts x 4000 = under 1 MB at worst.
FULL_CHARS = 4000


def note_answer(agent_key: str, said: str) -> None:
    """Keep an agent's answer with the prompt it answered (the output half of input and output): its start on one
    line for the coding desk, and the answer with its lines for the Agents page."""
    record = _load()
    asked = next((p for p in reversed(record["prompts"]) if p.get("key") == agent_key and not p.get("answer")), None)
    if asked is not None:
        asked["answer"] = " ".join(said.split())[:ANSWER_CHARS]
        asked["answer_full"] = said.strip()[:FULL_CHARS]
        _save(record)


def context(prompts: int = 8) -> str:
    """For the coding desk's snapshot (D182): the agents now, the one used last, and the latest prompts with their
    answers. '' when there is nothing to tell."""
    try:
        running = live()
    except (tools.Unavailable, RuntimeError, LookupError, OSError):
        running = []
    lines = [f"agent: {a.label}; {ca.STATES.get(a.status, a.status)}"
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
    return ca.kind_of(chosen) or (chosen if chosen in ca.SPOKEN else "claude")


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


# F204: "in WP2", "on workspace two": where the agent's window goes, never part of a project's name. Speech gives "WP2"
# and "WS 2" for "workspace 2"
NUMBERS = {"one": "1", "two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7", "eight": "8",
           "nine": "9", "ten": "10"}
_SPACE_WORD = r"(?:workspace|work space|wp|ws)"
_SPACE_NUMBER = rf"(\d{{1,2}}|{'|'.join(NUMBERS)})"
_WORKSPACE = re.compile(rf"\b(?:(?:in|on|at) )?(?:the )?{_SPACE_WORD} ?{_SPACE_NUMBER}\b", re.IGNORECASE)
# F210: "in any of the empty workspaces", "on an empty workspace", "a free one": the lowest workspace with no windows.
# F380 (12-11 17:09): "in some empty window" means the same (a window of its own on a free workspace)
EMPTY = "empty"
_EMPTY = re.compile(rf"\b(?:(?:in|on|at|to) )?(?:(?:any|one|some) (?:of )?)?(?:the |an? |my )?"
                    rf"(?:empty|free|blank|unused) (?:{_SPACE_WORD}s?|windows?|one)\b", re.IGNORECASE)


def placed(args: dict) -> dict:
    """args with a workspace said inside the project words moved to `workspace` (F204: project "WP2" ->
    workspace "2", no project). A workspace already given wins."""
    words = str(args.get("project") or "")
    if _EMPTY.search(words):  # F210: "open claude code in an empty workspace"
        rest = " ".join(_EMPTY.sub(" ", words).split())
        return {**args, "project": rest, "workspace": args.get("workspace") or EMPTY}
    found = _WORKSPACE.search(words)
    if not found:
        return args
    number = NUMBERS.get(found.group(1).lower(), found.group(1))
    rest = " ".join(_WORKSPACE.sub(" ", words).split())
    return {**args, "project": rest, "workspace": args.get("workspace") or number}


def home() -> Path:
    """Where a job with no project works (F203): agents.home, your home folder unless you set another."""
    return Path(str(config.get("agents.home") or "~")).expanduser().resolve()


# F432 (12-12): "ask Claude Code to check Jarvis's logs" found no project called jarvis: the tester's checkout was
# ~/jarvis-test, outside agents.roots. The folder Jarvis runs from is code, never user data (as actions/update.py).
CODE_DIR = Path(__file__).resolve().parents[2]


def project(words: str) -> Path:
    """The project folder `words` name: a path, or a folder directly inside one of agents.roots whose name
    matches. "… which is in documents" only picks the root. Tried in order: the whole name, then every spoken
    word close to a word of the name (F188). No words, or "home" / "my home folder": `home()` (F203), for a job
    that has no project (a look at the system's logs). Never a guess: none or several -> LookupError."""
    if not words.strip():
        return home()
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
    if said == ["home"]:  # "my home folder", "home directory"
        return home()
    if not said:
        raise LookupError("Which project should it work in?")
    folders = [f for r in picked if r.is_dir() for f in [r, *sorted(r.iterdir())] if f.is_dir()]
    wanted = "".join(said)
    found = [f for f in folders if _flat(f.name) == wanted] or [f for f in folders if wanted in _flat(f.name)]
    if not found:  # word by word, each close to a word of the name ("northwend email" -> northwind_email_template)
        found = [f for f in folders
                 if all(any(_alike(w, part) for part in re.findall(r"[a-z0-9]+", f.name.lower())) for w in said)]
    if not found and wanted in {"jarvis", _flat(config.assistant_name())}:
        return CODE_DIR  # F432: "Jarvis" is Jarvis's own code, wherever it was installed (only when no root has it)
    if len(found) == 1:
        return found[0].resolve()
    if not found:
        raise LookupError(f"I can't find a project called {' '.join(said)} in {' or '.join(r.name for r in picked)}.")
    raise LookupError("Which one? " + " or ".join(str(f).replace(str(Path.home()), "~") for f in found[:4]) + ".")


def _where_folder(args: dict) -> str:
    """The folder a start will use, for the read-back ("~/Documents/northwind_email_template"), or the words."""
    words = str(placed(args).get("project") or "")
    try:
        return str(project(words)).replace(str(Path.home()), "~")
    except LookupError:
        return words


def _job_name(task: str, folder: Path, taken: set[str]) -> str:
    """A short, unique job name from the task ("dark-mode"): [a-z][a-z0-9_-]{0,23}, also Claude Code's --name."""
    words = [w for w in re.findall(r"[a-z0-9]+", task.lower()) if w not in FILLER and not w.isdigit()]
    base = "-".join(words[:2]) or re.sub(r"[^a-z0-9]+", "-", folder.name.lower()).strip("-") or "job"
    base = (base if base[0].isalpha() else f"j-{base}")[:24]
    name, n = base, 2
    while name in taken:
        name, n = f"{base}-{n}", n + 1
    return name


# ---------- the actions ----------

def _start(args: dict) -> str:
    """A new task = a new terminal window running a new agent session, with the task as its first prompt (D195)."""
    args = placed(args)  # F204: "WP2" in the project words is the workspace
    kind = _kind(args)
    folder = project(str(args.get("project") or ""))
    task = " ".join(str(args.get("task") or "").split())
    space = _workspace(args) if args.get("workspace") else ""
    record = _load()
    record["jobs"] = {n: j for n, j in record["jobs"].items() if _alive(j)}  # closed by hand: forgotten
    name = _job_name(task, folder, set(record["jobs"]) | {a.name for a in live()})
    agent = ca.start(kind, str(folder), task, name)
    record["jobs"][name] = {"pid": agent.pid, "proc_start": ca.started(agent.pid), "folder": str(folder),
                            "kind": kind, "task": task, "started": time.strftime("%Y-%m-%d %H:%M")}
    _save(record)
    STATE["last"] = key(agent)
    if task:
        _note_prompt(agent, task)
    where = ""
    if space:  # F189: the window goes to that workspace, and so do you; a trust question goes with it (F211)
        ca.move_to(agent, space)
        where = f" on workspace {space}"
    # live check 2026-11-28: in a folder it hasn't been trusted in (your home folder: every time), Claude Code
    # first asks "do you trust this folder?". D196 (owner): a job you asked for starts working at once, so Jarvis
    # answers yes for this one new session, in the folder you named (the read-back said so). If that didn't take,
    # the question is said with its choices for you to answer (F212)
    trusted = ""
    if _new_folder(kind, folder):
        if not _trust(agent):
            agent.status, agent.waiting_for = "blocked", "trust"
            return f"{agent.spoken}{where} is asking you: {asking(agent)}" + (
                " Your task goes in right after you answer." if task else "")
        trusted = " (I said yes to its \"trust this folder?\")"
    return f"Started {agent.spoken}{where}{trusted}" + (
        " with your task. I'll tell you when it's done." if task else ".")


TRUST_DRAWN_S = 1.5  # Claude Code draws its trust question ~0.25 s after it starts (measured): keys wait for it
TRUST_TAKEN_S = 5.0  # after Enter, how long until Claude Code has saved the answer or started its session
# Antigravity signs in first, so its question came after 3.4-4.3 s (measured 4 times); its cursor starts on "Yes",
# so Enter alone is the yes, and pressing it again while it isn't drawn yet can never pick "No"
AGY_TRUST_FIRST_S = 4.0
AGY_TRUST_EVERY_S = 2.0
AGY_TRUST_MAX_S = 14.0


def _new_folder(kind: str, folder: Path) -> bool:
    """Will this agent first ask whether you trust the folder? Claude Code: not trusted in ~/.claude.json (your home
    folder never is for long); Antigravity: not in its trustedWorkspaces. Codex: not known here."""
    if kind == "claude":
        return not claude_sessions.trusted(str(folder))
    return kind == "agy" and not antigravity_sessions.trusted(str(folder))


def _trust(agent: ca.Agent) -> bool:
    """Answer "Yes, I trust this folder" in a job Jarvis just started (D196, D197), in its own window. True once the
    agent took it. Claude Code: the arrow key from "No, exit" (where its cursor starts), then Enter; taken when the
    folder is saved as trusted, or (your home folder, one session only) its status file is there. Antigravity:
    Enter on "Yes" once it is drawn, again every AGY_TRUST_EVERY_S until the folder is in its trusted list."""
    try:
        if agent.kind == "agy":
            began = time.monotonic()
            time.sleep(AGY_TRUST_FIRST_S)
            while time.monotonic() - began < AGY_TRUST_MAX_S:
                ca.choose(agent, 0, numbered=False)
                if tools.wait_for(lambda: antigravity_sessions.trusted(agent.folder), AGY_TRUST_EVERY_S, 0.2):
                    return True
            return False
        time.sleep(TRUST_DRAWN_S)
        ca.choose(agent, 1, numbered=False)
    except (RuntimeError, tools.Unavailable):  # its window didn't come to the front: nothing was pressed
        return False
    status = claude_sessions.home() / "sessions" / f"{agent.pid}.json"
    return tools.wait_for(lambda: claude_sessions.trusted(agent.folder) or status.exists(), TRUST_TAKEN_S, 0.2)


def _kind(args: dict) -> str:
    """The kind of agent a start means: the one named, else the default. One Jarvis can't start (Gemini, OpenCode
    …) is refused, never swapped for another."""
    said = str(args.get("agent") or "").strip()
    kind = ca.kind_of(said) or ("" if said else default_kind())
    if kind not in ca.SPOKEN:
        raise ValueError(f"I can only start Claude Code, Codex or Antigravity, not {said or kind}")
    return kind


def _alive(job: dict) -> bool:
    """Is this job's agent still running (the same process: its pid and start time both match)?"""
    pid = int(job.get("pid") or 0)
    return bool(pid) and ca.started(pid) == str(job.get("proc_start") or "x")


def _workspace(args: dict) -> str:
    """The workspace a start puts the agent's window on: a number, also said "two" or "WP2", or "empty" (F210: the
    lowest-numbered workspace with no windows, looked up now). ValueError otherwise, said plainly."""
    said = str(args.get("workspace") or "").strip().lower()
    if said == EMPTY or _EMPTY.fullmatch(said) or said in ("empty", "free", "blank", "unused"):
        return desktop.empty_workspace()
    found = re.fullmatch(rf"(?:{_SPACE_WORD} ?)?{_SPACE_NUMBER}", str(args.get("workspace") or "").strip().lower())
    if not found:
        raise ValueError(f"{args.get('workspace')} isn't a workspace number")
    return NUMBERS.get(found.group(1), found.group(1))


def _check_start(args: dict) -> None:
    """F190: before the read-back, the agent must be one Jarvis can start, the project exist and the workspace be a
    number."""
    args = placed(args)
    _kind(args)
    project(str(args.get("project") or ""))
    if args.get("workspace"):
        _workspace(args)


def _check_prompt(args: dict) -> None:
    """F190: before the read-back, the agent must be running and not waiting for the owner's own answer."""
    agent = pick(args)
    if agent.status == "blocked":
        raise LookupError(f"{agent.spoken} is waiting for your answer to its own question; answer it in its window")


def _prompt(args: dict) -> str:
    """Send a prompt to a running agent: typed into the terminal window it runs in (D195)."""
    text = " ".join(str(args.get("text") or "").split())
    if not text:
        raise ValueError("there's nothing to send")
    agent = pick(args)
    if agent.status == "blocked":  # its own question is the owner's to answer, never Jarvis's
        raise LookupError(f"{agent.spoken} is waiting for your answer to its own question; answer it in its window")
    ca.send(agent, text)
    _note_prompt(agent, text)
    return "Done." if STATE["talk"] else f"Sent to {agent.spoken}."  # talk mode: a sound, not a sentence each time


def _stop(args: dict) -> str:
    """Escape to the agent: it stops the current step and keeps its session."""
    agent = pick(args)
    ca.interrupt(agent)
    return f"Stopped {agent.spoken}. Its session is kept; tell it to go on when you want."


def _own_job(args: dict) -> tuple[ca.Agent, str, dict]:
    """(the agent, its job name, the job record) for a job Jarvis started; LookupError for any other agent."""
    agent = pick(args)
    record = _load()
    name = next((n for n, j in record["jobs"].items() if j.get("pid") == agent.pid and _alive(j)), "")
    if not name:
        raise LookupError(f"I only close jobs I started; {agent.spoken} is yours, so I left it open")
    return agent, name, record


def _close(args: dict) -> str:
    """Close a job's window: only windows Jarvis started (the owner's own sessions are never closed)."""
    agent, name, record = _own_job(args)
    ca.close(agent)
    record["jobs"].pop(name)
    _save(record)
    if STATE["talk"] == key(agent):
        STATE["talk"] = ""
    return f"Closed the {name} job."



# ---------- registration ----------

def _describe_start(args: dict) -> str:
    """The read-back of a start: which agent, the folder it found, the workspace and the task."""
    args = placed(args)
    kind = ca.SPOKEN.get(ca.kind_of(str(args.get("agent") or "")) or default_kind(), str(args.get("agent") or ""))
    try:
        where = f" on workspace {_workspace(args)}" if args.get("workspace") else ""
    except ValueError:  # not a number: the check refuses it; the words are still described as said
        where = f" on {args['workspace']}"
    said = f"start {kind} in {_where_folder(args)}{where}" + (f' with: "{args["task"]}"' if args.get("task") else "")
    try:
        new = _new_folder(ca.kind_of(str(args.get("agent") or "")) or default_kind(),
                          project(str(args.get("project") or "")))
    except LookupError:
        new = False
    # D196: the read-back says Jarvis will answer the trust question for this job, so "stop" can still cancel it
    return said + (", saying yes to its \"trust this folder?\"" if new else "")


register(Spec(kind="agent.start", title="Start a coding agent on a new task", risk="change", run=_start,
              describe=_describe_start, check=_check_start,
              args={"task": "the first prompt (optional)", "agent": "claude code or codex (optional: the default)",
                    "project": "the project folder: its name or a path (optional: your home folder)",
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
              describe=lambda a: f"close {named(a)}'s window", args=ARGS,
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
    ours = {job.get("pid") for job in record["jobs"].values() if _alive(job)}
    home = str(Path.home())
    # kinds: every agent Jarvis knows, so the page shows a tile for each even when none runs (D294); answer_full is
    # the answer with its lines (older prompts have only the one-line start, which the page shows instead)
    return {"kinds": list(ca.SPOKEN.values()),
            "agents": [{"key": key(a), "kind": ca.SPOKEN.get(a.kind, a.kind), "label": a.label, "status": a.status,
                        "state": ca.STATES.get(a.status, a.status), "folder": a.folder.replace(home, "~"),
                        "title": a.title, "waiting_for": a.waiting_for, "own": a.pid in ours} for a in running],
            "prompts": [{**{k: p.get(k, "") for k in ("at", "agent", "text", "answer", "answer_full")},
                         "folder": str(p.get("folder", "")).replace(home, "~")}
                        for p in reversed(record["prompts"][-40:])]}
