"""The brain's front door: every request (spoken or typed) comes here, and this decides who answers.

This is the ONLY brain file the rest of Jarvis imports (AGENTS.md §3). Each brain is connected here,
tried fastest first:
  T0  fastpath/     control words (v1.7), exact desktop rules (v1.10), learned (v1.13)    < 1 ms
  T1  local/        LM Studio classifier (v1.15): reworded simple commands -> actions      ~0.4 s
  T2  claude/       Haiku agent with tools (v1.12)                                         1-4 s
  T3  claude/       Sonnet, a separate process for hard requests (v1.14)                    several s
      chat_api.py   the backup brains when Claude can't answer: Groq, then the local model (v1.14)
Which model brain answers, and who is resting after a failure, is decided by router.py.

The conversation uses: decide() for every request, then classify() when decide() found no rule;
speculate() with each live partial transcript (D50); warm() at key-down; think() for a model turn;
interrupt() on "stop" / barge-in; tool_actions() + tool_result() when a brain calls a tool;
acted_on() after every action (for follow-ups like "close it"); learn() / learned_*() for the
learned fast path (D49).
"""

import asyncio
import contextlib
import re
import time
from dataclasses import dataclass, field

from jarvis.actions import browser, memory, routines
from jarvis.actions.registry import Action
from jarvis.brain import router
from jarvis.brain.chat_api import ChatAgent, ProviderError
from jarvis.brain.claude import tools as claude_tools
from jarvis.brain.claude.agent import FULL_MARK, BrainError, Claude, Vision, oneshot
from jarvis.brain.fastpath import control, hinglish, learned, rules
from jarvis.brain.local import classifier
from jarvis.core import config, log
from jarvis.hands import hyprland
from jarvis.hands import tools as hand_tools

logger = log.get("brain")
ESCALATE = claude_tools.ESCALATE  # Haiku's "hand this to Sonnet" tool (services/brain_turn.py handles it)
untrusted = claude_tools.untrusted  # wrap outside text as data for a model (a fake closing tag is disarmed)
SCREEN_TOOL = claude_tools.SCREEN  # the screen tool: op agent is the conversation's (services/screen_agent.py)
WHATSAPP = claude_tools.WHATSAPP  # the WhatsApp tool (services/whatsapp.py handles it; sends go through the gate)
__all__ = ["BrainError", "FULL_MARK"]  # used by the conversation through this file only


@dataclass
class Decision:
    """Who answers a request, and with what."""
    tier: str  # "control" | "rule" | "learned" (T0) | "classifier" (T1a) | "agent" (a model brain) | "placeholder"
    action: str  # control: cancel, yes … ; rule/learned: an action kind or "say"; agent: "sonnet" when hard
    text: str  # the request as heard or typed
    arg: str = ""  # extra detail for some control words: the corrected name for "correct"
    args: dict = field(default_factory=dict)  # rule: the action's arguments ("say": {"text": reply})
    actions: list = field(default_factory=list)  # classifier: the typed Actions it found (1-3); rule: the parts
    # of a request with several commands ("workspace 5 pe jao aur WhatsApp kholo"), run in order (D132)
    speculative: bool = False  # classifier: the answer was ready from the live partial transcript (D50)


# the brains (made on first use), news for them, the last thing acted on, and who is answering now
_STATE: dict = {"claude": None, "sonnet": None, "groq": None, "local": None, "notes": [], "target": None,
                "answering": None, "focus": {},  # focus: name -> (text, until), see focus()
                "partial": "", "guessing": None, "guess": None}  # speculation (D50): latest partial, its task, result
SETTLE_S = 0.25  # a partial unchanged this long is worth classifying early (D50)
FOLLOW_UP_S = 120  # "close it" means the last window/app Jarvis acted on, for this long after the action
# T3 triggers you can say (brain.md §1); Haiku's escalate tool is the other way in
HARD = re.compile(r"\b(?:think (?:harder|hard|carefully|properly|it through)|step by step|solve (?:this|it|that|"
                  r"the|my|question|problem)|work (?:it|this|that) out|prove (?:that|it|this)|derive)\b")
