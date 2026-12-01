"""Coding agents (v1.34, D182): what the coding agents are doing, what they said, and showing one.

    agent.list {agent?, hint?}   "Claude Code in Jarvis is working; Codex in site is waiting for you."
    agent.read {agent?, hint?}   "Claude Code in Jarvis said: Done. I added a theme toggle …"
    agent.show {agent?, hint?}   the agent's terminal window comes to the front
    agent.talk {agent?, hint?, off?}      talk mode: everything said goes to that agent (services/coding.py)
    agent.answer {choice, agent?, hint?}  pick one of the choices a waiting agent shows ("option 2", "yes") (F212)
    claudedesktop.read {}        "Claude Desktop shows: …" (part 4, D191: its open chat, read from its window)
    claudedesktop.prompt {text}  typed into Claude Desktop's message box and sent (read back first, like a prompt)
Starting jobs, prompts, stop and close are in agent_jobs.py (split at the size limit); this file holds what both use:
the agent list (`live`), picking one (`pick`), the shared state and the spoken part of an answer (`brief`).

The agents are every Claude Code session and every Codex in any terminal window (D195: no herdr), read from the
agents' own files: Claude Code's status file and transcript (hands/claude_sessions.py), Codex's rollout
(hands/codex_sessions.py, D186). Nothing is read from a screen. Windows and keys are hands/coding_agents.py.

agent: a kind or name ("claude code", "codex"); hint: words of its folder, name or title ("site"). With neither,
the only running agent is meant; with several, Jarvis asks "which one?" and names them (never a guess).

Jarvis is a remote control here, not a second coder (the owner's design, 2026-11-26): it reads only the agent's
last answer, never its whole session, and a long answer is shown in full on the Chat page while only its start is
spoken (`brief`).
"""

import re
import time
from pathlib import Path

from jarvis.actions.registry import Spec, register
from jarvis.hands import antigravity_sessions, claude_desktop, claude_sessions, codex_sessions, hyprland, tools
from jarvis.hands import coding_agents as ca

# asked: (agent key, until when) after Jarvis said an agent's question, so the owner's answer goes to the agent
STATE: dict = {"last": "", "talk": "", "asked": ("", 0.0)}
ASKED_S = 180  # how long after Jarvis said an agent's question "option 2" or "yes, trust it" still answers it

SPOKEN_CHARS = 260  # about two sentences: more than this is shown on the Chat page, not read out


def _where(args: dict) -> str:
    """The agent named in args, in words ("Claude Code", "the agent in site")."""
    agent, hint = str(args.get("agent") or ""), str(args.get("hint") or "")
    name = ca.SPOKEN.get(ca.kind_of(agent), agent) or "the coding agent"
    return name + (f" in {hint}" if hint else "")


def live() -> list[ca.Agent]:
    """Every coding agent running now: the Claude Code sessions (F185), Codex (D195), Antigravity's CLI (D197)."""
    return claude_sessions.sessions() + codex_sessions.agents() + antigravity_sessions.agents()


def key(agent: ca.Agent) -> str:
    """What identifies an agent between requests: its process."""
    return f"pid:{agent.pid}"


def pick(args: dict) -> ca.Agent:
    """The one agent args mean. args["key"] (talk mode, follow-ups) names one exactly; with no agent words and
    several running, the agent used last is meant ("tell it …") when it still runs; otherwise coding_agents.find
    (LookupError when none or several)."""
    running = live()
    wanted = str(args.get("key") or "") or ("" if args.get("agent") or args.get("hint") else STATE["last"])
    found = next((a for a in running if wanted and key(a) == wanted), None)
    if found is None and args.get("key"):
        raise LookupError("That coding agent isn't running any more.")
    found = found or ca.find(str(args.get("agent") or ""), str(args.get("hint") or ""), running)
    STATE["last"] = key(found)
    return found


def last_key() -> str:
    """The agent used last (services/coding.py follows it after a prompt)."""
    return STATE["last"]


def asked() -> str:
    """The agent whose question Jarvis said in the last ASKED_S seconds ('' = none): the owner's next words
    ("option 2", "yes, trust it") are its answer (F212)."""
    key_, until = STATE["asked"]
    return key_ if time.monotonic() < until else ""


