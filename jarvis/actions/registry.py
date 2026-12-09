"""Typed actions: every single thing Jarvis can DO is an Action of a registered kind.

An Action is plain data ("what to do"): kind + arguments + who asked (origin). A Spec is the
registry entry for a kind ("how to do it safely"): its risk class, how to run it, how to check
that it worked, and how to undo it. Rules, the local classifier and Claude's tools will all
produce the same Actions, so every one of them passes the same gate (safety.md §1).

Risk classes (the policy turns these into ALLOW / CONFIRM / DENY, see policy.py and D128):
  read    only looks at things (time, battery, "what's on my screen")
  view    only changes what you see, and undo puts it back (workspace, a window's place, volume, brightness)
  change  changes something, but nothing is lost (open an app, a setting, a timer, typing, Wi-Fi on)
  loss    may lose unsaved work in ONE app, which usually asks to save itself (close one app or window,
          sleep, Wi-Fi off): asks, except at "free", where a short spoken countdown can stop it
  floor   your data or running work could really be lost (shut down, restart, a terminal, a whole workspace,
          an unknown shell command), or it reaches other people (WhatsApp send, delete): asks at ask/task;
          at "free" the same spoken countdown as `loss` (owner's choice, D129)
  always  asks at EVERY level, free too: clicking a word like Send, Pay, Buy or Delete on a web page or in an
          app (money, posting, things outside Jarvis's own read-back)
  deny    never done by Jarvis (kill processes, stop services, buy …)
"""

from collections.abc import Callable
from dataclasses import dataclass, field

RISKS = ("read", "view", "change", "loss", "floor", "always", "deny")
NO_UNDO = object()  # a snapshot returns this when THIS run can't be undone (e.g. skipping a track)


@dataclass
class Action:
    """One thing to do. Plain data: safe to log (except args), compare and send to a UI."""
    kind: str  # e.g. "jarvis.setting", "system.notify", "shell.run"
    args: dict = field(default_factory=dict)
    origin: str = "cli"  # voice | text | ui | cli | overlay | remote:<device>
    # F369: the words the gate said or asked before running it, kept for the turn's history (a describe() run
    # afterwards can say something else: "close 2 windows" became "close nothing" once they were closed)
    said: str = field(default="", compare=False)


@dataclass
class Spec:
    """How to do one kind of action safely."""
    kind: str
    title: str  # short human name, e.g. "Change a Jarvis setting"
    risk: str  # one of RISKS
    run: Callable[[dict], object]  # does it; returns a short result (shown/spoken), raises on failure
    describe: Callable[[dict], str]  # the action in words, for questions: "change voice.name to F2"
    verify: Callable[[dict, object], bool] | None = None  # did it really work? (looks again, D21)
    snapshot: Callable[[dict], object] | None = None  # saves what undo needs, BEFORE running
    undo: Callable[[dict, object], None] | None = None  # puts it back, given what snapshot saved
    args: dict = field(default_factory=dict)  # argument name -> description (for UIs and tools)
    example: dict = field(default_factory=dict)  # harmless example args (the usertest runs these, D65)
    risk_of: Callable[[dict], str] | None = None  # when the risk depends on the args ("click Send" vs "click Next")
    # F190: can it run at all? Raises with a speakable reason ("I can't find a project called …"). The gate runs it
    # before a question or a countdown, so nobody is asked about something that would fail anyway
    check: Callable[[dict], object] | None = None


_SPECS: dict[str, Spec] = {}


def register(spec: Spec) -> Spec:
    """Add a kind to the registry (each kind once)."""
    if spec.risk not in RISKS:
        raise ValueError(f"{spec.kind}: risk must be one of {RISKS}")
    if spec.kind in _SPECS:
        raise ValueError(f"{spec.kind} is registered twice")
    _SPECS[spec.kind] = spec
    return spec


def get(kind: str) -> Spec:
    """The Spec for a kind; KeyError with the known kinds if it doesn't exist."""
    if kind not in _SPECS:
        raise KeyError(f"unknown action {kind!r}; known: {', '.join(sorted(_SPECS))}")
    return _SPECS[kind]


def specs() -> list[Spec]:
    """Every registered kind, sorted by name."""
    return [_SPECS[kind] for kind in sorted(_SPECS)]


def known_actions() -> list[dict]:
    """Every registered action, for UIs and `ctl actions`: kind, title, risk, arguments, undo."""
    return [{"kind": s.kind, "title": s.title, "risk": s.risk, "args": s.args, "can_undo": s.undo is not None}
            for s in specs()]


# ---------- progress while a long action runs (F49) ----------

PROGRESS: dict = {"say": None}  # the daemon sets it (main.py): text -> said; actions run in worker threads


def progress(text: str) -> None:
    """Say how a long action is getting on ("Pressing share…"). Harmless without a speaker (tests, usertests)."""
    if PROGRESS["say"] is not None:
        try:
            PROGRESS["say"](text)
        except Exception:  # a progress line must never break the action itself
            pass
