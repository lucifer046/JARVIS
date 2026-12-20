"""The proactive mind check (v1.47, D325): the situation report the mind is given, from your real desktop and
~/.jarvis, and (with --ask) what it would decide about it. Read only: nothing is said, offered, done or saved.

  python usertests/mind.py                one report, as the mind would get it now (the window in front, today, the
                                          machine, agents, messages, what is ahead, patterns), with how long it took
  python usertests/mind.py --ask          the same report sent to Claude with the mind's prompt but NO tools (a dry
                                          run: it can only answer), and the decision it would make: what it would
                                          say, offer, show, when it would look again, and why
  python usertests/mind.py --event "the user came back after 40 minutes away"   add an event to the report first
  python usertests/mind.py --notes        the mind's own notes about you and its recent lines with your reactions

--ask uses your Claude plan (one Sonnet or Haiku request, as proactive.model says). Needs Hyprland for the window in
front; a part that can't be read says "unavailable" in the report.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402

from jarvis.actions import builtin, day  # noqa: E402, F401  (builtin registers the actions the report names)
from jarvis.brain import orchestrator  # noqa: E402
from jarvis.brain.claude import prompts  # noqa: E402
from jarvis.core import config  # noqa: E402
from jarvis.services import mind, senses  # noqa: E402
from usertests.harness import Report  # noqa: E402


def build_report(events: list[str]) -> str:
    """The report for one look now: the window in front, you counted as here, the mind's saved lines and notes."""
    saved = mind.load()
    now = time.time()
    look = senses.Look(now=now, here=True, seen=day.look(), moment="", away_since=None,
                       present_since=float(day.today().get("active_from") or now), left=(), events=events, held=[],
                       questions=[], lately=mind._with_reactions(saved["lately"], now),
                       since=float(saved["looks"].get("at") or 0))
    return senses.report(look)


def ask(report: Report, text: str) -> None:
    """Send the report to Claude with the mind's prompt and no tools, and show the decision (nothing is carried out)."""
    model = "haiku" if config.get("proactive.model") == "haiku" else "sonnet"
    message = f"<report>\n{text}\n</report>\n\nYour notes about the user:\n{mind.load()['notes'] or '(none yet)'}"
    with report.timer(f"one decision ({model}, no tools)"):
        reply = asyncio.run(orchestrator.ask_once(prompts.mind_prompt(), message, model=model))
    decision = mind.parse(reply)
    if not decision:
        report.fail("no decision found at the end of the reply")
        report.details.append(reply[-600:])
        return
    report.details.append("decision: " + json.dumps(decision, indent=1, ensure_ascii=False))
    for call in (decision.get("offer") or {}).get("calls") or []:
        kind = str(call.get("tool", ""))
        report.details.append(f"  its offer would call {kind}: asked first, never done by itself here")


def main() -> None:
    """Parse the flags and print one report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ask", action="store_true", help="what the mind would decide (one request, no tools)")
    parser.add_argument("--event", action="append", default=[], metavar="TEXT", help="an event to add to the report")
    parser.add_argument("--notes", action="store_true", help="the mind's notes and recent lines")
    args = parser.parse_args()
    report = Report("the proactive mind's report" + (" and its decision" if args.ask else ""),
                    requires="Hyprland" + ("; the claude command and your plan" if args.ask else ""))
    try:
        if args.notes:
            saved = mind.load()
            report.details.append("notes: " + (saved["notes"] or "(none yet)"))
            for line in mind._with_reactions(saved["lately"], time.time()):
                report.details.append(f"  {time.strftime('%d %b %H:%M', time.localtime(line['at']))} {line['text']}"
                                      f" -> {line['reaction'] or 'waiting'}")
            report.details.append(f"looks today: {mind._looks_today(saved)} of {config.get('proactive.max_looks')}")
        else:
            with report.timer("build the report"):
                text = build_report(args.event)
            report.details += text.splitlines()
            if args.ask:
                ask(report, text)
    except Exception as error:  # no Hyprland, no CLI, a usage limit: said plainly
        report.fail(str(error))
    report.should_see = ("the window in front, today's work and study, the machine, agents and what is ahead, each "
                         "under its heading; with --ask a decision that is usually to say nothing")
    report.next_step = ("switch it on in Settings, Day (Looking after you by itself) and watch jarvis.log for "
                        "'mind looked'")
    report.print()


if __name__ == "__main__":
    main()
