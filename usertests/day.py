"""The day at the PC check (v1.35, D183): what the window in front counts as, today's work and study time, and the
work limit, on your real desktop and Chrome. Read only: nothing is counted, said, closed or changed.

  python usertests/day.py                     one look: work / study / other, the Chrome profile, how long it took;
                                              today's numbers from your ~/.jarvis
  python usertests/day.py --watch 5           a look every 30 s for 5 minutes (switch windows and profiles meanwhile)
  python usertests/day.py --put-away          which windows "put my work away" would close and which tabs it keeps
  python usertests/day.py --lines break       Jarvis's written lines for one kind (warn, limit, again, welcome, break,
                                              late, failing)
  python usertests/day.py --say "give me twenty more minutes"   which rule a sentence becomes (runs nothing)

Needs Hyprland, and Chrome with the Open Browser Use extension for telling profiles apart.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import time  # noqa: E402

from jarvis.actions import builtin, day  # noqa: E402, F401  (builtin registers jarvis.setting)
from jarvis.brain.fastpath import rules  # noqa: E402
from jarvis.services import proactive  # noqa: E402
from usertests.harness import Report  # noqa: E402


def one_look(report: Report) -> None:
    """What the window in front counts as, and how long the look took (a fresh lookup, not the cached one)."""
    day.forget_loaded()
    with report.timer("look (Hyprland + Chrome tabs)"):
        seen = day.look()
    with report.timer("look again (same window)"):
        day.look()
    report.details.append(f"in front: {seen.kind:<6} app {seen.app or '-'}  profile {seen.profile or '-'}  "
                          f"title {seen.key[1][:60] if seen.key else '-'}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--watch", type=float, metavar="MINUTES", help="look every 30 s for this long")
    parser.add_argument("--put-away", action="store_true", help="what putting the work away would close and keep")
    parser.add_argument("--lines", metavar="KIND", help="Jarvis's written lines for one kind")
    parser.add_argument("--say", metavar="WORDS", help="which rule a sentence becomes")
    args = parser.parse_args()
    report = Report("The day at the PC: work, study and the work limit (read only)",
                    requires="Hyprland; Chrome with Open Browser Use for the profiles")
    try:
        if args.say:
            report.details.append(f"{args.say!r} -> {rules.match(args.say)}")
        elif args.lines:
            watch, now = proactive.Watch(), time.time()
            facts = {"limit": "3 hours", "due": " Next up: DBMS exam, on Friday.", "over": "40 minutes",
                     "news": " While you were away, 2 messages came in, on WhatsApp.", "span": "1 hour 30 minutes",
                     "clock": "one", "n": 3, "what": "open an app"}
            for _ in proactive.LINES[args.lines]:
                report.details.append(proactive._line(watch, args.lines, now, **facts))
        elif args.put_away:
            windows = day._work_windows()
            report.details.append(f"would close {len(windows)} window(s): " + "; ".join(w.title[:50] for w in windows))
            for directory, pages in day._work_tabs({}).items():
                report.details.append(f"would keep {len(pages)} tab(s) of {directory}: "
                                      + "; ".join(p["title"][:30] for p in pages[:8]))
        elif args.watch:
            end = time.monotonic() + args.watch * 60
            while time.monotonic() < end:
                seen = day.look()
                print(f"{time.strftime('%H:%M:%S')}  {seen.kind:<6} {seen.app:<18} {seen.profile or '-':<10} "
                      f"{seen.key[1][:50] if seen.key else ''}", flush=True)
                time.sleep(proactive.TICK_S)
        else:
            one_look(report)
        status = day.status()
        report.details.append(f"today: work {day.spoken(status['work_s'])}, study {day.spoken(status['study_s'])}, "
                              f"other {day.spoken(status['other_s'])}; limit {day.spoken(status['limit_s'])} "
                              f"({'on' if status['on'] else 'off'}{', reached' if status['reached'] else ''})")
    except Exception as error:  # Hyprland or Chrome not reachable: say so
        report.fail(str(error))
    report.should_see = ("your Work profile's window as 'work', WhatsApp as 'other', a Study window as 'study'; "
                         "a look in a few ms")
    report.next_step = "restart Jarvis (python run.py restart), switch the limit on: say \"turn on the work limit\""
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    raise SystemExit(main())
