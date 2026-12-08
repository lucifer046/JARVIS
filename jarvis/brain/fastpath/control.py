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
            "yes do it", "okay do it", "ok do it", "sure do it", "yes yes", "confirm", "confirmed", "affirmative",
            "just go ahead", "just do it", "yes just do it", "go ahead please"],  # F268: was asked about
    "no": ["no", "nope", "don't", "do not", "no thanks", "no don't", "no don't do that", "don't do that"],
    # F304 (12-04 13:13): two questions open at once ("the morning setup" and "a focus session?"), "no for both" was
    # heard right twice and still asked "was that a yes or a no?". These answer every open question
    "yes_all": [f"{yes} {to} {what}" for yes in ("yes", "yeah", "okay", "ok", "sure") for to in ("to", "for")
                for what in ("both", "all", "all of them", "both of them", "everything")]
               + ["both yes", "yes both", "yes all", "yes yes for both", "do both", "do all"],
    "no_all": [f"{no} {to} {what}" for no in ("no", "nope") for to in ("to", "for")
               for what in ("both", "all", "all of them", "both of them", "everything")]
              + ["both no", "no both", "no all", "no no", "neither", "none of them", "neither of them",
                 "no to any", "no for any"],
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
    # D218: the answer reader again (it also opens by itself for a full answer; the key is Settings -> Shortcuts)
    "reader": [f"{verb} {what}" for verb in ("open", "show", "show me", "bring back", "open up")
               for what in ("the answer", "the answer panel", "the answer reader", "the reader", "the panel",
                            "the full answer", "my last answer", "the last answer", "the answers", "answer panel")]
              + ["answer panel", "answer reader"],
    "safety_ask": ["set safety to ask", "safety ask", "safety level ask", "ask mode", "ask before everything"],
    "safety_task": ["set safety to task", "safety task", "safety level task", "task mode", "normal safety"],
    "safety_free": ["set safety to free", "safety free", "safety level free", "free mode"],
    # v1.26 plan dry-run: actions are only described ("would ask you first"), nothing changes until "dry run off"
    "dry_run_on": ["dry run on", "dry run mode", "start dry run", "turn on dry run", "preview mode",
                   "preview mode on", "just tell me what you would do"],
    "dry_run_off": ["dry run off", "stop dry run", "turn off dry run", "end dry run", "preview mode off",
                    "exit dry run"],
    # v1.27 hand gestures (Kayra rule: control words, never the classifier). Not "camera on / off": in a call
    # those mean your video (web.call)
    "gesture_on": ["turn on hand gestures", "hand gestures on", "gestures on", "turn on gestures",
                   "turn on gesture control", "gesture control on", "enable gestures", "start gesture control",
                   "enable hand gestures", "start hand gestures"],
    "gesture_off": ["turn off hand gestures", "hand gestures off", "gestures off", "turn off gestures",
                    "turn off gesture control", "gesture control off", "disable gestures", "stop gesture control",
                    "stop gestures", "stop hand gestures", "turn off the gesture camera", "gesture camera off"],
    # v1.28 phone access (D163): only said at the PC; a phone can't switch its own access off or on
    "phone_access_off": ["turn off phone access", "phone access off", "disable phone access", "stop phone access",
                         "switch off phone access"],
    "phone_access_on": ["turn on phone access", "phone access on", "enable phone access", "switch on phone access"],
    "phone_forget": ["forget my phone", "forget my phones", "unpair my phone", "remove my phone",
                     "forget all phones"],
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
_PATTERNS: dict[str, tuple[re.Pattern, re.Pattern, re.Pattern, str]] = {}  # name -> its compiled patterns


def names() -> str:
    """The words that mean the assistant in a request: "jarvis" always, and its own name (v1.42: "friday") too."""
    from jarvis.core import config  # here: config is only needed once a request is tidied

    own = re.escape(config.assistant_name().lower())
    return "jarvis" if own == "jarvis" else rf"(?:jarvis|{own})"


