"""T0 control words: the few phrases that control Jarvis itself.

They are matched exactly (after tidying the text), answered in well under 1 ms, and never sent to
any model (Kayra rule: control words never reach the classifier). Only whole requests match:
"stop" is a control word, "stop the music" is not (that is a media command, v1.10). "yes"/"no" only
mean something while a question is open; otherwise they get a short "nothing to answer" reply.
"""

import re

# hands-free on/off in every usual form, with or without "mode" (owner, 2026-11-17: "turn on hands-free mode"
# fell through to the brain): "turn on / switch on / enable / activate / start hands free (mode)", "hands free
# (mode) on", "turn hands free (mode) on", and the same with off / disable / deactivate / stop / exit / end.
_HF = ("hands free", "hands free mode", "the hands free", "the hands free mode",
       # F15 (11-19 17:18, 11-20 21:13): how the cloud heard "hands free (mode)"
       "hands pre", "hands pre mode", "handspring", "handspring mode", "hand free", "hand free mode",
       "hands to remove", "hands three", "hands three mode", "hansfree", "hands free more")
_HF_ON = [f"{verb} {hf}" for verb in ("turn on", "switch on", "switch to", "enable", "activate", "start", "go",
                                      "go to", "use") for hf in _HF] + [f"{hf} on" for hf in _HF] \
    + [f"turn {hf} on" for hf in _HF] + [f"switch {hf} on" for hf in _HF] + list(_HF)
_HF_OFF = [f"{verb} {hf}" for verb in ("turn off", "switch off", "disable", "deactivate", "stop", "exit", "end",
                                       "close", "leave") for hf in _HF] + [f"{hf} off" for hf in _HF] \
    + [f"turn {hf} off" for hf in _HF] + [f"switch {hf} off" for hf in _HF]

# action -> the phrases that mean it. Add phrases here; keep them short and unambiguous.
PHRASES = {
    "cancel": ["stop", "cancel", "cancel that", "never mind", "nevermind", "forget it", "shut up", "be quiet",
               "quiet", "enough", "stop talking", "stop it", "hold on", "wait"],
    "repeat": ["repeat", "repeat that", "say that again", "say again", "come again", "what did you say", "pardon"],
    "mute_voice": ["text only", "silent mode", "mute your voice", "don't speak", "stop speaking out loud"],
    "unmute_voice": ["voice on", "speak again", "unmute your voice", "talk to me", "you can speak"],
    "hands_free": _HF_ON,
    "hands_free_off": [*_HF_OFF, "push to talk", "switch to push to talk", "push to talk mode", "stop listening"],
    # answers to a yes/no question (Kayra V21: "yes yes", "yes go ahead", "okay sure do it" all count as yes)
    "yes": ["yes", "okay", "ok", "yeah", "yep", "yup", "sure", "yes please", "yes go ahead", "go ahead", "do it",
            "yes do it", "okay do it", "ok do it", "sure do it", "yes yes", "confirm", "confirmed", "affirmative"],
    "no": ["no", "nope", "don't", "do not", "no thanks", "no don't", "no don't do that", "don't do that"],
    "undo": ["undo", "undo that", "undo it", "put it back", "revert that", "change it back"],
    # the WhatsApp kill switch (whatsapp.md §8): stop the check and every countdown, auto groups back to draft
    "whatsapp_off": ["stop whatsapp", "whatsapp off", "turn off whatsapp", "stop whatsapp replies",
                     "stop replying on whatsapp", "stop replying in whatsapp", "whatsapp stop"],
    # F32 (11-20 22:52): "skip checking whatsapp" went to Claude, which said "Skipped" while the check went on
    "stop_check": [f"{verb} {what}" for verb in ("skip", "stop", "cancel", "end", "never mind", "forget")
                   for what in ("the check", "checking", "checking whatsapp", "the whatsapp check", "whatsapp check",
                                "checking my whatsapp", "the checking")] + ["don't check", "dont check",
                                                                            "don't check whatsapp"],
    "panic": ["stop everything", "emergency stop", "abort everything", "stop all"],
    "safety_ask": ["set safety to ask", "safety ask", "safety level ask", "ask mode", "ask before everything"],
    "safety_task": ["set safety to task", "safety task", "safety level task", "task mode", "normal safety"],
    "safety_free": ["set safety to free", "safety free", "safety level free", "free mode"],
    # presence and Jarvis itself (v1.11). "go to sleep" is Jarvis; the computer needs "put the computer to sleep"
    "standby": ["standby", "stand by", "go to standby", "go to sleep", "take a break", "sleep mode", "go quiet"],
    "wake": ["wake up", "i'm back", "im back", "you can talk again", "come back", "end standby"],
    "ping": ["are you there", "you there", "can you hear me", "hello", "hi", "hey"],
    "capabilities": ["what can you do", "help", "what can i say", "what can i ask you", "what are your commands"],
    "status": ["status", "what's your status", "what mode are you in", "what's the safety level",
               "what is the safety level", "which safety level", "what safety level"],
    # learning and conversation (v1.13)
    "why": ["why", "why did you do that", "why did you do it", "why did you say that", "why that",
            "what did you just do", "explain that", "explain yourself", "how did you decide that"],
    "wrong": ["that was wrong", "that's wrong", "thats wrong", "wrong", "that's not what i meant",
              "that is not what i meant", "not what i meant", "you got that wrong", "that was a mistake"],
    "dictation_on": ["start dictation", "dictation mode", "take dictation", "begin dictation", "start dictating",
                     "dictate", "dictation on"],
    "dictation_off": ["stop dictation", "end dictation", "dictation off", "stop dictating", "exit dictation"],
    "restart": ["restart yourself", "update yourself", "restart jarvis", "apply the update", "reload yourself",
                "use the new code"],  # F88: new code on disk is used only after a restart
    "quit": ["shut yourself down", "turn yourself off", "shut down yourself", "power yourself off", "go offline",
             "quit yourself"],
}
_LOOKUP = {phrase: action for action, phrases in PHRASES.items() for phrase in phrases}
_FILLER = re.compile(r"^(?:(?:hey|ok|okay)\s+)?(?:jarvis\s+)?(?:please\s+)?|\s+(?:please|jarvis|now)$")


def normalise(text: str) -> str:
    """Lowercase, no punctuation, single spaces; drop "hey jarvis" / "please" / "now" around the words."""
    text = re.sub(r"[^\w\s']", " ", text.lower().replace("-", " "))
    text = re.sub(r"\s+", " ", text).strip()
    previous = None
    while previous != text:  # "jarvis stop please" -> "stop"
        previous, text = text, _FILLER.sub("", text).strip()
    return text


_CORRECTION = re.compile(r"^(?:no\s+)?(?:i\s+said|i\s+meant)\s+(.+)$")  # "no, I said Rekha" (stt.md L4)


def match(text: str) -> str | None:
    """The control action for this request ("cancel", "repeat" …), or None if it isn't a control word."""
    return _LOOKUP.get(normalise(text)) or ("correct" if correction(text) else None)


def correction(text: str) -> str:
    """For "no, I said Rekha Verma" -> "Rekha Verma" (original capitals kept); '' if it isn't one."""
    tidy = re.sub(r"[^\w\s'.-]", " ", text).strip()
    found = _CORRECTION.match(tidy.lower())
    return tidy[found.start(1):].strip(" .") if found else ""
