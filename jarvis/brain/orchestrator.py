"""The brain's front door: every request (spoken or typed) comes here, and this decides who answers.

This is the ONLY brain file the rest of Jarvis imports (AGENTS.md §3). Each brain is connected here,
tried fastest first:
  T0  fastpath/     control words (v1.7), exact desktop rules (v1.10), learned (v1.13)    < 1 ms
  T2  claude/       Haiku agent with tools (v1.12)                                         1-4 s
  T3  claude/       Sonnet, a separate process for questions, when chosen (v1.14, D226)     several s
      claude/       the coding desk: its own process for coding-agent requests (v1.34, D182)  1-4 s
      chat_api.py   Groq, the backup brain when Claude can't answer (v1.14; paused in v1, D181)
      claude/       the proactive mind: its own process, asked by services/mind.py, never by you (D325)
Which model brain answers, and who is resting after a failure, is decided by router.py.
In v1 only Claude answers (D181): the local model is no longer a brain (the T1 classifier and the
local backup brain were removed), and Groq waits paused until the owner turns it on.

The conversation uses: decide() for every request; warm() at key-down; think() for a model turn;
interrupt() on "stop" / barge-in; tool_actions() + tool_result() when a brain calls a tool; mind() for the
proactive mind's looks (services/mind.py);
acted_on() after every action (for follow-ups like "close it"); learn() / learned_*() for the
learned fast path (D49).
"""

import asyncio
import contextlib
import re
import time
from dataclasses import dataclass, field

from jarvis.actions import agent_jobs, agents, browser, memory, routines
from jarvis.actions.registry import Action
from jarvis.brain import router
from jarvis.brain.chat_api import ChatAgent, ProviderError
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.claude.agent import MIND_TOOLS, BrainError, Claude, Vision, oneshot
from jarvis.brain.claude.prompts import FULL_MARK
from jarvis.brain.fastpath import control, hinglish, learned, rules
from jarvis.brain.requests import SCREEN, about_screen, is_coding, is_question, is_study, needs_thought
from jarvis.browser import profiles
from jarvis.core import config, log
from jarvis.hands import claude_desktop, desktop
from jarvis.hands import tools as hand_tools

logger = log.get("brain")
ESCALATE = claude_tools.ESCALATE  # Haiku's "hand this to Sonnet" tool (services/brain_turn.py handles it)
untrusted = claude_tools.untrusted  # wrap outside text as data for a model (a fake closing tag is disarmed)
SCREEN_TOOL = claude_tools.SCREEN  # the screen tool: op agent is the conversation's (services/screen_agent.py)
WHATSAPP = claude_tools.WHATSAPP  # the WhatsApp tool (services/whatsapp.py handles it; sends go through the gate)
# used through here only
__all__ = ["BrainError", "FULL_MARK", "MIND_TOOLS", "SCREEN", "about_screen", "is_question", "is_study"]


@dataclass
class Decision:
    """Who answers a request, and with what."""
    tier: str  # "control" | "rule" | "learned" (T0) | "agent" (a model brain) | "placeholder"
    action: str  # control: cancel, yes … ; rule/learned: an action kind or "say"; agent: "sonnet" for its questions
    text: str  # the request as heard or typed
    arg: str = ""  # extra detail for some control words: the corrected name for "correct"
    args: dict = field(default_factory=dict)  # rule: the action's arguments ("say": {"text": reply})
    actions: list = field(default_factory=list)  # rule: the parts of a request with several commands
    # ("workspace 5 pe jao aur WhatsApp kholo"), run in order (D132)


# the brains (made on first use), news for them, the last thing acted on, and who is answering now
_STATE: dict = {"claude": None, "sonnet": None, "coding": None, "groq": None, "mind": None, "notes": [], "target": None,
                "answering": None, "focus": {},  # focus: name -> (text, until), see focus()
                # each one's not yet heard answers of the others (D226; the coding desk too, F366)
                "untold": {"claude": [], "sonnet": [], "coding": []},
                "desk_asked": 0.0,  # F205: until when an answer goes back to the coding desk that asked
                "asked": ""}  # F350: the words of the model turn in progress, for tool_actions' check
