"""Learning and conversation check (v1.13): learned fast path, follow-ups, dictation formatting, replay.

  python usertests/learning.py                     learned fast path in a throw-away folder + timings
  python usertests/learning.py --format "hello comma world full stop"   how dictation would type it
  python usertests/learning.py --follow-up         what "close it" would mean right now (nothing is closed)
  python usertests/learning.py --show --real-data  what Jarvis has learned from you (read-only)

Nothing on your computer is changed: no window is closed and nothing is typed. The live checks
(saying "start dictation", "why did you do that?", "that was wrong") are listed at the end.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import time  # noqa: E402

from usertests.harness import Report, temp_home  # noqa: E402

SPEED = ("jarvis.setting", {"key": "voice.speed", "value": 1.2})


def check_learning(report: Report) -> None:
    """Teach one sentence three times, use it, block it — and time the lookup (it must stay under 1 ms)."""
    from jarvis.brain import orchestrator
    from jarvis.brain.fastpath import learned
    from jarvis.services import conversation  # noqa: F401  (registers the actions)

    for count in range(1, 4):
        row = orchestrator.learn("make your voice quicker", *SPEED)
        report.details.append(f"seen {count}x -> {'learned' if row['learned'] else 'still learning'}")
    orchestrator.decide("make your voice quicker")  # the first call warms the rules and reads the table once
    start = time.perf_counter()
    learned.match("make your voice quicker")
    report.timings["learned lookup"] = round((time.perf_counter() - start) * 1000, 3)
    start = time.perf_counter()
    decision = orchestrator.decide("make your voice quicker")
    report.timings["whole decide (rules first)"] = round((time.perf_counter() - start) * 1000, 3)
    if decision.tier != "learned":
        report.fail(f"expected the learned fast path, got {decision.tier}")
    orchestrator.learned_block("make your voice quicker")
    if orchestrator.decide("make your voice quicker").tier == "learned":
        report.fail("a blocked sentence was still answered from the fast path")
    for text, kind, args in (("close it", "workspace.go", {"number": "3"}),
                             ("shut down the pc", "power.action", {"op": "shutdown"})):
        if orchestrator.learn(text, kind, args) is not None:
            report.fail(f"{text!r} should never be learned")
    report.details.append("blocked sentence and risky/pointing sentences: never learned (ok)")


def show_learned(report: Report) -> None:
    """Print the learned table, the corrections and the keyterm order from your data (read-only)."""
    from jarvis.brain import orchestrator
    from jarvis.services import history
    from jarvis.stt import repair

    for row in orchestrator.learned_entries():
        state = "blocked" if row["blocked"] else "learned" if row["learned"] else f"{row['hits']}/{row['needed']}"
        report.details.append(f"{state:>8}  \"{row['sentence']}\" -> {row['kind']} {row['args']} used {row['uses']}x")
    for fix in history.corrections(10):
        report.details.append(f"correction: {fix.get('heard')!r} -> {fix.get('meant')!r}")
    report.details.append("keyterms first: " + ", ".join(repair.keyterms()[:10]))


def show_follow_up(report: Report) -> None:
    """What "close it" / "close this" would act on right now (read-only: decide only)."""
    from jarvis.brain import orchestrator

    for text in ("close this", "close it", "move it to workspace 9"):
        decision = orchestrator.decide(text)
        report.details.append(f"{text!r:28} -> {decision.tier} {decision.action} {decision.args}")
    report.details.append("(Jarvis hasn't acted on anything in this process, so 'it' = the focused window here)")


def main() -> int:
    """Parse options and run the chosen check."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--format", metavar="TEXT", help="show how dictation would type TEXT")
    parser.add_argument("--follow-up", action="store_true", help="what 'close it' means right now")
    parser.add_argument("--show", action="store_true", help="show what was learned (use with --real-data)")
    parser.add_argument("--real-data", action="store_true", help="use your real ~/.jarvis (read-only here)")
    args = parser.parse_args()
    report = Report("Learning and conversation (v1.13)", requires="nothing (--follow-up: Hyprland)")
    with temp_home(args.real_data):
        from jarvis.core import config, paths

        paths.ensure()
        config.write_default_file()
        if args.format is not None:
            from jarvis.services import dictation

            report.details.append(repr(dictation.format_text(args.format, True)))
        elif args.follow_up:
            show_follow_up(report)
        elif args.show:
            show_learned(report)
        else:
            check_learning(report)
    report.should_see = ("learned after 3x; lookup well under 1 ms (whole decide ~1-2 ms); "
                         "blocked and risky sentences never learned")
    report.next_step = ("start Jarvis, then by voice: 'start dictation' in a text editor, speak, 'stop dictation'; "
                        "'open <app>' then 'close it'; 'why did you do that?'; 'that was wrong'; "
                        "then open the History and Memory pages (python run.py ui)")
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
