"""T0 rules for coding agents in herdr (v1.34, D182): a WHOLE normalised request -> (action kind, args), or None.

    match("what are my agents doing")          -> ("agent.list", {})
    match("what's claude code doing")          -> ("agent.list", {"agent": "claude code"})
    match("what did codex say")                -> ("agent.read", {"agent": "codex"})
    match("read me what the agent in site said") -> ("agent.read", {"hint": "site"})
    match("show me claude code")               -> ("agent.show", {"agent": "claude code"})
    match("tell codex to add a dark mode")     -> ("agent.prompt", {"agent": "codex", "text": "add a dark mode"})
    match("open claude code in jarvis")        -> ("agent.start", {"agent": "claude code", "project": "jarvis"})
    match("stop codex"), match("close that job"), match("connect me to claude code"), match("back to jarvis")

These are answered without any model (the owner's design: Jarvis's brain is not asked to pass words to or from an
agent). Every rule needs an agent word ("agent", "Claude Code", "Codex" …), so "what did she say" or "show me the
desktop" never become agent actions. Plain "Claude" is never an agent here: it may mean the Claude Desktop app.
`t` is the normalised text (control.normalise: lowercase, no punctuation, apostrophes kept); a prompt keeps the
words as they were said (`text`, with their capitals). Starting a job with a task in one sentence ("have Claude Code
add dark mode to my site") is left to Claude, which picks the project words out of the sentence.
"""

import re

from jarvis.brain.fastpath.control import original

# the agent words: a kind (misheard "cloud code" too) or "the agent" / "my coding agent"
_KIND = r"(claude code|cloud code|codex|open ?code)"
_AGENT = rf"(?:the |my )?(?:{_KIND}|(?:coding )?agent)"
# "… in site", "… for my portfolio project": words of the agent's folder or tab
_HINT = r"(?: (?:in|on|for|working on) (?:the |my )?(.+?)(?: folder| project| repo| tab)?)?"
_WHAT = r"what(?:'s| is| s)"

# F186: speech drops or moves "are": "what my agents are doing", "what're my agents doing"
_LIST = re.compile(rf"what(?: are|'re| re)? (?:my |the |all )?(?:coding )?agents(?: are)? (?:doing|up to)|"
                   rf"(?:list|show) (?:all )?(?:my |the )?(?:coding )?agents|(?:coding )?agents? status|"
                   rf"how are (?:my |the )?(?:coding )?agents(?: doing)?|"
                   rf"{_WHAT} running in herdr|{_WHAT} {_AGENT}{_HINT} doing|is {_AGENT}{_HINT} (?:done|finished|"
                   rf"still working|working)")
_READ = re.compile(rf"what did {_AGENT}{_HINT} (?:say|answer|reply)|read (?:me )?what {_AGENT}{_HINT} said|"
                   rf"read (?:me )?(?:the |my )?(?:{_KIND}(?:'s| s)|agent(?:'s| s)) (?:last )?(?:reply|answer|message)")
_SHOW = re.compile(rf"(?:show (?:me )?|bring up |go to |switch to ){_AGENT}{_HINT}")
# part 2. A prompt's hint is one word ("tell claude code in site to …"), so the prompt itself is never swallowed
_PROMPT = re.compile(rf"(?:tell|ask) (?:{_AGENT}|it)(?: in (?:the |my )?(\w+))?(?: to| that|,)? (.+)")
_START = re.compile(rf"(?:open|start) (?:a )?(?:new )?(?:{_KIND}|(?:coding )?agent)(?: session| job| chat)? "
                    rf"(?:in|on|for) (?:the |my )?(.+?)(?: folder| project| repo)?")
# F189: words that make "open claude code in <X>" more than one request, or not a project at all
_SECOND = re.compile(r"\b(?:and|then|also|workspace|open|start|claude code|codex)\b")
_STOP = re.compile(rf"(?:stop|interrupt|pause) {_AGENT}{_HINT}")
_CLOSE = re.compile(rf"close (?:the |that |this |my )?(?:{_KIND} )?(?:coding )?(?:job|session|agent tab)"
                    rf"(?: in (?:the |my )?(.+?))?")
_TALK = re.compile(rf"(?:connect me to|talk to|let me talk to|put me through to) {_AGENT}{_HINT}")
# "back to Jarvis": normalise drops the name, so "back to" is what arrives
_TALK_OFF = re.compile(rf"back to|back to you|stop talking to (?:{_AGENT}|it)|disconnect(?: from (?:{_AGENT}|it))?")


def _args(found: re.Match) -> dict:
    """The agent kind and folder words a pattern caught ({} for "the agent")."""
    groups = [g for g in found.groups()]
    kind = next((g for g in groups if g and re.fullmatch(_KIND, g)), "")
    hint = next((g for g in reversed(groups) if g and not re.fullmatch(_KIND, g)), "")
    return {**({"agent": kind} if kind else {}), **({"hint": hint} if hint else {})}


def match(t: str, text: str = ""):
    """(kind, args) for a coding-agent request, or None. text: the words as said (a prompt keeps its capitals)."""
    if _TALK_OFF.fullmatch(t):
        return "agent.talk", {"off": True}
    if found := _PROMPT.fullmatch(t):
        kind, hint, words = found.groups()
        return "agent.prompt", {**({"agent": kind} if kind else {}), **({"hint": hint} if hint else {}),
                                "text": original(text or t, words)}
    # "open claude code in jarvis": normalise drops "jarvis" (the wake word), but here it is the project's name
    plain = re.sub(r"^(?:hey |ok )?jarvis ", "", " ".join(re.sub(r"[^\w\s']", " ", (text or t).lower()).split()))
    if found := _START.fullmatch(t) or _START.fullmatch(plain):
        kind, folder = found.groups()
        if _SECOND.search(folder):  # F189: "… in workspace 4 and in claude code open my … folder": two requests
            return None  # Claude splits them (where the window goes, which project)
        return "agent.start", {**({"agent": kind} if kind else {}), "project": folder}
    for pattern, kind in ((_STOP, "agent.stop"), (_TALK, "agent.talk")):
        if found := pattern.fullmatch(t):
            return kind, _args(found)
    if found := _CLOSE.fullmatch(t):
        return "agent.close", _args(found)
    if found := _READ.fullmatch(t):
        return "agent.read", _args(found)
    if found := _LIST.fullmatch(t):
        return "agent.list", _args(found)
    if found := _SHOW.fullmatch(t):
        return "agent.show", _args(found)
    return None