DESK_ANSWER_S = 90  # how long the coding desk's question stays open ("which project?" ... "it's workspace 2")
UNTOLD_EXCHANGES, UNTOLD_CHARS = 3, 2000  # D226: how much one model is told of the other's answers
FOLLOW_UP_S = 120  # "close it" means the last window/app Jarvis acted on, for this long after the action

def decide(text: str) -> Decision:
    """Pick the fastest brain that can handle `text`."""
    action = control.match(text)
    if action:
        return Decision("control", action, text, control.correction(text) if action == "correct" else "")
    found = rules.match(text, last_target())
    if found:
        return Decision("rule", found[0], text, args=found[1])
    found = learned.match(text)  # after the rules: a rule always wins over something learned
    if found:
        return Decision("learned", found[0], text, args=found[1])
    found = _hinglish_or_parts(text) or _scene(text)
    if isinstance(found, Decision):
        return found
    hard = questions_sonnet() and is_question(text)
    return Decision("placeholder" if unavailable(hard) else "agent", "sonnet" if hard else "", text)


def _hinglish_or_parts(text: str) -> Decision | None:
    """D132: a Hinglish command ("WhatsApp kholo"), or several commands in one sentence ("workspace 5 pe jao aur
    wahan WhatsApp open karo", "switch to workspace 5 and open whatsapp"), answered by the rules when EVERY part
    is a rule. Otherwise None: the request goes to the brain exactly as it was said (no guessing)."""
    pieces = hinglish.parts(text)
    if not pieces or pieces == [control.normalise(text)]:
        return None  # nothing was rewritten or split: the English rules above already said no
    if len(pieces) == 1 and (action := control.match(pieces[0])):
        return Decision("control", action, text)
    found = [rules.match(piece, last_target()) for piece in pieces]
    if not all(found) or any(kind == "say" for kind, _ in found):
        return None
    actions = [Action(kind, args) for kind, args in found] if len(found) > 1 else []
    return Decision("rule", found[0][0], text, args=found[0][1], actions=actions)


def is_instant(sentence: str) -> bool:
    """Is this sentence an instant command (a rule, or Hinglish / several parts that are all rules)? Scenes may
    only hold these, so a scene runs the same every time (v1.25)."""
    if rules.match(sentence, last_target()):
        return True
    found = _hinglish_or_parts(sentence)
    return isinstance(found, Decision) and found.tier == "rule"


def step_action(sentence: str, origin: str = "cli") -> Action | None:
    """One instant command as its Action ("go to workspace 2" -> workspace.go {number: 2}); None when it isn't one
    (or only says something). A scene's steps and v1.36's suggested routines (services/suggest.py) both use it."""
    part = rules.match(sentence, last_target())
    return Action(part[0], part[1], origin) if part and part[0] != "say" else None


_SCENE = re.compile(r"(?:run|start|begin|activate|switch to|go into|enter)? ?(?:the |my )?(.+?) (?:mode|scene|routine)|"
                    r"(?:run|start) (?:the )?(?:scene|routine) (.+)")


def _scene(text: str) -> Decision | None:
    """v1.25: "study mode" / "run scene study": a saved scene's steps as one rule request (run in order through the
    gate; a step that asks keeps the rest for after the yes). None if no scene by that name."""
    found = _SCENE.fullmatch(control.normalise(text))
    if not found:
        return None
    name = routines.scene_name(found.group(1) or found.group(2) or "")
    steps = routines.scenes().get(name)
    if not steps:
        return None
    actions = []
    for step in steps:
        if (action := step_action(step)) is None:
            return Decision("rule", "say", text, args={"text": f"The {name} scene has a step I can't do now: {step}."})
        actions.append(action)
    return Decision("rule", actions[0].kind, text, args=actions[0].args, actions=actions if len(actions) > 1 else [])


