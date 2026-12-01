"""Coding agents check (v1.34, D182): your real herdr and Claude Code sessions. Read only unless you ask.

  python usertests/agents.py                         list every agent (herdr and any terminal) and what it is doing
  python usertests/agents.py --read "claude code"    what that agent said last (also: codex, or a name)
  python usertests/agents.py --read "" --hint site   pick by words of its folder or tab
  python usertests/agents.py --show "claude code"    bring its window up (changes only the view)
  python usertests/agents.py --say "tell codex to fix the tests"   which rule a sentence becomes (runs nothing)
Part 2, these CHANGE things (they use your Claude plan a little):
  python usertests/agents.py --start ~/some/folder --task "reply with the word ready" [--no-show] [--wait 120]
                                                     a new herdr tab + Claude Code session; with --wait, its answer
  python usertests/agents.py --send "use blue" --read "claude code"   a prompt to a running agent
  python usertests/agents.py --stop "claude code"    Escape to it (it keeps its session)
  python usertests/agents.py --close "" --hint ready close a job Jarvis started

Nothing here goes through the safety gate's read-back (that is the conversation's): run the part 2 options only
when you mean them. Needs herdr for jobs; Claude Code sessions in other terminals are found without it.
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
from jarvis.hands import herdr, tools  # noqa: E402
from usertests.harness import Report  # noqa: E402


def _wait(report: Report, seconds: float) -> None:
    """Wait for the agent used last to work and stop, then add its answer (what Jarvis would say)."""
    began, worked = time.monotonic(), False
    while time.monotonic() - began < seconds:
        time.sleep(2)
        state = next((a.status for a in agents.live() if agents.key(a) == agents.last_key()), None)
        worked = worked or state == "working"
        if state != "working" and (worked or state == "done" or time.monotonic() - began > 20):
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
    parser.add_argument("--hint", default="", help="words of the agent's folder or tab")
    parser.add_argument("--say", metavar="SENTENCE", help="which agent rule a sentence becomes (runs nothing)")
    parser.add_argument("--start", metavar="FOLDER", help="CHANGES: a new job in this folder (or project name)")
    parser.add_argument("--task", default="", help="the new job's first prompt")
    parser.add_argument("--no-show", action="store_true", help="--start without bringing herdr's window up")
    parser.add_argument("--wait", type=float, default=0, help="seconds to wait for the agent's answer")
    parser.add_argument("--send", metavar="TEXT", help="CHANGES: send this prompt to the agent given by --read")
    parser.add_argument("--stop", metavar="AGENT", help="CHANGES: Escape to this agent")
    parser.add_argument("--close", metavar="AGENT", help="CHANGES: close this job (only Jarvis's own)")
    args = parser.parse_args()
    report = Report("Coding agents (v1.34)", requires="herdr running for jobs; an agent open for --read/--show")
    if args.say is not None:
        report.details.append(f"{args.say!r} -> {rules.match(args.say)}")
        report.print()
        return 0
    if args.no_show:
        herdr.show = lambda agent: f"Not shown (--no-show): {agent.spoken} runs in herdr's {herdr.WORKSPACE} workspace."
    if args.start is not None:
        kind, given = "agent.start", {"project": args.start, "task": args.task}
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
        with report.timer(kind):
            said = registry.get(kind).run(given)
        if kind == "agent.list":
            for agent in agents.live():
                where = f"tab {agent.tab}" if agent.pane else f"pid {agent.pid}, a terminal"
                report.details.append(f"{agent.kind:8} {agent.status:8} {agent.folder}  ({where}) {agent.title}")
        report.details.append(f"Jarvis would say: {said}")
        if kind == "agent.read":
            report.details.append(f"spoken part: {agents.brief(said)[0]}")
        if args.wait and kind in ("agent.start", "agent.prompt"):
            _wait(report, args.wait)
    except tools.Unavailable as error:
        report.result, report.reason = "SKIP", str(error)
    except (LookupError, RuntimeError, ValueError) as error:
        report.fail(str(error))
    report.should_see = {"agent.list": "each agent with its state; the sentence Jarvis would speak",
                         "agent.read": "the agent's last answer only: no prompt box, no hints, no earlier exchanges",
                         "agent.show": "the agent's window in front",
                         "agent.start": "a new tab in herdr's jarvis workspace running the agent with your task",
                         "agent.prompt": "your words arriving in the agent", "agent.stop": "the agent stops its step",
                         "agent.close": "the job's tab gone"}[kind]
    report.next_step = "say \"what are my agents doing\" to Jarvis (Super+Z) after restarting it"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
