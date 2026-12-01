"""Coding agents in the conversation (v1.34 part 2, D182): Jarvis says when an agent finishes, and talk mode.

    coding.follow(conv, action, outcome)        # after a prompt or a new job: watch that agent, say its answer
    await coding.handle(conv, text, origin, unsure)   # talk mode: the words go to the agent (True = taken)

Following uses no model: it looks at the agent's own state every POLL_S seconds (herdr's state, or Claude Code's
status file) and, once the agent stops working, reads its answer the same way "what did Claude Code say" does.
A long answer is shown in full and only its start is spoken (speaking.report). An agent that stops to ask the owner
something is reported with its question, never answered. One follower per agent: a new prompt replaces the old one.
A new job whose agent first asked "do you trust this folder?" gets its task once the owner has answered.

Talk mode ("connect me to Claude Code"): everything said goes to that agent as a prompt (with the read-back of
policy.READ_BACK), until "back to Jarvis". Control words ("stop", "yes", "cancel" …) and that phrase still reach
Jarvis, and so do words heard unsurely (they are asked about first, as always).
"""

import asyncio
import time

from jarvis.actions import agent_jobs, agents, registry
from jarvis.actions.gate import Outcome
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.core import log
from jarvis.hands import tools

logger = log.get("coding")
FOLLOWED = ("agent.start", "agent.prompt")
POLL_S = 2.0  # how often a followed agent's state is looked at (a few file reads, ~5 ms)
START_WAIT_S = 20.0  # an agent shows "working" within this after a prompt; if it never does, it already finished
MAX_S = 60 * 60  # a job running longer than an hour is not followed any further ("what did it say" still works)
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


def _state(key: str) -> str | None:
    """The agent's state now ('working', 'idle' …), or None when it is gone."""
    return next((a.status for a in agents.live() if agents.key(a) == key), None)


async def _follow(conv, key: str) -> None:
    """Wait until the agent has worked and stopped, then say its answer (or its question)."""
    loop, began, worked = asyncio.get_running_loop(), time.monotonic(), False
    try:
        while time.monotonic() - began < MAX_S:
            await asyncio.sleep(POLL_S)
            state = await loop.run_in_executor(None, _state, key)  # file and herdr reads: off the event loop
            if state is None:
                return  # its tab was closed or the session ended
            if state == "blocked" and key in agents.waiting():
                continue  # the owner is answering its start-up question ("trust this folder?"): not done yet
            if state == "idle" and await loop.run_in_executor(None, agent_jobs.send_waiting, key):
                began, worked = time.monotonic(), False  # the first task went out just now: follow it from here
                continue
            if state == "working":
                worked = True
            # herdr's "done" = a turn completed (the prompt was confirmed arriving, so it is this one): a quick
            # answer is said at once instead of after START_WAIT_S (live test: "ready" took 1 s, was said at 20 s)
            elif worked or state == "done" or time.monotonic() - began > START_WAIT_S:
                said = await loop.run_in_executor(None, registry.get("agent.read").run, {"key": key, "finished": True})
                await loop.run_in_executor(None, agent_jobs.note_answer, key, said)  # the coding desk's output half
                await conv.report(Outcome("done", said, kind="agent.read"))
                return
    except (LookupError, tools.Unavailable, RuntimeError, OSError) as error:
        logger.info("stopped following %s: %s", key, error)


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
