"""T1a local classifier: a reworded or misheard simple command -> typed actions in ~0.4 s, without the cloud.

    actions = await classifier.classify("could you turn it up a bit")  -> [Action("volume.set", {"level": "+10"})]
    actions = await classifier.classify("how do I take a screenshot on a Mac?")  -> None (a question: Claude)

It runs only when the exact rules (T0) and the learned fast path found nothing, and only while the
local model is loaded in LM Studio (Jarvis never loads it, v1.15). The model fills in Claude's own
grouped tools (brain/claude/tools.py) — a small, simple subset of them — as JSON; each call is then
checked by the SAME code that checks Claude's calls (exact app names, real windows, valid times).
Anything unclear, a question, a conversation, or a call that fails that check -> None, and the
request goes on to the model brains. It never guesses, and every action still passes the gate.

Kayra's lessons kept (localbrain.md §2): contrastive examples come last, thinking is off, the output
is limited to an allow-list, and a slow answer is abandoned instead of waited for. Measured on
gemma-4-e4b (v1.15): LM Studio does NOT reuse a cached prompt for this model, so every token of the
prompt costs time on every request — hence one-line tool signatures and compact examples (~2.3 k ->
~0.9 k tokens), and NO JSON-schema constraint: with one, gemma reasons before answering despite
"reasoning_effort: none" (2.6-5 s instead of under 1 s). The reply is checked in code instead.
"""

import json
import re
import time

from jarvis.actions.registry import Action
from jarvis.brain import chat_api
from jarvis.brain.claude import tools as claude_tools
from jarvis.core import log
from jarvis.hands import tools as hand_tools

logger = log.get("brain")
TIMEOUT_S = 2.5  # longer than this and Claude would have been as quick: give up, go on
MAX_CALLS = 3  # "open Spotify and set a timer for 25 minutes" = 2; more is not a simple command
# the simple tools the classifier may use, and which of their ops (None = all ops)
ALLOWED = {"apps": None, "window": None, "workspace": None, "media": None, "sound": None, "display": None,
           "connectivity": None, "power": None, "timer": None, "computer_info": None, "jarvis_voice": None,
           "keyboard": {"keys"}, "screen": {"describe", "read", "screenshot"}}
# "minimize everything" must not become "minimize this window": a request about ALL windows is refused
# unless the call itself covers all of them (there is no tool for every window of every app)
EVERY = re.compile(r"\b(?:all|every|everything|everybody)\b")
# the screen tool only when the request is about the screen ("show me the desktop" is not a screenshot)
SCREEN_WORDS = re.compile(r"\b(?:screen|screenshot|shot|picture|capture|see|look|looking|read)\b")
UNUSED_ARGS = {"keyboard": {"text"}, "screen": {"text", "ordinal"}}  # only the excluded ops use these

RULES = """Turn ONE spoken request to a laptop voice assistant into tool calls. Reply with JSON only:
{"calls":[{"tool":"<name>","args":{...}}]} - at most 3 calls, in order.
Call a tool ONLY when the request clearly asks to DO exactly that on this computer. Otherwise reply
{"calls":[]}: questions, explanations, opinions, chat, writing, web searches, websites or web addresses
(they are not apps), anything vague, or a request that only mentions a command word.
If no tool does EXACTLY what was asked, reply {"calls":[]}. Never use a nearby tool instead: there is no
snapping or tiling, no showing the desktop, and no playing a chosen song or genre.
Words may be misheard ("a switch to work space 4" = workspace 4). Use the app name the user said; never
invent one. "this"/"it" = the focused window: leave out "app".
Tools (? = optional):
"""
EXAMPLES = [  # (what was said, the calls) — contrastive pairs last (Kayra: recency matters)
    ("could you turn it up a bit", [("sound", {"device": "speaker", "level": "+10"})]),
    ("a switch to work space 4", [("workspace", {"number": "4"})]),
    ("make the screen a little brighter", [("display", {"op": "brightness", "level": "+10"})]),
    ("pause the song please", [("media", {"op": "pause"})]),
    ("skip this track", [("media", {"op": "next"})]),
    ("kill the wifi", [("connectivity", {"what": "wifi", "on": False})]),
    ("bluetooth on please", [("connectivity", {"what": "bluetooth", "on": True})]),
    ("how's my battery doing", [("computer_info", {"topic": "battery"})]),
    ("is my ram full", [("computer_info", {"topic": "memory"})]),
    ("throw this window onto desktop three", [("window", {"op": "move_to_workspace", "workspace": "3"})]),
    ("make this full screen", [("window", {"op": "fullscreen"})]),
    ("bring up spotify", [("apps", {"op": "open", "name": "spotify"})]),
    ("get rid of chrome", [("apps", {"op": "close", "name": "chrome"})]),
    ("open a new tab", [("keyboard", {"op": "keys", "keys": "ctrl+t"})]),
    ("reload this page", [("keyboard", {"op": "keys", "keys": "f5"})]),
    ("remind me to call mom in ten minutes", [("timer", {"op": "set", "in_minutes": 10, "text": "call mom"})]),
    ("quiet mode on", [("display", {"op": "do_not_disturb", "on": True})]),
    ("open spotify and set a timer for twenty five minutes",
     [("apps", {"op": "open", "name": "spotify"}), ("timer", {"op": "set", "in_minutes": 25, "text": ""})]),
    ("mute the sound and lock the computer",
     [("sound", {"device": "speaker", "mute": True}), ("power", {"op": "lock"})]),
    ("what's the weather right now", []),
    ("who was akbar", []),
    ("write me an email to my boss about the delay", []),
    ("search the web for the latest iphone price", []),
    ("what's the best way to close a business deal", []),
    ("how do i take a screenshot on a mac", []),
    ("take a screenshot", [("screen", {"op": "screenshot", "what": "screen"})]),
    ("tell me about the play hamlet", []),
    ("open youtube.com", []),
    ("hide all my windows", []),
    ("tile this window to the right half", []),
    ("put on some rock music", []),
    ("resume the music", [("media", {"op": "play"})]),
    ("play the next song", [("media", {"op": "next"})]),
    ("explain how to minimize latency in a web app", []),
    ("minimize this", [("window", {"op": "minimize"})]),
    ("can you open up about how you work", []),
]