def _to_desk(text: str) -> bool:
    """Does this turn go to the coding desk: words about the agents, (F205, log 2026-11-27 01:23) the answer
    to a question the coding desk asked just before ("It's workspace 2" has no agent word; used once), or (F212)
    the answer to an agent's question Jarvis said in the last few minutes."""
    answering = time.monotonic() < _STATE["desk_asked"]
    _STATE["desk_asked"] = 0.0
    # F212: Jarvis just said an agent's question ("trust this folder? 1: No 2: Yes"): "yes, trust it" answers it
    return is_coding(text) or answering or bool(agents.asked())


def resting_until() -> float:
    """When Claude, Jarvis's everyday brain, may answer again after a rest (0.0 when it isn't resting): v1.36 part 7
    says a long rest out loud."""
    return router.resting_until("claude")


def unavailable(hard: bool = False) -> str:
    """'' if at least one model brain may answer, else why none can (said to you instead of guessing)."""
    reasons = [router.unavailable(p) for p in router.chain(hard)]
    if not reasons:
        return "no brain is set up (brain.providers is empty)"
    return "" if not all(reasons) else "; ".join(dict.fromkeys(reasons))


def brains() -> list[dict]:
    """Each model brain and whether it can answer now (Settings page, `ctl brains`)."""
    return router.status()


# ---------- the model brains ----------

def _brain(name: str):
    """The brain object for a provider (made on first use): a Claude process or a chat-API agent."""
    if _STATE[name] is None:
        _STATE[name] = Claude(hard=name == "sonnet", coding=name == "coding") if name in router.SAME_PLAN \
            else ChatAgent(name)
    return _STATE[name]


def _processes() -> list[Claude]:
    """The Claude processes that exist (Haiku, Sonnet, the coding desk and the mind)."""
    return [_STATE[n] for n in (*router.SAME_PLAN, "mind") if _STATE[n] is not None]


def mind_unavailable() -> str:
    """'' when the proactive mind can think now, else why not (Claude resting after a limit, no claude command)."""
    return router.unavailable("claude")


async def mind(text: str) -> str:
    """D325: one look of the proactive mind (its own Claude process, its own tools): the report in, its whole reply
    out (services/mind.py reads the decision at its end). Its tool calls arrive through its MCP server as
    "proactive". Raises BrainError (a usage limit rests every Claude brain: it is one plan) or Unavailable."""
    if why := mind_unavailable():  # resting or no CLI: the same plan and command as the voice brain
        raise BrainError(why, limited="usage limit" in why)
    if _STATE["mind"] is None:
        _STATE["mind"] = Claude(mind=True)
    said = []
    try:
        async with contextlib.aclosing(_STATE["mind"].ask(text)) as events:
            async for kind, value in events:
                if kind == "text":
                    said.append(str(value))
    except BrainError as error:
        if error.limited:
            router.failed("claude", "limited", str(error))
        raise
    return "".join(said)


async def warm() -> None:
    """Key-down (D47): start the Haiku process while you are still talking. Errors wait for the turn."""
    if not router.unavailable("claude"):
        try:
            await _brain("claude").warm()
        except (BrainError, hand_tools.Unavailable, OSError):
            pass  # think() will report it properly


