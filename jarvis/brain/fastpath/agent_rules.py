"""T0 rules for coding agents (v1.34, D182): a WHOLE normalised request -> (action kind, args), or None.

    match("what are my agents doing")          -> ("agent.list", {})
    match("what's claude code doing")          -> ("agent.list", {"agent": "claude code"})
    match("what did codex say")                -> ("agent.read", {"agent": "codex"})
    match("read me what the agent in site said") -> ("agent.read", {"hint": "site"})
    match("show me claude code")               -> ("agent.show", {"agent": "claude code"})
    match("tell codex to add a dark mode")     -> ("agent.prompt", {"agent": "codex", "text": "add a dark mode"})
    match("open claude code in jarvis")        -> ("agent.start", {"agent": "claude code", "project": "jarvis"})
    match("open claude code on workspace 2")   -> ("agent.start", {"agent": "claude code", "workspace": "2"})
                                                  (no project: your home folder, F203)
    match("stop codex"), match("close that job"), match("close claude code") (F371, the name alone),
    match("connect me to claude code"), match("back to jarvis")
    match("option 2"), match("pick the second one") -> ("agent.answer", {"choice": "2"})  only while an agent's
                                                  question was just said (F212); other words go to the coding desk
    match("ask the agent to check this issue") -> None: "this issue" is something said before (F213), so the
                                                  coding desk sends it with the words it points back to
    match("what's in claude desktop")          -> ("claudedesktop.read", {})                    (part 4, D191)
    match("ask claude desktop to explain recursion") -> ("claudedesktop.prompt", {"text": "explain recursion"})

These are answered without any model (the owner's design: Jarvis's brain is not asked to pass words to or from an
agent). Every rule needs an agent word ("agent", "Claude Code", "Codex" …), so "what did she say" or "show me the
desktop" never become agent actions. Plain "Claude" is never an agent here: it may mean the Claude Desktop app.
`t` is the normalised text (control.normalise: lowercase, no punctuation, apostrophes kept); a prompt keeps the
words as they were said (`text`, with their capitals). Starting a job with a task in one sentence ("have Claude Code
add dark mode to my site") is left to Claude, which picks the project words out of the sentence.
"""

import re

from jarvis.actions import agents
from jarvis.actions.agent_jobs import placed
from jarvis.brain.fastpath.control import names, original

# the agent words: a kind (misheard "cloud code" too) or "the agent" / "my coding agent"
# D197: "antigravity" (also said "anti gravity", "agy") is its CLI agent; "antigravity ide" / "app" stays the app
_KIND = r"(claude code|cloud code|codex|anti ?gravity(?: cli)?|agy|a g y)"
_AGENT = rf"(?:the |my )?(?:{_KIND}|(?:coding )?agent)"
# "… in site", "… for my portfolio project": words of the agent's folder or name
_HINT = r"(?: (?:in|on|for|working on) (?:the |my )?(.+?)(?: folder| project| repo| tab)?)?"
_WHAT = r"what(?:'s| is| s)"
# part 4 (D191): the Claude Desktop app, always named with "desktop" or "app" ("claude" alone stays ambiguous)
_DESK = r"(?:the )?(?:claude|cloud) (?:desktop|app)(?: app)?"
_DESK_READ = re.compile(rf"{_WHAT}(?: open| showing| on screen)? in {_DESK}|what does {_DESK} (?:say|show)|"
                        rf"what did {_DESK} (?:say|answer|reply)|read (?:me )?(?:what (?:is )?in |what )?{_DESK}"
                        rf"(?: said| says)?")
_DESK_ASK = re.compile(rf"(?:ask|tell) {_DESK}(?: to| that|,)? (.+)|type (.+?) in(?:to)? {_DESK}")

# F186: speech drops or moves "are": "what my agents are doing", "what're my agents doing"
_LIST = re.compile(rf"what(?: are|'re| re)? (?:my |the |all )?(?:coding )?agents(?: are)? (?:doing|up to)|"
                   rf"(?:list|show) (?:all )?(?:my |the )?(?:coding )?agents|(?:coding )?agents? status|"
                   rf"how are (?:my |the )?(?:coding )?agents(?: doing)?|"
                   rf"{_WHAT} {_AGENT}{_HINT} doing|is {_AGENT}{_HINT} (?:done|finished|"
                   rf"still working|working)")
