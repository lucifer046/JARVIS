"""Screen-share check (v1.21): can sharing work here, and try it in a real call.

  python usertests/share.py                    dry check: portal, environment, Chrome flags, picker helper, call
                                               tab (changes nothing)
  python usertests/share.py --live             share your entire screen in the open call (Meet first), through the
                                               real gate (it asks you), then stop after 5 s
  python usertests/share.py --live --window "LM Studio"     the same with one window
  python usertests/share.py --trace            the last attempt, step by step

Join a call in Chrome first (a test Meet with yourself is fine). The acceptance test in screen-share.md §7 is 10
shares over 3 days; this file is how each one is run and timed.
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

from jarvis.actions import share  # noqa: E402, F401  (registers the share actions)
from jarvis.actions.gate import Gate  # noqa: E402
from jarvis.actions.registry import Action  # noqa: E402
from jarvis.browser import obu  # noqa: E402
from jarvis.browser import share as web  # noqa: E402
from jarvis.core import paths  # noqa: E402
from usertests.harness import Report  # noqa: E402


async def submit(report: Report, gate: Gate, kind: str, args: dict, label: str) -> str:
    """One action through the real gate (answering its question here), timed."""
    start = time.perf_counter()
    outcome = await gate.submit(Action(kind, args, "cli"))
    if outcome.status == "asked":
        answer = await asyncio.get_running_loop().run_in_executor(None, input, f"Jarvis asks: {outcome.message} [y/N] ")
        outcomes = await gate.answer(outcome.token, answer.strip().lower() in ("y", "yes"), "cli")
        outcome = outcomes[-1] if outcomes else outcome
    report.timings[label] = round((time.perf_counter() - start) * 1000, 1)
    print(f"{label}: {outcome.status}: {outcome.message}")
    if outcome.status not in ("done", "asked"):
        report.fail(f"{label}: {outcome.message}")
    return outcome.status


async def live(args, report: Report) -> None:
    """Share, wait 5 s, stop."""
    gate = Gate()
    given = {"surface": "window", "app": args.window} if args.window else {"surface": "screen"}
    if await submit(report, gate, "share.start", given, "share") == "done":
        await asyncio.sleep(5)
        await submit(report, gate, "share.stop", {}, "stop")


def main() -> int:
    """Parse options, run, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="really share in the open call (asks first)")
    parser.add_argument("--window", help="with --live: share this app's window instead of the screen")
    parser.add_argument("--trace", action="store_true", help="print the last attempt's trace")
    args = parser.parse_args()
    report = Report("Screen sharing in a call", requires="Chrome with Open Browser Use, a call tab for --live")
    if args.trace:
        file = paths.folder("logs") / "share-trace.json"
        steps = json.loads(file.read_text())["steps"] if file.exists() else []
        for step in steps:
            print(f"{step['t']:6.2f} s  {step['state']:<9} {step['note']}")
        report.details.append(f"{len(steps)} steps in the last trace")
    elif args.live:
        asyncio.run(live(args, report))
    else:
        report.details.append(f"picker helper: {web.picker_status()} (python run.py share setup)")
        report.details += [f"problem: {p}" for p in web.precheck()] or ["portal, environment and Chrome look right"]
        try:
            calls = web.call_tabs()
            report.details.append(f"call tabs: {[(c[0], c[3]) for c in calls] or 'none open'}")
        except obu.Unavailable as error:
            report.details.append(f"call tabs: unavailable ({error})")
    report.should_see = "no problems listed; with --live, 'You're sharing your entire screen' within ~10 s"
    report.next_step = "python run.py share setup (so Jarvis picks the screen itself), then --live in a test call"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