async def think(text: str, run_tool, hard: bool = False, picture: bytes | None = None, only: str | None = None):
    """One model turn, trying each brain in turn until one answers.

    Yields ("provider", name) when a brain starts, then ("text", piece) / ("tool", (name, input)) /
    ("done", info); ("failover", (name, why)) when a brain failed BEFORE its answer started and the
    next one is tried. run_tool(name, input) -> (text, is_error) runs the backup brains' tool calls
    (Claude's arrive separately, through its MCP server). only: try just this brain (escalation).
    Raises BrainError when none could answer, or when one failed halfway (never spliced, never repeated).
    """
    reasons, limited = [], True
    _STATE["asked"] = text
    for provider in [only] if only else router.chain(hard, coding=not hard and _to_desk(text)):
        why = router.unavailable(provider)
        if why:
            reasons.append(why)
            limited = limited and "usage limit" in why
            continue
        started = False
        _STATE["answering"] = provider
        try:
            yield ("provider", provider)
            said = []
            async with contextlib.aclosing(_ask(provider, text, run_tool, picture)) as events:  # F30: see _ask
                async for kind, value in events:
                    started = started or kind in ("text", "tool")
                    if kind == "text":
                        said.append(str(value))
                    yield (kind, value)
            router.succeeded(provider)
            if provider == "coding" and "?" in "".join(said):  # F205: its question's answer comes back to it
                _STATE["desk_asked"] = time.monotonic() + DESK_ANSWER_S
            return
        except (BrainError, ProviderError, hand_tools.Unavailable, OSError) as error:
            kind = error.kind if isinstance(error, ProviderError) else (
                "limited" if getattr(error, "limited", False) else "down")
            router.failed(provider, kind, str(error), getattr(error, "retry_after", None))
            logger.warning("%s failed (%s): %s", provider, kind, error)
            if started:  # part of an answer was spoken or a tool ran: never start over elsewhere
                raise BrainError(f"{router.NAMES[provider]} stopped halfway: {error}") from error
            reasons.append(f"{router.NAMES[provider]}: {error}")
            limited = limited and kind == "limited"
            yield ("failover", (provider, str(error)))
        finally:
            _STATE["answering"] = None
    raise BrainError("; ".join(reasons) or "no brain could answer", limited=bool(reasons) and limited)


async def _ask(provider: str, text: str, run_tool, picture: bytes | None):
    """One brain's events for one request."""
    brain = _brain(provider)
    # F92: hyprctl twice and a memory search: in a worker thread, never on the event loop. The coding desk gets
    # the agents and the recent prompts and answers instead (D182: input and output only)
    snap = await asyncio.get_running_loop().run_in_executor(None, coding_snapshot if provider == "coding" else snapshot,
                                                            text)
    if provider in router.SAME_PLAN:
        events = brain.ask(text, snap, picture if provider == "sonnet" else None, _untold(provider),
                           effort=_effort(provider, text))
    else:
        events = brain.ask(text, snap, run_tool)
    # F30 (reproduced 2026-11-21): a turn cut off while its answer was being spoken left this generator paused
    # and still holding the Claude process's lock; 2 s later the interrupt fallback killed the process and the
    # next request started a new one (~5 s instead of ~1 s). Closing it releases the lock at once
    async with contextlib.aclosing(events):
        async for event in events:
            yield event
    if provider in _STATE["untold"] and brain.recent:  # D226: the others are told this on their next request
        # F366 (12-09 14:35): the coding desk is told too, and tells the others. Before, "ask Claude Code to check
        # the problem you just found" got "I don't have that earlier message": Haiku had found it, not the desk
        for name, other in _STATE["untold"].items():
            if name != provider:
                other[:] = [*other[1 - UNTOLD_EXCHANGES:], brain.recent[-1]]


def _untold(provider: str) -> str:
    """D226: Haiku, Sonnet and the coding desk (F366) are three processes: what the others answered since this one
    last spoke, so "and why not B?" after Sonnet's answer makes sense to Haiku, and "ask Claude Code about the
    problem you just found" makes sense to the desk. Told once; '' when there is nothing new."""
    news = _STATE["untold"].get(provider) or []
    if not news:
        return ""
    lines = "\n".join(f"User: {you}\nAssistant: {me[:UNTOLD_CHARS]}" for you, me in news)
    news.clear()
    return f"Earlier in this conversation (another model answered):\n{lines}\n\n"


def _effort(provider: str, text: str) -> str:
    """The effort for one request ('' = the process's own). A question: brain.question_effort, whichever model answers
    it (D226). Haiku's other complex requests: medium, unless brain.effort is higher (D224). Coding desk: its own."""
    if provider == "sonnet" or provider == "claude" and is_question(text):
        return str(config.get("brain.question_effort"))
    if provider == "claude" and needs_thought(text) and config.get("brain.effort") == "low":
        return "medium"
    return ""


