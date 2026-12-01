"""Coding agents in the conversation (v1.34 part 2, D182): Jarvis says when an agent finishes, and talk mode.

    coding.follow(conv, action, outcome)        # after a prompt or a new job: watch that agent, say its answer
    await coding.handle(conv, text, origin, unsure)   # talk mode: the words go to the agent (True = taken)

Following uses no model: it looks at the agent's own state every POLL_S seconds (Claude Code's status file, or
Codex's rollout) and, once the agent stops working, reads its answer the same way "what did Claude Code say" does.
A long answer is shown in full and only its start is spoken (speaking.report). An agent that stops to ask the owner
something is reported with its question and its numbered choices (F212); the owner picks one ("option 2"), Jarvis
never does. One follower per agent: a new prompt replaces the old one.
A new job whose agent first asks "do you trust this folder?" is not done: the owner was told at the start, and the
task (on the agent's command line, D195) goes in by itself once they answer.

Talk mode ("connect me to Claude Code"): everything said goes to that agent as a prompt (with the read-back of
policy.READ_BACK), until "back to Jarvis". Control words ("stop", "yes", "cancel" …) and that phrase still reach
Jarvis, and so do words heard unsurely (they are asked about first, as always).
"""

import asyncio
import time
from pathlib import Path

from jarvis.actions import agent_jobs, agents, registry
from jarvis.actions.gate import Outcome
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import log
from jarvis.hands import tools

logger = log.get("coding")
FOLLOWED = ("agent.start", "agent.prompt", "agent.answer")  # F212: after an answer it works on
POLL_S = 2.0  # how often a followed agent's state is looked at (a few file reads, ~5 ms)
START_WAIT_S = 20.0  # an agent shows "working" within this after a prompt; if it never does, it already finished
MAX_S = 60 * 60  # a job running longer than an hour is not followed any further ("what did it say" still works)
QUIET_MAX_S = 30.0  # how long a finished agent's answer waits for Jarvis to stop talking before it is said anyway
_FOLLOWING: dict[str, asyncio.Task] = {}  # agent key -> its follower


def follow(conv, action: Action, outcome: Outcome) -> None:
    """After a prompt or a new job went out: follow that agent until it finishes (called by learning.acted)."""
    if action.kind not in FOLLOWED or outcome.status != "done" or not (key := agents.last_key()):
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return  # no event loop (a usertest): nobody to tell
    if (old := _FOLLOWING.get(key)) and not old.done():
        old.cancel()
    _FOLLOWING[key] = loop.create_task(_follow(conv, key))


def _state(key: str, since: float = 0.0) -> str | None:
    """The agent's state now ('working', 'idle' …), or None when it is gone. 'trust' while a new session asks
    whether you trust its folder; 'done' when it is idle and its transcript was written after `since` (a wall-clock
    time): a quick answer is said at once (live test: "ready" took 1 s, so "working" was never seen)."""
    found = next((a for a in agents.live() if agents.key(a) == key), None)
    if found is None:
        return None
    if found.waiting_for == "trust":
        return "trust"
    # the transcript, or (Antigravity, D197) its conversation database, whose writes land in the -wal file first
    files = [Path(found.session), Path(found.session + "-wal")] if found.session else []
    written = max((f.stat().st_mtime for f in files if f.exists()), default=0.0)
    return "done" if found.status == "idle" and since and written > since else found.status


async def _follow(conv, key: str) -> None:
    """Wait until the agent has worked and stopped, then say its answer (or its question)."""
    loop, began, worked, since = asyncio.get_running_loop(), time.monotonic(), False, time.time()
    try:
        while time.monotonic() - began < MAX_S:
            await asyncio.sleep(POLL_S)
            state = await loop.run_in_executor(None, _state, key, since)  # file reads: off the event loop
            if state is None:
                if time.monotonic() - began < START_WAIT_S:
                    continue  # a new session writes its status file a moment after it starts
                return  # its window was closed or the session ended
            if state == "trust":
                # the owner is answering it: follow the task from then on
                began, worked, since = time.monotonic(), False, time.time()
                continue
            if state == "working":
                worked = True
            elif worked or state == "done" or time.monotonic() - began > START_WAIT_S:
                said = await loop.run_in_executor(None, registry.get("agent.read").run, {"key": key, "finished": True})
                await loop.run_in_executor(None, agent_jobs.note_answer, key, said)  # the coding desk's output half
                await _quiet(conv)
                await conv.report(Outcome("done", said, kind="agent.read"))
                return
    except (LookupError, tools.Unavailable, RuntimeError, OSError) as error:
        logger.info("stopped following %s: %s", key, error)


async def _quiet(conv) -> None:
    """Wait until Jarvis's own turn has ended: speech has no queue, so a quick answer ("finished: ready" 4 s after a
    start, live test 2026-11-28) was spoken in the middle of "Started Claude Code … I'll tell you when it's done"."""
    began = time.monotonic()
    while (turn := getattr(conv, "turn", None)) and not turn.done() and time.monotonic() - began < QUIET_MAX_S:
        await asyncio.sleep(0.2)


async def handle(conv, text: str, origin: str, unsure: bool) -> bool:
    """Talk mode: send the words to the agent. False = not talk mode (or words Jarvis keeps): answer as usual."""
    if not agents.talking() or unsure:
        return False
    decision = orchestrator.decide(text)
    if decision.tier == "control" or decision.action == "agent.talk":  # "stop", "yes", "back to Jarvis" …
        return False
    conv.mark("decided", text=text, tier="talk", action="agent.prompt")
    await conv.act(Action("agent.prompt", {"key": agents.talking(), "text": text}, origin))
    return True