def signature(tool: dict) -> str:
    """One tool as a short line: sound(device:speaker|microphone, level?, mute?:bool)."""
    ops = ALLOWED[tool["name"]]
    parts = []
    for name, spec in tool["inputSchema"]["properties"].items():
        if name in UNUSED_ARGS.get(tool["name"], ()):
            continue
        values = [v for v in spec.get("enum", []) if name != "op" or ops is None or v in ops]
        kind = "|".join(values) if values else {"boolean": "bool", "number": "number"}.get(spec.get("type"), "")
        optional = "" if name in tool["inputSchema"]["required"] else "?"
        parts.append(f"{name}{optional}" + (f":{kind}" if kind else ""))
    return f"{tool['name']}({', '.join(parts)})"


def _calls(calls: list) -> str:
    """Example calls as compact JSON (fewer tokens than the spaced form)."""
    return json.dumps({"calls": [{"tool": n, "args": a} for n, a in calls]}, separators=(",", ":"))


def messages(text: str) -> list[dict]:
    """The request as chat messages: the same fixed instructions every time, then `text`."""
    tools = "\n".join(signature(t) for t in claude_tools.TOOLS if t["name"] in ALLOWED)
    examples = "\n".join(f"{said} => {_calls(calls)}" for said, calls in EXAMPLES)
    return [{"role": "system", "content": f"{RULES}{tools}\nExamples:\n{examples}"},
            {"role": "user", "content": text}]


def parse(reply: str) -> list:
    """The "calls" list from the model's reply (it may wrap the JSON in a code fence). ValueError if none."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON in the reply")
    calls = json.loads(reply[start:end + 1]).get("calls")
    if not isinstance(calls, list) or not all(isinstance(c, dict) for c in calls):
        raise ValueError("no calls list in the reply")
    return calls


def to_actions(calls: list, text: str = "") -> list[Action] | None:
    """The model's calls -> Actions through Claude's own checks; None if any call is not allowed or invalid.

    text: what was said, to catch a call narrower than the request ("minimize everything" -> one window).
    """
    actions: list[Action] = []
    for call in calls[:MAX_CALLS]:
        name, args = call.get("tool"), call.get("args") or {}
        if name == "window" and EVERY.search(text.lower()) and not args.get("all"):
            return None
        if name == "screen" and text and not SCREEN_WORDS.search(text.lower()):
            return None
        ops = ALLOWED.get(name, set())
        if name not in ALLOWED or (ops is not None and args.get("op") not in ops):
            return None
        found = claude_tools.to_actions(name, args, origin="classifier")  # raises on a bad call
        if isinstance(found, str):
            return None
        actions += found
    return actions or None


async def classify(text: str) -> list[Action] | None:
    """The actions for a simple command, or None (not one, unsure, or the local model isn't loaded).

    Never raises: any failure means "not a simple command", and the request goes to the brains.
    """
    if not await chat_api.local_loaded():
        return None
    started = time.perf_counter()
    try:
        actions = to_actions(parse(await chat_api.complete(messages(text), TIMEOUT_S)), text)
    except (chat_api.ProviderError, hand_tools.Unavailable, ValueError, LookupError, KeyError, TypeError,
            AttributeError) as error:  # e.g. Hyprland unreachable while finding "this window": not used
        logger.info("classifier: %r -> not used (%s)", text, error)
        return None
    logger.info("classifier: %r -> %s in %.0f ms", text, [a.kind for a in actions or []],
                (time.perf_counter() - started) * 1000)
    return actions
