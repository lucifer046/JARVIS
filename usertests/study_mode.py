"""The study mode check (v1.37, D203): what study mode would make of the window in front, on your real desktop.
Read only: no session is started, nothing is said, hidden or closed.

  python usertests/study_mode.py                  one look: study, drift or neutral, and the name Jarvis would say
  python usertests/study_mode.py --watch 20       a look every 30 s for 20 minutes, as a pretend session: when each
                                                  warning would come and when the window would be put away
  python usertests/study_mode.py --say "give me a ten minute break"   which rule a sentence becomes (runs nothing)
  python usertests/study_mode.py --lines          Jarvis's warning lines, first to last

Needs Hyprland, and Chrome with the Open Browser Use extension for telling profiles apart.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import time  # noqa: E402

from jarvis.actions import day, study_mode  # noqa: E402
from jarvis.brain.fastpath import control, rules  # noqa: E402
from jarvis.services import study_push  # noqa: E402
from usertests.harness import Report  # noqa: E402

TICK_S = 30  # the watcher's own pace (services/proactive.py)


def one_look(report: Report, session: dict, now: float) -> None:
    """What the window in front counts as in a session, and what the pretend session would do now."""
    day.forget_loaded()
    with report.timer("look (Hyprland + Chrome tabs)"):
        seen = day.look()
    kind = study_mode.counts_as(seen, session)
    found = study_mode.step(session, seen, kind, now)  # the pretend session in memory: nothing is saved
    report.details.append(f"{time.strftime('%H:%M:%S')}  {kind:<7} \"{study_mode.label(seen)}\"  "
                          f"({seen.kind}, {seen.app or '-'}, {seen.profile or '-'})  -> {found or 'nothing'}")


def main() -> int:
    """Parse options, then look once, watch, show a rule or the lines."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--watch", type=float, metavar="MINUTES", help="a look every 30 s for this long")
    parser.add_argument("--say", metavar="WORDS", help="which rule a sentence becomes")
    parser.add_argument("--lines", action="store_true", help="the warning lines")
    args = parser.parse_args()
    report = Report("Study mode: study or drift (read only)",
                    requires="Hyprland; Chrome with Open Browser Use for the profiles")
    try:
        if args.say:
            report.details.append(f"{args.say!r} -> {rules.match(control.normalise(args.say))}")
        elif args.lines:
            for count, lines in study_push.WARNINGS.items():
                report.details += [f"warning {count}: {line}" for line in lines]
            report.details.append(f"break over: {study_push.BREAK_OVER}")
        else:
            session = {"drift": {}, "allowed": [], "warnings": 0}
            start = time.time()
            one_look(report, session, start)
            while args.watch and time.time() - start < args.watch * 60:
                time.sleep(TICK_S)
                one_look(report, session, time.time())
                print(report.details[-1], flush=True)  # watching live: each look as it comes
    except Exception as error:  # Hyprland or Chrome not reachable: say so
        report.fail(str(error))
    report.should_see = ("a Study window, a lecture or a PDF as 'study'; YouTube or a game as 'drift'; Jarvis's panel "
                         "as 'neutral'; with --watch, a warning at 2, 7 and 12 minutes and 'close' at 15")
    report.next_step = "restart Jarvis (python run.py restart), then say \"study mode for two hours\""
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