_READ = re.compile(rf"what did {_AGENT}{_HINT} (?:say|answer|reply)|read (?:me )?what {_AGENT}{_HINT} said|"
                   rf"read (?:me )?(?:the |my )?(?:{_KIND}(?:'s| s)|agent(?:'s| s)) (?:last )?(?:reply|answer|message)")
_SHOW = re.compile(rf"(?:show (?:me )?|bring up |go to |switch to ){_AGENT}{_HINT}")
# part 2. A prompt's hint is one word ("tell claude code in site to …"), so the prompt itself is never swallowed
_PROMPT = re.compile(rf"(?:tell|ask) (?:{_AGENT}|it)(?: in (?:the |my )?(\w+))?(?: to| that|,)? (.+)")
# F203: the folder is optional ("open claude code": your home folder)
_START = re.compile(rf"(?:open|start|launch) (?:a |the |my )?(?:new )?(?:{_KIND}|(?:coding )?agent)"
                    rf"(?: session| job| chat)?(?: (?:in|on|for) (?:the |my )?(.+?)(?: folder| project| repo)?)?")
# D196: "open claude code (in X) and ask it to Y": ONE start with Y as its task (on the agent's command line), not a
# start and then a prompt typed into its window (live test 2026-11-28: that typed prompt was lost once). F379
# (12-11 17:10): "… and ask Claude Code to Y" (the name again instead of "it") was split into a start and a typed
# prompt, so the name is taken here too
_AND_TASK = re.compile(rf" (?:and|then|and then) (?:ask|tell|get|have) (?:it|{_AGENT}) (?:to )?")
# F189: words that make "open claude code in <X>" more than one request, or not a project at all
_SECOND = re.compile(r"\b(?:and|then|also|workspace|open|start|claude code|codex)\b")
_STOP = re.compile(rf"(?:stop|interrupt|pause) {_AGENT}{_HINT}")
# F371 (12-09 20:05): "close claude code" (the agent's name alone) went to app.close, which looked for Omarchy's own
# Claude Code launcher window, said "isn't open", and left the job Jarvis had started running. The name alone is
# the job too; agent.close only ever closes a job Jarvis started, so the owner's own session stays safe
_CLOSE = re.compile(rf"close (?:the |that |this |my )?(?:{_KIND}(?: (?:coding )?(?:job|session|agent tab|window|tab))?|"
                    rf"(?:coding )?(?:job|session|agent tab))(?: in (?:the |my )?(.+?))?")
_TALK = re.compile(rf"(?:connect me to|talk to|let me talk to|put me through to) {_AGENT}{_HINT}")
# "back to Jarvis": normalise drops the name, so "back to" is what arrives
# F212: the owner's pick after Jarvis said an agent's question and its numbered choices
_PICK = re.compile(r"(?:(?:pick|choose|select|take|go with|answer) )?(?:the )?(?:option|choice|number) (\w+)|"
                   r"(?:pick|choose|select|take|go with) (?:the )?(\w+)(?: one| option)?|"
                   r"(?:the )?(first|second|third|fourth|fifth|sixth|last) (?:one|option)")
# F213 (log 2026-11-28 10:14): "ask the agent to check this issue" sent just "check this issue": a prompt that only
# points back at something said before needs those earlier words, so the coding desk writes it, not this rule
_POINTS_BACK = re.compile(r"\b(?:this|that|these|those|the above|above|what i (?:just )?said)"
                          r"(?: (?:issues?|problems?|bugs?|ones?|things?|errors?))?\b")
_LONE_POINTER = re.compile(r"(?:\w+ ){0,4}(?:this|that|these|those|the above|above|what i (?:just )?said)"
                           r"(?: (?:issues?|problems?|bugs?|ones?|things?|errors?|too|as well|also|out|for me|now|"
                           r"please))*")
# F377 (12-11 17:10): "ask Claude Code to do this, what I asked you" sent just those words, and Claude Code said "I
# don't have the earlier conversation". Words like these point back ANYWHERE in a prompt, not only as all of it
# (F213), so the coding desk writes the prompt with the request they point at (it hears Jarvis's last answers, F366)
_REFERS_BACK = re.compile(r"\b(?:do (?:this|that|it)|(?:what|which|whatever) i (?:just )?(?:asked|told|said|wanted)"
                          r"(?: you)?|as i (?:said|asked)|the above|(?:my|the) (?:last|previous|earlier) "
                          r"(?:request|task|message|question))\b")