async def ask_once(system: str, text: str, model: str = "haiku", own: bool = False) -> str:
    """One tool-less request to Claude (no conversation, no tools: it can only propose, never act).
    Used by the WhatsApp assistant to sort and summarise messages (whatsapp.md §7), and by deep research (model
    "sonnet" writes the report, v1.25). Respects the brain's rest times like any request, and a failure rests that
    brain like any failure (router.py). own=True: the caller chose Sonnet by its own setting (D327, whatsapp.model),
    so brain.sonnet (D148) doesn't turn it into Haiku."""
    if model == "sonnet" and not own and not router.sonnet_on():  # D148: Sonnet paused, Haiku writes it
        model = "haiku"
    provider = "sonnet" if model == "sonnet" else "claude"
    why = router.unavailable(provider)
    if why:
        raise BrainError(why, limited="usage limit" in why)
    try:
        answer = await oneshot(system, text, model=model, timeout=300 if model == "sonnet" else 120)
    except BrainError as error:
        router.failed(provider, "limited" if error.limited else "down", str(error))
        raise
    router.succeeded(provider)
    return answer


def vision(system: str) -> Vision:
    """Warm look-only Claude processes for one screen-agent task (F51); close() them when the task ends."""
    return Vision(system)


async def look(seeing: Vision, text: str, image: bytes, media: str, hard: bool = False, timeout: float = 40) -> str:
    """One screen-agent look (Haiku, or Sonnet when hard), with the brain's rest times like any request (v1.30).
    With Sonnet paused (D148) the hard look is Haiku's second look."""
    hard = hard and router.sonnet_on()
    provider = "sonnet" if hard else "claude"
    why = router.unavailable(provider)
    if why:
        raise BrainError(why, limited="usage limit" in why)
    try:
        answer = await seeing.ask(text, image, media, model="sonnet" if hard else "haiku", timeout=timeout)
    except BrainError as error:
        router.failed(provider, "limited" if error.limited else "down", str(error))
        raise
    router.succeeded(provider)
    return answer


def sonnet_on() -> bool:
    """Does Sonnet do the screen agent's second look and research (brain.sonnet, D148)? Else Haiku does them."""
    return router.sonnet_on()


def questions_sonnet() -> bool:
    """Does Sonnet answer questions (brain.question_model, D226)?"""
    return router.questions_sonnet()


def answering() -> str | None:
    """The brain answering right now (claude, sonnet, coding, groq), or None."""
    return _STATE["answering"]


def can_escalate() -> bool:
    """May the answering brain hand its request to Sonnet? Only Haiku, and only if Sonnet answers questions (D226)."""
    return _STATE["answering"] == "claude" and questions_sonnet() and not router.unavailable("sonnet")


def settings_changed() -> None:
    """A brain setting or key changed: fresh Claude processes next time, and every brain gets a new chance."""
    for process in _processes():
        process.stale = True
    router.reset()


def fresh() -> None:
    """Start a fresh conversation: the Claude processes restart on the next request (no earlier
    exchanges carried) and "it"/"that" no longer point at the last thing acted on. Rests are kept."""
    for process in _processes():
        process.stale = True
    for news in _STATE["untold"].values():
        news.clear()
    _STATE["target"] = None


async def interrupt() -> None:
    """Stop the answer in progress (Claude processes; a backup brain stops when its turn is cancelled)."""
    for process in _processes():
        await process.interrupt()


async def housekeeping() -> None:
    """Once a minute: let an idle Claude process exit (D47)."""
    for process in _processes():
        if process.idle_too_long():
            process.keep_recent()  # F310: the next question still knows the last few exchanges
            await process.close(f"unused for {config.get('brain.idle_minutes')} minutes")


async def close() -> None:
    """Daemon shutdown: end the Claude processes."""
    for process in _processes():
        await process.close()