# a hard request about what you are looking at: Sonnet may need a picture of the window
SCREEN = re.compile(r"\b(?:screen|this (?:question|assignment|problem|exercise|page|window|code|error|diagram)|"
                    r"assignment|on my (?:screen|page|window))\b")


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
    hard = is_hard(text)  # the local classifier (T1a) is asked next, by classify(): it needs a network call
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
        part = rules.match(step, last_target())
        if not part or part[0] == "say":
            return Decision("rule", "say", text, args={"text": f"The {name} scene has a step I can't do now: {step}."})
        actions.append(Action(part[0], part[1]))
    return Decision("rule", actions[0].kind, text, args=actions[0].args, actions=actions if len(actions) > 1 else [])


# ---------- T1a: the local classifier ----------

def classifier_on() -> bool:
    """Is the local classifier switched on (brain.enabled and brain.classifier)?"""
    return bool(config.get("brain.enabled")) and bool(config.get("brain.classifier"))


async def classify(decision: Decision) -> Decision:
    """T1a: a request no rule knew, tried on the local classifier. Returns a "classifier" Decision with
    its actions, or `decision` unchanged (not a simple command, a hard request, or the model isn't loaded).

    If speculation (D50) already classified exactly these words from the live transcript, that result
    is used instead of asking again.
    """
    if (decision.tier not in ("agent", "placeholder") or decision.action == "sonnet" or not classifier_on()
            or learned.blocked(decision.text)):  # "that was wrong" about this sentence: not the classifier again
        return decision
    key, guess = control.normalise(decision.text), _STATE["guess"]
    speculative = guess is not None and guess[0] == key
    if speculative:
        actions = await asyncio.shield(guess[1])
    else:
        actions = await classifier.classify(decision.text)
    _STATE["guess"] = None
    if not actions:
        return decision
    return Decision("classifier", actions[0].kind, decision.text, actions=actions, speculative=speculative)


def speculate(partial: str) -> None:
    """A new live partial transcript (D50): classify it early once it stops changing for SETTLE_S.

    At most one guess runs at a time; the final text uses it only if the words are exactly the same.
    """
    _STATE["partial"] = partial
    if classifier_on() and (_STATE["guessing"] is None or _STATE["guessing"].done()):
        _STATE["guessing"] = asyncio.get_running_loop().create_task(_guess())


async def _guess() -> None:
    """Wait for the partial to settle, then classify it if no rule knows it (the result is kept in "guess")."""
    while True:
        text = _STATE["partial"]
        await asyncio.sleep(SETTLE_S)
        if _STATE["partial"] == text:
            break
    decision = decide(text)
    key = control.normalise(text)
    if decision.tier == "agent" and decision.action != "sonnet" and (not _STATE["guess"] or _STATE["guess"][0] != key):
        _STATE["guess"] = (key, asyncio.ensure_future(classifier.classify(text)))


def forget_guess() -> None:
    """A new turn begins (key-down): drop the last turn's speculation."""
    _STATE["partial"], _STATE["guess"] = "", None
    if _STATE["guessing"] is not None:
        _STATE["guessing"].cancel()
        _STATE["guessing"] = None


def is_hard(text: str) -> bool:
    """Does the request ask for harder thinking (T3, Sonnet)?"""
    return bool(HARD.search(control.normalise(text)))


def wants_screen(text: str) -> bool:
    """Is this a hard request about what is on the screen (Sonnet may need a picture)?"""
    return is_hard(text) and bool(SCREEN.search(control.normalise(text)))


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
        _STATE[name] = Claude(hard=name == "sonnet") if name in ("claude", "sonnet") else ChatAgent(name)
    return _STATE[name]


def _processes() -> list[Claude]:
    """The Claude processes that exist (Haiku and Sonnet)."""
    return [_STATE[n] for n in ("claude", "sonnet") if _STATE[n] is not None]