def question(agent: ca.Agent) -> tuple[str, list[str], bool]:
    """(question, choices, numbered?) a waiting agent shows: Claude Code's from its own files; Antigravity's trust
    question (D197); Codex's only in its window (none here)."""
    if agent.kind == "agy":
        return antigravity_sessions.question(agent)
    return claude_sessions.question(agent) if agent.kind == "claude" else ("", [], False)


def asking(agent: ca.Agent) -> str:
    """A waiting agent's question with its numbered choices, to say to the owner (F212): "Is this a project you
    trust? 1: No, exit. 2: Yes, I trust this folder. Which one?", or '' when Jarvis can't know its choices.
    Remembers it was asked (see asked())."""
    question_, choices, _numbered = question(agent)
    if not choices:  # not a list of choices Jarvis knows: only its window can show what it wants
        return question_
    STATE["asked"] = (key(agent), time.monotonic() + ASKED_S)
    listed = " ".join(f"{n}: {label.rstrip('.')}." for n, label in enumerate(choices, 1))
    return f"{question_ or 'It asks you to pick one.'} {listed} Which one?"


def talking() -> str:
    """The agent talk mode sends to ('' = talk mode is off)."""
    return STATE["talk"]


def brief(text: str) -> tuple[str, bool]:
    """The part of a long answer worth speaking: whole sentences up to SPOKEN_CHARS. (text, was it cut?)"""
    flat = " ".join(text.split())
    if len(flat) <= SPOKEN_CHARS:
        return flat, False
    cut = flat[:SPOKEN_CHARS]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return (cut[:end + 1] if end > 40 else cut.rsplit(" ", 1)[0] + " …"), True


def _tidy(text: str) -> str:
    """Collapse the blank lines a TUI leaves between paragraphs (for the Chat page)."""
    return re.sub(r"\n{3,}", "\n\n", text).strip()


# ---------- the actions ----------

def _list(args: dict) -> str:
    """Every running agent (or those of one kind) and what each is doing."""
    running = live()
    kind = ca.kind_of(str(args.get("agent") or ""))
    hint = str(args.get("hint") or "").lower()
    shown = [a for a in running if (not kind or a.kind == kind)
             and (not hint or hint in f"{a.folder} {a.name} {a.title}".lower())]
    if not shown:
        what = ca.SPOKEN.get(kind, "coding agents")
        return f"No {what} {'is' if kind else 'are'} running." + (
            f" Running: {', '.join(a.label for a in running)}." if running else "")
    # Claude Code's own title tells two agents in one folder apart ("on Delegating work to Jarvis")
    parts = [f"{a.label.replace(', ', ' (', 1) + ')' if a.label != a.spoken else a.spoken} "
             f"{_state_words(a)}" for a in shown]
    return "; ".join(parts)[:1].upper() + "; ".join(parts)[1:] + "."


def _read(args: dict) -> str:
    """The agent's last answer. A waiting agent's question is given word for word (Jarvis never answers it)."""
    agent = pick(args)
    prompt, reply = exchange(agent)
    if agent.status == "working":
        return f"{agent.spoken} is still working on: {prompt}" if prompt else f"{agent.spoken} is working."
    reply = _tidy(reply)
    if agent.waiting_for == "trust":  # D195: a new session's first question, before it has said anything
        return f"{agent.spoken} is waiting for you. {asking(agent)}"
    if agent.status == "blocked":
        # F212 (owner, 2026-11-28): the question and its choices are said, so they can answer from anywhere
        # ("option 2"); Jarvis still never picks one itself
        wants = claude_sessions.pending(agent) if agent.session else ""  # part 3: what it asks to do, exactly
        wants = "" if wants.startswith("AskUserQuestion") else wants  # its question is said in full below
        why = f" ({agent.waiting_for})" if agent.waiting_for else ""
        return (f"{agent.spoken} is waiting for you{why}." + (f" It wants to run {wants}." if wants else "")
                + f" {asking(agent) or (f'It says: {reply}' if reply else 'Answer it in its window.')}")
    if not reply:
        return f"{agent.spoken} hasn't said anything yet."
    return f"{agent.spoken} {'finished' if args.get('finished') else 'said'}: {reply}"