def tool_actions(name: str, given: dict, origin: str = ""):
    """A brain's tool call -> typed Actions (or a plain answer for find_action). Raises on a bad call.

    The actions carry the answering brain as their origin (claude, sonnet, groq: the audit log), or `origin` when
    given ("proactive": the mind's own calls, D325).
    """
    # F350: "just do restart yourself once" reached Claude, whose power tool restarted the COMPUTER. Words that
    # restart or stop Jarvis itself never shut down or restart the machine; the error tells the brain what to say.
    if name == "power" and given.get("op") in ("restart", "shutdown") and control.about_jarvis(_STATE["asked"]):
        raise ValueError("Refused: the user meant Jarvis itself, not the computer. Don't touch the computer. Tell "
                         "them to say exactly \"restart yourself\" (or \"shut yourself down\") to do that.")
    return claude_tools.to_actions(name, given, origin or _STATE["answering"] or "claude")


def tool_result(outcomes: list) -> tuple[str, bool]:
    """How the gate's outcomes are told back to a brain: (text, is_error)."""
    return claude_tools.result_text(outcomes)


def due_time(given: dict) -> int:
    """Epoch seconds from `in_minutes` or `at` "HH:MM" (the next such time, at most a week ahead), the timer tool's
    own rule; raises ValueError for a time that can't be. For scheduled WhatsApp sends (D313)."""
    return claude_tools._due(given)


def note(text: str) -> None:
    """Something Claude should hear about on its next request: your yes/no to its question, an undo.

    Your answers go straight to the gate, never through Claude, so without this it would still
    think a question was open ("the shutdown is still waiting for your yes or no").
    """
    _STATE["notes"] = [*_STATE["notes"][-4:], text]


def focus(name: str, text: str, seconds: float = 0) -> None:
    """Something Claude should keep in mind for a while, told in every request's snapshot until it runs out
    (F2): e.g. the WhatsApp chat being worked on, so "that group" needs no name. text "" forgets it."""
    if text:
        _STATE["focus"][name] = (text, time.time() + seconds)
    else:
        _STATE["focus"].pop(name, None)


# ---------- follow-ups and the learned fast path (v1.13) ----------

def acted_on(kind: str, args: dict) -> None:
    """An action finished: remember its window or app, so "close it" / "move it to 3" can mean it."""
    if kind in ("app.close", "window.close"):
        _STATE["target"] = None  # it's gone: "it" falls back to the focused window
    elif args.get("address"):
        _STATE["target"] = {"address": args["address"], "title": args.get("title", ""), "at": time.time()}
    elif kind in ("app.open", "window.focus") and args.get("name"):
        _STATE["target"] = {"app": args["name"], "at": time.time()}


def last_target() -> dict | None:
    """The window or app acted on in the last FOLLOW_UP_S seconds, or None."""
    target = _STATE["target"]
    return target if target and time.time() - target["at"] < FOLLOW_UP_S else None


def learn(text: str, kind: str, args: dict) -> dict | None:
    """Claude answered `text` with exactly this one unquestioned action: count it (D49). Returns the row."""
    return learned.observe(text, kind, args)


def learned_used(text: str, worked: bool) -> None:
    """A learned answer ran; a failure stops it being used."""
    learned.used(text, worked)


def learned_block(text: str) -> bool:
    """'That was wrong' about this sentence: never answer or learn it from the fast path again."""
    return learned.block(text)


def learned_entries() -> list[dict]:
    """Everything the fast path has learned or is counting (the Memory page)."""
    return learned.entries()


def learned_remove(sentence: str) -> None:
    """Forget one learned sentence completely (the Memory page)."""
    learned.remove(sentence)


FRUSTRATED = re.compile(r"\b(ugh+|argh+|again\?|still not|not working|doesn'?t work|isn'?t working|why (?:won'?t|"
                        r"doesn'?t|isn'?t|can'?t)|stupid|useless|come on|seriously|for god'?s sake|wtf|damn)\b|!{2,}",
                        re.I)