async def warm() -> None:
    """Key-down (D47): start the Haiku process while you are still talking. Errors wait for the turn."""
    forget_guess()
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
    for provider in [only] if only else router.chain(hard):
        why = router.unavailable(provider)
        if why:
            reasons.append(why)
            limited = limited and "usage limit" in why
            continue
        started = False
        _STATE["answering"] = provider
        try:
            yield ("provider", provider)
            async with contextlib.aclosing(_ask(provider, text, run_tool, picture)) as events:  # F30: see _ask
                async for kind, value in events:
                    started = started or kind in ("text", "tool")
                    yield (kind, value)
            router.succeeded(provider)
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
    # F92: hyprctl twice and a memory search: in a worker thread, never on the event loop
    snap = await asyncio.get_running_loop().run_in_executor(None, snapshot, text)
    if provider in ("claude", "sonnet"):
        carry = ""
        if provider == "sonnet" and _STATE["claude"] is not None and _STATE["claude"].recent:
            carry = "Earlier in this conversation (with the quicker model):\n" + "\n".join(
                f"User: {you}\nAssistant: {me}" for you, me in _STATE["claude"].recent) + "\n\n"
        events = brain.ask(text, snap, picture if provider == "sonnet" else None, carry)
    else:
        events = brain.ask(text, snap, run_tool)
    # F30 (reproduced 2026-11-21): a turn cut off while its answer was being spoken left this generator paused
    # and still holding the Claude process's lock; 2 s later the interrupt fallback killed the process and the
    # next request started a new one (~5 s instead of ~1 s). Closing it releases the lock at once
    async with contextlib.aclosing(events):
        async for event in events:
            yield event


async def ask_once(system: str, text: str, model: str = "haiku") -> str:
    """One tool-less request to Claude (no conversation, no tools: it can only propose, never act).
    Used by the WhatsApp assistant to sort and summarise messages (whatsapp.md §7), and by deep research (model
    "sonnet" writes the report, v1.25). Respects the brain's rest times like any request, and a failure rests that
    brain like any failure (router.py)."""
    if model == "sonnet" and not router.sonnet_on():  # D148: Sonnet paused, Haiku writes it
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
    """Is Sonnet in use (brain.sonnet)? When paused, Haiku answers everything (D148)."""
    return router.sonnet_on()


def answering() -> str | None:
    """The brain answering right now (claude, sonnet, groq, local), or None."""
    return _STATE["answering"]


def can_escalate() -> bool:
    """May the answering brain hand its request to Sonnet? Only Haiku, and only if Sonnet can answer."""
    return _STATE["answering"] == "claude" and not router.unavailable("sonnet")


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
    _STATE["target"] = None


async def interrupt() -> None:
    """Stop the answer in progress (Claude processes; a backup brain stops when its turn is cancelled)."""
    for process in _processes():
        await process.interrupt()


async def housekeeping() -> None:
    """Once a minute: let an idle Claude process exit (D47)."""
    for process in _processes():
        if process.idle_too_long():
            await process.close(f"unused for {config.get('brain.idle_minutes')} minutes")


async def close() -> None:
    """Daemon shutdown: end the Claude processes and any guess still running."""
    forget_guess()
    for process in _processes():
        await process.close()


def tool_actions(name: str, given: dict):
    """A brain's tool call -> typed Actions (or a plain answer for find_action). Raises on a bad call.

    The actions carry the answering brain as their origin (claude, sonnet, groq, local: the audit log).
    """
    return claude_tools.to_actions(name, given, _STATE["answering"] or "claude")


def tool_result(outcomes: list) -> tuple[str, bool]:
    """How the gate's outcomes are told back to a brain: (text, is_error)."""
    return claude_tools.result_text(outcomes)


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


def snapshot(text: str = "") -> str:
    """What Claude should know right now (time, focused window, workspace, news since, and the memories that fit
    `text`, v1.24), as data."""
    parts = [f"time: {time.strftime('%A %d %B %Y, %H:%M')}"]
    if _STATE["notes"]:
        parts.append("since your last reply: " + " ".join(_STATE["notes"]))
        _STATE["notes"] = []
    try:
        window = hyprland.active()
        parts.append(f"workspace: {hyprland.current_workspace()}")
        if window:
            parts.append(f"focused: {window.app} \"{window.title[:80]}\"")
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
