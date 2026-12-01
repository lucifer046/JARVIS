"""Coding agents check (v1.34, D182; D195): your real Claude Code and Codex sessions. Read only unless you ask.

  python usertests/agents.py                         list every agent (each in its terminal) and what it is doing
  python usertests/agents.py --read "claude code"    what that agent said last (also: codex, or a name)
  python usertests/agents.py --read "" --hint site   pick by words of its folder or name
  python usertests/agents.py --show "claude code"    bring its window up (changes only the view)
  python usertests/agents.py --say "tell codex to fix the tests"   which rule a sentence becomes (runs nothing)
  python usertests/agents.py --desktop               part 4 (D191): what Claude Desktop's open chat shows (its window
                                                     comes up for the picture, then yours comes back)
Part 2, these CHANGE things (they use your Claude plan a little):
  python usertests/agents.py --start ~/some/folder --task "reply with the word ready" [--wait 120]
                                                     a new terminal window + Claude Code session; with --wait, its
                                                     answer (a folder never trusted asks you first: answer it there,
                                                     or with --answer yes --question "")
  python usertests/agents.py --send "use blue" --read "claude code"   a prompt to a running agent
  python usertests/agents.py --stop "claude code"    Escape to it (it keeps its session)
  python usertests/agents.py --close "" --hint ready close a job Jarvis started
  python usertests/agents.py --desktop-ask "Reply with just the word ready"   typed into Claude Desktop and sent
                                                     (uses your Claude plan; its window stays in front)

Nothing here goes through the safety gate's read-back (that is the conversation's): run the part 2 options only
when you mean them. A job opens in your default terminal (xdg-terminal-exec), like Super+Return.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import time  # noqa: E402

from jarvis.actions import agent_jobs, agents, registry  # noqa: E402, F401  (importing registers agent.*)
from jarvis.brain.fastpath import rules  # noqa: E402
from jarvis.hands import tools  # noqa: E402
from usertests.harness import Report  # noqa: E402


def _wait(report: Report, seconds: float) -> None:
    """Wait for the agent used last to work and stop, then add its answer (what Jarvis would say)."""
    began, worked = time.monotonic(), False
    while time.monotonic() - began < seconds:
        time.sleep(2)
        state = next((a.status for a in agents.live() if agents.key(a) == agents.last_key()), None)
        worked = worked or state == "working"
        if state != "working" and (worked or time.monotonic() - began > 20):
            report.timings["answered after"] = round((time.monotonic() - began) * 1000)
            report.details.append("Jarvis would say: " + registry.get("agent.read").run(
                {"key": agents.last_key(), "finished": True}))
            return
    report.fail(f"no answer within {seconds:g} s")


def main() -> int:
    """Parse options, then list, read, show, start, send, stop, close, or match a sentence."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--read", metavar="AGENT", help="what this agent said last ('' = the only one)")
    parser.add_argument("--show", metavar="AGENT", help="bring this agent's window up")
    parser.add_argument("--hint", default="", help="words of the agent's folder or name")
    parser.add_argument("--say", metavar="SENTENCE", help="which agent rule a sentence becomes (runs nothing)")
    parser.add_argument("--start", metavar="FOLDER", help="CHANGES: a new job in this folder (or project name)")
    parser.add_argument("--task", default="", help="the new job's first prompt")
    parser.add_argument("--wait", type=float, default=0, help="seconds to wait for the agent's answer")
    parser.add_argument("--send", metavar="TEXT", help="CHANGES: send this prompt to the agent given by --read")
    parser.add_argument("--question", metavar="AGENT", help="the question and choices this waiting agent shows (F212)")
    parser.add_argument("--answer", metavar="CHOICE", help="CHANGES: pick this choice for the --question agent")
    parser.add_argument("--stop", metavar="AGENT", help="CHANGES: Escape to this agent")
    parser.add_argument("--close", metavar="AGENT", help="CHANGES: close this job (only Jarvis's own)")
    parser.add_argument("--desktop", action="store_true", help="what Claude Desktop's open chat shows")
    parser.add_argument("--desktop-ask", metavar="TEXT", help="CHANGES: send this prompt in Claude Desktop")
    args = parser.parse_args()
    report = Report("Coding agents (v1.34)", requires="an agent open for --read/--show")
    if args.say is not None:
        report.details.append(f"{args.say!r} -> {rules.match(args.say)}")
        report.print()
        return 0
    if args.desktop_ask is not None:
        kind, given = "claudedesktop.prompt", {"text": args.desktop_ask}
    elif args.desktop:
        kind, given = "claudedesktop.read", {}
    elif args.start is not None:
        kind, given = "agent.start", {"project": args.start, "task": args.task}
    elif args.answer is not None:
        kind, given = "agent.answer", {"agent": args.question or "", "hint": args.hint, "choice": args.answer}
    elif args.question is not None:
        try:
            agent = agents.pick({"agent": args.question, "hint": args.hint})
        except LookupError as error:  # none, or several ("which one?"): said, not a crash
            report.fail(str(error))
            report.print()
            return 1
        asked, choices, numbered = agents.question(agent)
        report.details.append(f"question: {asked!r}; choices: {choices}; by {'number' if numbered else 'arrow'} keys")
        report.details.append(f"Jarvis would say: {agents.asking(agent) or '(no choices Jarvis can know)'}")
        report.print()
        return 0
    elif args.send is not None:
        kind, given = "agent.prompt", {"agent": args.read or "", "hint": args.hint, "text": args.send}
    elif args.stop is not None or args.close is not None:
        kind = "agent.stop" if args.stop is not None else "agent.close"
        given = {"agent": args.stop if args.stop is not None else args.close, "hint": args.hint}
    elif args.show is not None:
        kind, given = "agent.show", {"agent": args.show, "hint": args.hint}
    elif args.read is not None:
        kind, given = "agent.read", {"agent": args.read, "hint": args.hint}
    else:
        kind, given = "agent.list", {}
    try:
        spec = registry.get(kind)
        if spec.check:  # what the gate checks first (part 4: refused during a screen share, or when not open)
            spec.check(given)
        with report.timer(kind):
            said = spec.run(given)
        if kind == "agent.list":
            for agent in agents.live():
                report.details.append(f"{agent.kind:8} {agent.status:8} {agent.folder}  (pid {agent.pid}) "
                                      f"{agent.title or agent.waiting_for}")
        report.details.append(f"Jarvis would say: {said}")
        if kind in ("agent.read", "claudedesktop.read"):
            report.details.append(f"spoken part: {agents.brief(said)[0]}")
        if args.wait and kind in ("agent.start", "agent.prompt"):
            _wait(report, args.wait)
    except tools.Unavailable as error:
        report.result, report.reason = "SKIP", str(error)
    except (LookupError, RuntimeError, ValueError, PermissionError) as error:
        report.fail(str(error))
    report.should_see = {"agent.list": "each agent with its state; the sentence Jarvis would speak",
                         "agent.read": "the agent's last answer only: no prompt box, no hints, no earlier exchanges",
                         "agent.show": "the agent's window in front",
                         "agent.start": "a new terminal window running the agent, your task already in it",
                         "agent.prompt": "your words arriving in the agent", "agent.stop": "the agent stops its step",
                         "agent.answer": "the agent goes on with the choice you picked",
                         "agent.close": "the job's window gone",
                         "claudedesktop.read": "the open chat's lines: no sidebar, no message box, no disclaimer",
                         "claudedesktop.prompt": "your words sent in Claude Desktop, its window in front"}[kind]
    report.next_step = "say \"what are my agents doing\" to Jarvis (Super+Z) after restarting it"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
