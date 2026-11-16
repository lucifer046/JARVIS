"""Voice loop check (v1.7): the whole thing, the way you'll use it — Super+Z, speak, Super+Z, hear the answer.

  python usertests/voice_loop.py          check the desktop pieces, then 3 guided turns with timings
  python usertests/voice_loop.py --setup  only check the desktop pieces (key, bar widget, overlay, daemon)

Needs Jarvis running (python run.py) and the desktop pieces installed (python setup.py --desktop).
Each turn is timed from the live events: key press -> listening -> what was heard -> first spoken words.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

from jarvis.ipc import socket as ipc  # noqa: E402
from usertests.harness import Report  # noqa: E402

TURNS = [  # (what to say, what should happen)
    ("open chrome on workspace two", "Jarvis repeats it back (the brain answers for real from v1.12)"),
    ("say that again", "a control word: Jarvis repeats its last answer, no model involved"),
    ("stop", "a control word: a short 'stop' sound, nothing spoken"),
]


def check_setup(report: Report) -> bool:
    """Is every desktop piece in place? Each missing one is reported with how to fix it."""
    checks = [
        ("Super+Z key in ~/.config/hypr/bindings.lua", setup.BIND_MARK in setup.HYPR_BINDINGS.read_text()
         if setup.HYPR_BINDINGS.exists() else False, "python setup.py --desktop"),
        ("bar widget jarvis.assistant enabled", " enabled " in _plugin_line(), "python setup.py --desktop"),
    ]
    try:
        status = ipc.request("status")
        checks.append(("Jarvis daemon running", True, ""))
        checks.append(("overlay + bar widget connected (listeners)", status["listeners"] >= 2,
                       "is the overlay on? python run.py ctl set companion.enabled true, then restart Jarvis"))
    except ConnectionError:
        checks.append(("Jarvis daemon running", False, "start it: python run.py"))
    ok = True
    for label, good, fix in checks:
        report.details.append(f"{'ok  ' if good else 'FAIL'} {label}" + ("" if good else f"  -> {fix}"))
        ok = ok and good
    if not ok:
        report.fail("some desktop pieces are missing (see the lines above)")
    return ok


def _plugin_line() -> str:
    """The `omarchy plugin list` line for the Jarvis widget ('' if it isn't there)."""
    listing = subprocess.run(["omarchy", "plugin", "list"], capture_output=True, text=True).stdout
    return next((line for line in listing.splitlines() if line.startswith("jarvis.assistant")), "")


def guided_turns(report: Report) -> None:
    """Ask for each turn, then time it from the events until Jarvis is idle again."""
    for number, (say, expect) in enumerate(TURNS, 1):
        print(f"\nTurn {number}: press Super+Z, say  »{say}«,  press Super+Z again.   ({expect})")
        marks, heard, spoken = {}, "", ""
        start = None
        try:
            for event in ipc.watch(timeout=45):
                kind = event["event"]
                if kind == "state" and event["state"] == "listening" and start is None:
                    start = time.perf_counter()
                    print("   listening…")
                elif start is None:
                    continue
                elapsed = round((time.perf_counter() - start) * 1000)
                if kind == "state" and event["state"] == "thinking" and "released" not in marks:
                    marks["released"] = elapsed
                elif kind == "heard":
                    heard = event["text"]
                    marks["heard"] = elapsed
                    print(f"   heard: {heard!r} via {event['engine'] or 'nothing'}")
                elif kind == "caption" and "spoken" not in marks:
                    spoken = event["text"]
                    marks["spoken"] = elapsed
                elif kind == "state" and event["state"] == "idle":
                    break
        except TimeoutError:
            report.details.append(f"turn {number}: timed out (no Super+Z?)")
            continue
        released = marks.get("released", 0)
        report.details.append(f"turn {number}: said {say!r} -> heard {heard!r} -> Jarvis {spoken!r}")
        if "heard" in marks:
            report.timings[f"turn {number}: release -> heard"] = marks["heard"] - released
        if "spoken" in marks:
            report.timings[f"turn {number}: release -> first words"] = marks["spoken"] - released


def main() -> int:
    """Check the pieces, then (unless --setup) run the guided turns."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--setup", action="store_true", help="only check that everything is installed")
    args = parser.parse_args()
    report = Report("The full voice loop with Super+Z", requires="Jarvis running + python setup.py --desktop")
    if check_setup(report) and not args.setup:
        guided_turns(report)
    report.should_see = "orb lights up on Super+Z; your words appear; Jarvis answers within ~1 s of the 2nd press"
    report.next_step = "if a turn is slow or misheard, run python usertests/stt.py to look at hearing alone"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