def exchange(agent: ca.Agent) -> tuple[str, str]:
    """(the last prompt, the answer to it), each agent from its own files, exactly, never a screen: Claude Code's
    transcript (F185), Codex's rollout (D186), Antigravity's conversation database (D197)."""
    if agent.kind == "agy":
        return antigravity_sessions.exchange(Path(agent.session)) if agent.session else ("", "")
    if agent.kind == "codex":
        rollout = codex_sessions.rollout_for(agent.folder) if agent.folder else None
        return codex_sessions.exchange(rollout) if rollout else ("", "")
    return claude_sessions.exchange(agent) if agent.session else ("", "")


def _state_words(agent: ca.Agent) -> str:
    """What the agent is doing, in words ("is working"); a new session's trust question is said as such."""
    if agent.waiting_for == "trust":
        return "is asking whether you trust its folder"
    return ca.STATES.get(agent.status, ca.STATES["unknown"])


def _show(args: dict) -> str:
    """The terminal window the agent runs in, to the front."""
    return ca.show(pick(args))


def _check_show(args: dict, _result) -> bool:
    """The agent's terminal window is now the focused window."""
    agent = pick(args)
    found = ca.window_above({agent.pid})
    try:
        focused = hyprland.ask("activewindow")
    except (tools.Unavailable, RuntimeError):
        return False
    return bool(found) and isinstance(focused, dict) and focused.get("address") == found["address"]


def _talk(args: dict) -> str:
    """Talk mode on (everything said goes to the agent) or off ("back to Jarvis")."""
    if args.get("off"):
        was, STATE["talk"] = STATE["talk"], ""
        return "Back to me, sir." if was else "We weren't talking to an agent."
    agent = pick(args)
    STATE["talk"] = key(agent)
    return f"Connected to {agent.spoken}. Everything you say goes to it; say back to Jarvis to stop."


_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6, "last": -1,
             "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6}


def _waiting_agent(args: dict) -> ca.Agent:
    """The agent an answer is for: the one whose question was said, else the one args mean; it must be waiting."""
    named_one = args.get("agent") or args.get("hint") or args.get("key")
    agent = pick(args if named_one or not asked() else {**args, "key": asked()})
    if agent.status != "blocked":
        raise LookupError(f"{agent.spoken} isn't waiting for an answer now.")
    return agent


def choice_of(said: str, choices: list[str]) -> int:
    """Which choice the owner's words mean (0 = the first): "2", "option two", "the second one", "last", or the
    choice's own words ("yes", "trust"). LookupError when none or several fit: never a guess."""
    words = " ".join(re.sub(r"[^\w\s']", " ", said.lower()).split())
    words = re.sub(r"^(?:(?:pick|choose|select|take|go with|answer|say) )?(?:the )?(?:option|choice|number)? ?", "",
                   words).removesuffix(" one").strip() or words
    if words.isdigit() or words in _ORDINALS:
        n = int(words) if words.isdigit() else _ORDINALS[words]
        n = len(choices) if n == -1 else n
        if 1 <= n <= len(choices):
            return n - 1
        raise LookupError(f"There are only {len(choices)} choices.")
    flat = [" ".join(re.sub(r"[^\w\s']", " ", c.lower()).split()) for c in choices]
    for fits in (lambda c: c == words, lambda c: c.startswith(words + " ") or c.split(" ")[0] == words,
                 lambda c: words in c):
        found = [i for i, c in enumerate(flat) if fits(c)]
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            break
    listed = " or ".join(f"{n}: {choices[n - 1]}" for n in range(1, len(choices) + 1))
    raise LookupError(f"Which one? {listed}.")


def _answer(args: dict) -> str:
    """Pick the owner's choice in a waiting agent's question: looked up again right now, so the keys go to the
    question they heard, never to a later one."""
    agent = _waiting_agent(args)
    _question, choices, numbered = question(agent)
    if not choices:
        raise LookupError(f"I can't see {agent.spoken}'s choices: answer it in its window.")
    picked = choice_of(str(args.get("choice") or ""), choices)
    ca.choose(agent, picked, numbered)
    STATE["asked"] = ("", 0.0)  # answered: the next words are not for it any more
    return f"Picked {choices[picked].rstrip('.')} for {agent.spoken}."


def _check_answer(args: dict) -> None:
    """F190: before the read-back, the agent must be waiting and the choice one of its choices."""
    agent = _waiting_agent(args)
    choices = question(agent)[1]
    if not choices:
        raise LookupError(f"I can't see {agent.spoken}'s choices: answer it in its window.")
    choice_of(str(args.get("choice") or ""), choices)


