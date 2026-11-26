"""Coding agents (v1.34, D182): what the coding agents are doing, what they said, and showing one.

    agent.list {agent?, hint?}   "Claude Code in Jarvis is working; Codex in site is waiting for you."
    agent.read {agent?, hint?}   "Claude Code in Jarvis said: Done. I added a theme toggle …"
    agent.show {agent?, hint?}   the agent's window comes to the front (herdr's, or its terminal's)
    agent.talk {agent?, hint?, off?}      talk mode: everything said goes to that agent (services/coding.py)
Starting jobs, prompts, stop and close are in agent_jobs.py (split at the size limit); this file holds what both use:
the agent list (`live`), picking one (`pick`), the shared state and the spoken part of an answer (`brief`).

The agents are those in herdr plus (F185) every Claude Code session in any terminal, read from Claude Code's own
files (hands/claude_sessions.py): its last prompt and answer come from its transcript, exactly, with no screen read.
A Codex agent's answer comes from Codex's own rollout file the same way (hands/codex_sessions.py, D186); its screen
is read only when no rollout for its folder is found.

agent: a kind or name ("claude code", "codex"); hint: words of its folder or tab ("site"). With neither, the only
running agent is meant; with several, Jarvis asks "which one?" and names them (never a guess).

Jarvis is a remote control here, not a second coder (the owner's design, 2026-11-26): it reads only the agent's
last answer, never its whole session, and a long answer is shown in full on the Chat page while only its start is
spoken (`brief`).
"""

import re

from jarvis.actions.registry import Spec, register
from jarvis.hands import claude_sessions, codex_sessions, herdr, hyprland, tools

STATE: dict = {"last": "", "talk": "", "waiting": {}}

SPOKEN_CHARS = 260  # about two sentences: more than this is shown on the Chat page, not read out


def _where(args: dict) -> str:
    """The agent named in args, in words ("Claude Code", "the agent in site")."""
    agent, hint = str(args.get("agent") or ""), str(args.get("hint") or "")
    name = herdr.SPOKEN.get(herdr.kind_of(agent), agent) or "the coding agent"
    return name + (f" in {hint}" if hint else "")


def live() -> list[herdr.Agent]:
    """Every coding agent: herdr's (none when herdr isn't installed or running), then the Claude Code sessions
    outside herdr (F185)."""
    try:
        found = herdr.agents()
    except tools.Unavailable:
        found = []
    return found + claude_sessions.sessions()


def key(agent: herdr.Agent) -> str:
    """What identifies an agent between requests: its herdr pane, or its process."""
    return agent.pane or f"pid:{agent.pid}"


def pick(args: dict) -> herdr.Agent:
    """The one agent args mean. args["key"] (talk mode, follow-ups) names one exactly; with no agent words and
    several running, the agent used last is meant ("tell it …") when it still runs; otherwise herdr.find
    (LookupError when none or several)."""
    running = live()
    wanted = str(args.get("key") or "") or ("" if args.get("agent") or args.get("hint") else STATE["last"])
    found = next((a for a in running if wanted and key(a) == wanted), None)
    if found is None and args.get("key"):
        raise LookupError("That coding agent isn't running any more.")
    found = found or herdr.find(str(args.get("agent") or ""), str(args.get("hint") or ""), running)
    STATE["last"] = key(found)
    return found


def last_key() -> str:
    """The agent used last (services/coding.py follows it after a prompt)."""
    return STATE["last"]


def waiting() -> dict:
    """New jobs' first tasks waiting for the owner to answer the agent's start-up question (agent key -> task)."""
    return STATE["waiting"]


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
    kind = herdr.kind_of(str(args.get("agent") or ""))
    hint = str(args.get("hint") or "").lower()
    shown = [a for a in running if (not kind or a.kind == kind)
             and (not hint or hint in f"{a.folder} {a.tab} {a.title}".lower())]
    if not shown:
        what = herdr.SPOKEN.get(kind, "coding agents")
        return f"No {what} {'is' if kind else 'are'} running." + (
            f" Running: {', '.join(a.label for a in running)}." if running else "")
    # the tab or Claude Code's own title tells two agents in one folder apart ("on Delegating work to Jarvis")
    parts = [f"{a.label.replace(', ', ' (', 1) + ')' if a.label != a.spoken else a.spoken} "
             f"{herdr.STATES.get(a.status, herdr.STATES['unknown'])}" for a in shown]
    return "; ".join(parts)[:1].upper() + "; ".join(parts)[1:] + "."


def _read(args: dict) -> str:
    """The agent's last answer. A waiting agent's question is given word for word (Jarvis never answers it)."""
    agent = pick(args)
    if agent.pane and agent.kind == "claude" and not agent.session:  # Claude Code in herdr: its transcript too
        agent.session, agent.title = claude_sessions.transcript_of(herdr.pid_of(agent.pane, "claude"))
    rollout = codex_sessions.rollout_for(agent.folder) if agent.kind == "codex" and agent.folder else None
    if agent.session or rollout:  # F185: Claude Code's transcript; D186: Codex's rollout; exactly, not its screen
        prompt, reply = claude_sessions.exchange(agent) if agent.session else codex_sessions.exchange(rollout)
        if agent.status == "working":
            return f"{agent.spoken} is still working on: {prompt}" if prompt else f"{agent.spoken} is working."
        reply = _tidy(reply)
    else:
        reply = _tidy(herdr.last_reply(agent))
    if agent.status == "blocked":
        if agent.session and (wants := claude_sessions.pending(agent)):  # part 3: what it asks to do, exactly
            why = f" ({agent.waiting_for})" if agent.waiting_for else ""
            return f"{agent.spoken} is waiting for you{why}. It wants to run {wants}. Answer it in its window."
        return f"{agent.spoken} is waiting for you: {reply or 'look at its window to see what it asks'}"
    if not reply:
        return f"{agent.spoken} hasn't said anything yet."
    return f"{agent.spoken} {'finished' if args.get('finished') else 'said'}: {reply}"


def _show(args: dict) -> str:
    """The agent's window to the front: herdr's (on that agent), or the terminal a Claude Code session runs in."""
    agent = pick(args)
    return herdr.show(agent) if agent.pane else claude_sessions.show(agent)


def _check_show(args: dict, _result) -> bool:
    """The agent's window (herdr's, or its terminal's) is now the focused window."""
    agent = pick(args)
    found = herdr.window() if agent.pane else herdr.window_above({agent.pid})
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


def named(args: dict) -> str:
    """The agent args mean, by name if it can be found now, for a question ("Claude Code in Jarvis")."""
    try:
        agent = next((a for a in live() if key(a) == args.get("key")), None) if args.get("key") else None
        return (agent or herdr.find(str(args.get("agent") or ""), str(args.get("hint") or ""), live())).spoken
    except (LookupError, tools.Unavailable, RuntimeError):
        return _where(args)


# ---------- registration ----------

ARGS = {"agent": "which agent: claude code, codex, or its name (optional)",
         "hint": "words of its project folder or tab, when several run (optional)"}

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
register(Spec(kind="agent.talk", title="Talk straight to a coding agent", risk="read", run=_talk,
              describe=lambda a: "stop talking to the agent" if a.get("off") else f"talk straight to {named(a)}",
              args={**ARGS, "off": "true to stop talk mode"}, example={"off": True}))
