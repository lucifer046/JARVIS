"""Dictation mode (D67): what you say is typed where your cursor is, instead of being a command.

    "start dictation"  -> every push-to-talk turn is typed into the focused app (formatted)
    "stop dictation"   -> back to commands ("stop", "cancel" and "stop everything" also end it)

Each piece of text is an `input.type` Action, so it passes the safety gate like everything else
(at safety level "ask" every piece asks first). Typed text (web chat, ctl ask) is never dictated:
only your voice is. Formatting is done here, not by the speech engine, so it is the same with the
cloud and the local engine: spoken punctuation becomes marks ("comma" -> ","), and the first word of
a sentence gets a capital letter.
"""

import re

from jarvis.actions.registry import Action
from jarvis.brain import orchestrator

# spoken words -> the mark they mean (longest first, so "new paragraph" wins over "new line")
MARKS = {"new paragraph": "\n\n", "new line": "\n", "full stop": ".", "question mark": "?",
         "exclamation mark": "!", "exclamation point": "!", "comma": ",", "colon": ":", "semicolon": ";"}
_MARKS = re.compile(r"\s*\b(" + "|".join(MARKS) + r")\b[ \t]*", re.I)
ENDS = (".", "?", "!", "\n")  # after these, the next word starts a new sentence
STOPS = {"dictation_off", "cancel", "panic"}  # control words that still work while dictating


def format_text(text: str, sentence_start: bool) -> str:
    """Spoken punctuation -> marks, capitals at sentence starts, and a space after (none after a new line)."""
    text = _MARKS.sub(lambda m: MARKS[m.group(1).lower()] + ("" if MARKS[m.group(1).lower()].endswith("\n")
                                                              else " "), text.strip()).strip(" ")
    text = re.sub(r"([.?!]\s+|\n)(\w)", lambda m: m.group(1) + m.group(2).upper(), text)  # "done. next" -> "Next"
    if sentence_start and text[:1].isalpha():
        text = text[0].upper() + text[1:]
    return text if text.endswith("\n") or not text else text + " "


async def switch(conv, on: bool, origin: str) -> None:
    """Turn dictation on or off, tell every UI (the dictation marker) and say so."""
    conv.dictating, conv.dictation_start = on, True
    conv.bus.publish("setting", key="dictating", value=on, origin=origin)
    await conv.speak("Dictation on. What you say is typed where your cursor is. Say stop dictation to finish."
                     if on else "Dictation off.")


async def dictate(conv, text: str, origin: str) -> None:
    """One spoken piece while dictating: a stop word ends dictation; anything else is typed."""
    decision = orchestrator.decide(text)
    conv.mark("decided", text=text, tier="dictation", action="input.type")
    if decision.tier == "control" and decision.action in STOPS:
        await switch(conv, False, origin)
        if decision.action == "panic":
            await conv.control("panic", origin)
        return
    typed = format_text(text, conv.dictation_start)
    if not typed:
        return
    conv.state.update(turn="working")
    outcome = await conv.gate.submit(Action("input.type", {"text": typed}, origin))
    if outcome.status == "done":
        conv.dictation_start = typed.rstrip(" ").endswith(ENDS)
    else:  # asked (safety level "ask"), refused or failed: say it
        await conv.report(outcome)