def _describe_answer(args: dict) -> str:
    """The read-back: 'pick "Yes, I trust this folder" for Claude Code'."""
    try:
        agent = _waiting_agent(args)
        choices = question(agent)[1]
        return f'pick "{choices[choice_of(str(args.get("choice") or ""), choices)]}" for {agent.spoken}'
    except (LookupError, tools.Unavailable, RuntimeError):
        return f'answer "{args.get("choice", "")}" to {named(args)}'


def named(args: dict) -> str:
    """The agent args mean, by name if it can be found now, for a question ("Claude Code in Jarvis")."""
    try:
        agent = next((a for a in live() if key(a) == args.get("key")), None) if args.get("key") else None
        return (agent or ca.find(str(args.get("agent") or ""), str(args.get("hint") or ""), live())).spoken
    except (LookupError, tools.Unavailable, RuntimeError):
        return _where(args)


# ---------- registration ----------

ARGS = {"agent": "which agent: claude code, codex, or its name (optional)",
         "hint": "words of its project folder or name, when several run (optional)"}

register(Spec(kind="agent.list", title="What the coding agents are doing", risk="read", run=_list,
              describe=lambda a: f"say what {_where(a)} is doing" if a.get("agent") or a.get("hint")
              else "say what the coding agents are doing",
              args=ARGS, example={}))
register(Spec(kind="agent.read", title="What a coding agent said last", risk="read", run=_read,
              describe=lambda a: f"read what {_where(a)} said last", args=ARGS,
              example={"agent": "no agent has this jarvis usertest name"}))  # stops at "No … is running"
register(Spec(kind="agent.show", title="Show a coding agent", risk="view", run=_show, verify=_check_show,
              describe=lambda a: f"show {_where(a)}", args=ARGS,
              example={"agent": "no agent has this jarvis usertest name"}))
register(Spec(kind="agent.answer", title="Answer a coding agent's question", risk="change", run=_answer,
              check=_check_answer, describe=_describe_answer,
              args={**ARGS, "choice": "the choice: its number, or its words as the owner said them"},
              example={"agent": "no agent has this jarvis usertest name", "choice": "1"}))
register(Spec(kind="agent.talk", title="Talk straight to a coding agent", risk="read", run=_talk,
              describe=lambda a: "stop talking to the agent" if a.get("off") else f"talk straight to {named(a)}",
              args={**ARGS, "off": "true to stop talk mode"}, example={"off": True}))


# ---------- Claude Desktop (part 4, D191) ----------

def _desktop_check(args: dict) -> None:
    """Fail at once, before any read-back (F190): the app must be open, and it never comes up during a screen share
    (your chats would be on the call)."""
    claude_desktop.window()  # LookupError: "Claude Desktop isn't open"
    from jarvis.actions import share  # late: share.py pulls in the browser parts, not needed until here

    if share.STATE.get("sharing") or share.STATE.get("starting") or claude_desktop.screen_shared():
        raise PermissionError("you're sharing your screen, so I won't bring up Claude Desktop now")


def _desktop_read(args: dict) -> str:
    """What Claude Desktop's open chat shows (a long text is shown on the Chat page, its start spoken)."""
    _desktop_check(args)
    text = claude_desktop.read()
    return f"Claude Desktop shows: {text}" if text else "I can't read a chat in Claude Desktop's window."


def _desktop_prompt(args: dict) -> str:
    """Type the words into Claude Desktop and send them."""
    _desktop_check(args)
    return claude_desktop.ask(str(args.get("text") or ""))


register(Spec(kind="claudedesktop.read", title="What Claude Desktop's open chat shows", risk="view",
              # view: its window comes to the front for the moment of the picture, then yours comes back
              run=_desktop_read, check=_desktop_check, describe=lambda a: "read Claude Desktop's open chat",
              example={}))
register(Spec(kind="claudedesktop.prompt", title="Send a prompt in Claude Desktop", risk="change",
              run=_desktop_prompt, check=_desktop_check,
              describe=lambda a: f'send "{a.get("text", "")}" in Claude Desktop',
              args={"text": "the prompt, in the user's words"}, example={"text": "hello"}))