def _patterns() -> tuple[re.Pattern, re.Pattern, re.Pattern, str]:
    """(filler, self restart, self quit, the name words) for the current name, compiled once per name."""
    word = names()
    if word not in _PATTERNS:
        me = rf"(?:yourself|your self|{word})"
        _PATTERNS[word] = (
            # v1.42: "hi" and "hello" lead in too ("hi Friday, what's going on")
            re.compile(rf"^(?:(?:hey|hi|hello|ok|okay)\s+)?(?:{word}\s+)?(?:please\s+)?|\s+(?:please|{word}|now)$"),
            re.compile(rf"\b(?:restart|reboot|reload|relaunch) {me}\b"),
            re.compile(rf"\b(?:(?:shut ?down|turn off|power off|switch off|quit) {me}"
                       rf"|(?:shut|turn|power|switch) {me} (?:down|off))\b"),
            word)
    return _PATTERNS[word]


def normalise(text: str) -> str:
    """Lowercase, no punctuation, single spaces; drop "hey jarvis" (or the assistant's own name) / "please" / "now"
    around the words."""
    text = re.sub(r"[^\w\s']", " ", text.lower().replace("-", " "))
    text = re.sub(r"\s+", " ", text).strip()
    filler = _patterns()[0]
    previous = None
    while previous != text:  # "jarvis stop please" -> "stop"
        previous, text = text, filler.sub("", text).strip()
    return text


_CORRECTION = re.compile(r"^(?:no\s+)?(?:i\s+said|i\s+meant)\s+(.+)$")  # "no, I said Rekha" (stt.md L4)


# F110 (11-21 23:37: "turn on hand gesture" went to Claude, which said there is no such thing): any short request
# about gestures with an on or off word, in any order ("hand gesture on", "start the gesture mode", "disable hand
# gesture control"). Short (at most 7 words), so a sentence that only mentions gestures is not a switch.
_GESTURE = re.compile(r"\b(?:hand )?gestures?(?: control| mode| camera)?\b")
_GESTURE_ON = re.compile(r"\b(?:on|start|enable|activate|use)\b")
_GESTURE_OFF = re.compile(r"\b(?:off|stop|disable|deactivate|end|exit|close)\b")


# F350 (12-07 14:23): "just do restart yourself once" missed the exact phrase "restart yourself", went to Claude,
# and Claude restarted the COMPUTER (its power tool was the only "restart" it had). Any short request with a
# restart or shut-down word right before "yourself" or "Jarvis", and no computer word, is about Jarvis itself.
# Right before: "Jarvis, turn off the wifi" names Jarvis only as who is spoken to.
# v1.42: the assistant's own name counts as Jarvis here too ("restart Friday"): the patterns are _patterns()'s
_COMPUTER = re.compile(r"\b(?:computer|pc|laptop|system|machine|device)\b")


def about_jarvis(text: str) -> str | None:
    """'restart' or 'quit' when the words restart or stop Jarvis itself ("just do restart yourself once",
    "can you reboot Jarvis"), else None. Never when they name the computer. Short requests only (8 words)."""
    # tidied without normalise(): that drops a trailing "jarvis", the very word that says who is meant
    words = re.sub(r"\s+", " ", re.sub(r"[^\w\s']", " ", text.lower().replace("-", " "))).strip()
    if len(words.split()) > 8 or _COMPUTER.search(words):
        return None
    _filler, restart, quit_, _word = _patterns()
    return "restart" if restart.search(words) else "quit" if quit_.search(words) else None


def match(text: str) -> str | None:
    """The control action for this request ("cancel", "repeat" …), or None if it isn't a control word."""
    tidy = normalise(text)
    found = _LOOKUP.get(tidy) or ("correct" if correction(text) else None)
    if found is None and _GESTURE.search(tidy) and len(tidy.split()) <= 7:
        off, on = bool(_GESTURE_OFF.search(tidy)), bool(_GESTURE_ON.search(tidy))
        found = "gesture_off" if off else "gesture_on" if on else None  # both words: off, the safe side
    return found or about_jarvis(text)


def correction(text: str) -> str:
    """For "no, I said Rekha Verma" -> "Rekha Verma" (original capitals kept); '' if it isn't one."""
    tidy = re.sub(r"[^\w\s'.-]", " ", text).strip()
    found = _CORRECTION.match(tidy.lower())
    return tidy[found.start(1):].strip(" .") if found else ""


def original(text: str, lowered: str) -> str:
    """The same words as `lowered`, but with your original capitals ('call Mom', 'DBMS exam'), found in the
    original text. Shared by rules.py and system_rules.py."""
    pattern = r"\W+".join(re.escape(word) for word in lowered.split())
    found = re.search(pattern, text, re.I)
    return found.group(0) if found else lowered