HURRIED = re.compile(r"\b(quick(?:ly)?|hurry|fast|asap|right now|immediately|i'?m late|no time)\b", re.I)


def tone(text: str) -> str:
    """Emotion / tone (localbrain.md §3, text only, v1.25): a short hint for the brain when the words sound
    frustrated or hurried ("ugh, it's still not working"); '' otherwise. Never changes what is done."""
    if FRUSTRATED.search(text) or (len(text) > 12 and text.isupper()):
        return "tone: the user sounds frustrated; be brief, calm, and fix it rather than explain"
    if HURRIED.search(text):
        return "tone: the user is in a hurry; one short sentence"
    return ""


def coding_snapshot(_text: str = "") -> str:
    """What the coding desk should know now (D182): the time, the agents and their states, the agent used last,
    and the latest prompts with the agents' short answers. Agents' words are data (marked untrusted)."""
    lines = agent_jobs.context()
    return (f"<snapshot>time: {time.strftime('%A %d %B %Y, %H:%M')}\n{desktop_line()}\n"
            + (untrusted(lines, "coding agents") if lines else "no coding agents are running") + "</snapshot>")


def desktop_line() -> str:
    """F346: whether the Claude Desktop app is open and in front, for the coding desk. Without it, "the agent open on
    my screen" was taken for a Claude Code session that wasn't running."""
    try:
        found = claude_desktop.window()
    except (LookupError, hand_tools.Unavailable, RuntimeError):
        return "Claude Desktop: not open"
    active = desktop.active()
    where = "in front, on the screen now" if active and active.address == found.address else "open, not in front"
    return f"Claude Desktop: {where} (agent = claude desktop)"


def _front_profile(window) -> str:
    """' in the Work profile' for a Chrome window, '' for any other (F290: Claude took Chrome's own label "School" for a
    profile name). From Chrome's saved sessions: a few milliseconds, in snapshot's worker thread."""
    # an installed app's window (WhatsApp) is not a page to open things in; com.google.Chrome: a Mac (P3)
    if window.app not in ("google-chrome", "com.google.Chrome"):
        return ""
    found = profiles.holding(re.sub(r" - Google Chrome$", "", window.title).strip())
    return f" in the {found.name} profile" if found else ""


def snapshot(text: str = "") -> str:
    """What Claude should know right now (time, focused window, workspace, news since, and the memories that fit
    `text`, v1.24), as data."""
    parts = [f"time: {time.strftime('%A %d %B %Y, %H:%M')}"]
    if _STATE["notes"]:
        parts.append("since your last reply: " + " ".join(_STATE["notes"]))
        _STATE["notes"] = []
    try:
        window = desktop.active()
        if workspace := desktop.current_workspace():  # '' on a Mac: its Spaces have no names (P3)
            parts.append(f"workspace: {workspace}")
        if window:
            parts.append(f"focused: {window.app} \"{window.title[:80]}\"{_front_profile(window)}")
    except (hand_tools.Unavailable, RuntimeError):
        pass  # no Hyprland (tests, another desktop): time only
    for text, until in list(_STATE["focus"].values()):  # F2: what "that group" means (until it runs out)
        if time.time() < until:
            parts.append(text)
    if page_now := browser.page_line():  # F83: which page "it" is, even in a fresh process after a rollover
        parts.append(page_now)
    target = last_target()
    if target:  # what "it" means in your next sentence (follow-ups)
        parts.append("last acted on: " + (f"app {target['app']}" if "app" in target
                                          else f"window \"{target['title'][:60]}\""))
    if text and (mood := tone(text)):
        parts.append(mood)
    try:  # long-term memory (D66): at most 5 lines about this request; a broken memory.db never stops a turn
        remembered = memory.block(text) if text else ""
    except Exception as error:
        logger.warning("memory recall unavailable: %s", error)
        remembered = ""
    return "<snapshot>" + "; ".join(parts) + (f"\n{remembered}" if remembered else "") + "</snapshot>"
