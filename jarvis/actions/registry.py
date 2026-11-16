"""Typed actions: every single thing Jarvis can DO is an Action of a registered kind.

An Action is plain data ("what to do"): kind + arguments + who asked (origin). A Spec is the
registry entry for a kind ("how to do it safely"): its risk class, how to run it, how to check
that it worked, and how to undo it. Rules, the local classifier and Claude's tools will all
produce the same Actions, so every one of them passes the same gate (safety.md §1).

Risk classes (the policy turns these into ALLOW / CONFIRM / DENY, see policy.py):
  read    only looks at things (time, battery, "what's on my screen")
  change  changes something you can easily change back (volume, a setting, a window)
  floor   always asks at every level: send/post, delete, power, system changes, money, secrets
  deny    never done by Jarvis (kill processes, stop services, buy …)
"""

from collections.abc import Callable
from dataclasses import dataclass, field

RISKS = ("read", "change", "floor", "deny")
NO_UNDO = object()  # a snapshot returns this when THIS run can't be undone (e.g. skipping a track)


@dataclass
class Action:
    """One thing to do. Plain data: safe to log (except args), compare and send to a UI."""
    kind: str  # e.g. "jarvis.setting", "system.notify", "shell.run"
    args: dict = field(default_factory=dict)
    origin: str = "cli"  # voice | text | ui | cli | overlay | remote:<device>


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