# F378 (12-11 17:09): "ask Claude Code to do this and open Claude Code in some empty window": the second request went
# into the prompt as words (and no Claude Code ran yet). A prompt holding another open / start is the coding desk's
_ANOTHER_REQUEST = re.compile(r"\b(?:and|then) (?:also )?(?:open|start|launch|close|switch)\b")
_TALK_OFF = re.compile(rf"back to|back to you|stop talking to (?:{_AGENT}|it)|disconnect(?: from (?:{_AGENT}|it))?")


def _args(found: re.Match) -> dict:
    """The agent kind and folder words a pattern caught ({} for "the agent")."""
    groups = [g for g in found.groups()]
    kind = next((g for g in groups if g and re.fullmatch(_KIND, g)), "")
    hint = next((g for g in reversed(groups) if g and not re.fullmatch(_KIND, g)), "")
    return {**({"agent": kind} if kind else {}), **({"hint": hint} if hint else {})}


def _needs_the_desk(words: str) -> bool:
    """Is this prompt more than the owner's own words: it points back at something said before (F213, F377), or
    carries a second request (F378)? Then the coding desk writes it, not this rule."""
    return bool((_LONE_POINTER.fullmatch(words) and _POINTS_BACK.search(words)) or _REFERS_BACK.search(words)
                or _ANOTHER_REQUEST.search(words))


def match(t: str, text: str = ""):
    """(kind, args) for a coding-agent request, or None. text: the words as said (a prompt keeps its capitals)."""
    if _TALK_OFF.fullmatch(t):
        return "agent.talk", {"off": True}
    if _DESK_READ.fullmatch(t):
        return "claudedesktop.read", {}
    if found := _DESK_ASK.fullmatch(t):
        return "claudedesktop.prompt", {"text": original(text or t, found.group(1) or found.group(2))}
    if agents.asked() and (found := _PICK.fullmatch(t)):
        return "agent.answer", {"choice": next(g for g in found.groups() if g)}
    if (found := _AND_TASK.search(t)) and (start := match(t[:found.start()])) and start[0] == "agent.start":
        task = t[found.end():]
        if _needs_the_desk(task):  # F213, F377, F378: "… and ask it to check this issue"
            return None
        return "agent.start", {**start[1], "task": original(text or t, task)}
    if found := _PROMPT.fullmatch(t):
        kind, hint, words = found.groups()
        if _needs_the_desk(words):  # F213: "check this issue"; F377: "do what I asked you"; F378: "… and open …"
            return None
        return "agent.prompt", {**({"agent": kind} if kind else {}), **({"hint": hint} if hint else {}),
                                "text": original(text or t, words)}
    # "open claude code in jarvis": normalise drops "jarvis" (the wake word), but here it is the project's name
    tidy = " ".join(re.sub(r"[^\w\s']", " ", (text or t).lower()).split())
    plain = re.sub(rf"^(?:hey |hi |ok )?{names()} ", "", tidy)  # v1.42: or the assistant's own name
    if found := _START.fullmatch(t) or _START.fullmatch(plain):
        kind, folder = found.groups()
        if not kind and not folder:  # "open my agent" may mean one that runs: left to the show rule and Claude
            return None
        # F204: "on workspace 2", "in WP2" is where the window goes; the rest (maybe nothing) is the project
        where = placed({"project": folder or ""})
        folder = str(where["project"])
        if _SECOND.search(folder):  # F189: "… in workspace 4 and in claude code open my … folder": two requests
            return None  # Claude splits them (where the window goes, which project)
        return "agent.start", {**({"agent": kind} if kind else {}), **({"project": folder} if folder else {}),
                               **({"workspace": where["workspace"]} if where.get("workspace") else {})}
    # F222 (live test 2026-11-28): "show me claude code in jarvis" lost its last word as the wake word, so the
    # words as said are tried too, as the start rule above does
    for words in dict.fromkeys((t, plain)):
        for pattern, kind in ((_STOP, "agent.stop"), (_TALK, "agent.talk"), (_CLOSE, "agent.close"),
                              (_READ, "agent.read"), (_LIST, "agent.list"), (_SHOW, "agent.show")):
            if found := pattern.fullmatch(words):
                return kind, _args(found)
    return None
