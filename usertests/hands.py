"""Desktop control check (v1.10): families A–G, from spoken sentence to action, through the real gate.

  python usertests/hands.py                  dry run: each sentence -> rule -> gate decision -> the exact
                                             commands it WOULD run (reads are real, nothing changes)
  python usertests/hands.py --live           run the safe, reversible checks for real, then undo each one
  python usertests/hands.py --live --family C        only one family (A apps/windows, B input, C media,
                                                     D connectivity, E power, F timers, G questions)
  python usertests/hands.py --say "turn it up"       how one sentence is understood (nothing runs)

Live mode never turns Wi-Fi or Bluetooth off, never locks, sleeps or shuts down, and never types:
those are shown in the dry run only. What it does change (a workspace, a window maximize, the
clipboard, do-not-disturb …) is undone straight away. Uses a throw-away data folder.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import time  # noqa: E402

from jarvis.actions import desktop, policy, registry, system  # noqa: E402, F401  (importing registers them)
from jarvis.actions.gate import Gate  # noqa: E402
from jarvis.actions.registry import Action  # noqa: E402
from jarvis.brain.fastpath import rules  # noqa: E402
from jarvis.core import config, paths  # noqa: E402
from jarvis.hands import desktop as hands_desktop  # noqa: E402
from jarvis.hands import system as hands_system  # noqa: E402
from jarvis.hands import timers, tools  # noqa: E402
from usertests.harness import Report, temp_home  # noqa: E402

# family -> sentences for the dry run (each one must be understood by a T0 rule)
SENTENCES = {
    "A": ["open files", "switch to vs code", "work space five", "park space 3", "move this to an empty workspace",
          "maximize", "close this window", "what's open"],
    "B": ["type hello world", "press ctrl shift t", "copy", "double click", "scroll down"],
    "C": ["pause", "next song", "what's playing", "volume 40", "turn it up", "mute the mic", "brighter",
          "turn on night light", "do not disturb on", "clear notifications"],
    "D": ["turn off wi-fi", "wifi on", "enable bluetooth", "which wifi am i on"],
    "E": ["lock the screen", "shut down", "shut down the computer", "restart the laptop", "switch to balanced mode"],
    "F": ["set a timer for 10 minutes", "remind me at 9 pm to call Mom", "what timers do i have", "cancel all timers"],
    "G": ["what's my battery", "cpu temperature", "how much memory am i using", "free space", "what's my ip",
          "what's using my cpu", "what time is it"],
}

# family -> live checks: (kind, args). Only reversible or read-only ones; each change is undone after.
LIVE = {
    "A": [("windows.list", {}), ("workspace.go", {"number": "empty"}), ("window.state", {"op": "maximize"})],
    "B": [("clipboard.copy", {"text": "Jarvis usertest"}), ("input.keys", {"keys": "shift"}),
          ("mouse.scroll", {"direction": "down", "steps": 1})],
    "C": [("media.playing", {}), ("volume.set", {"level": "+0"}), ("brightness.set", {"level": "+0"}),
          ("dnd.set", {"on": True})],
    "D": [("device.info", {"topic": "wifi"}), ("device.info", {"topic": "bluetooth"})],
    "E": [("device.info", {"topic": "power_profile"}), ("power.profile", {"name": "current"})],
    "F": [("timer.set", {"due": "soon", "text": "usertest"}), ("timer.list", {})],
    "G": [("device.info", {"topic": topic}) for topic in hands_system.TOPICS],
}


def understand(sentence: str) -> str:
    """One line: sentence -> rule -> policy decision at your level."""
    start = time.perf_counter()
    found = rules.match(sentence)
    ms = (time.perf_counter() - start) * 1000
    if found is None:
        return f"{sentence!r:<40} -> not a rule ({ms:.2f} ms)"
    kind, args = found
    if kind == "say":
        return f"{sentence!r:<40} -> reply: {args['text']} ({ms:.2f} ms)"
    spec = registry.get(kind)
    verdict = policy.classify(Action(kind, args, "voice"), spec, str(config.get("safety.level")))
    shown = {k: v for k, v in args.items() if k != "due"}
    return f"{sentence!r:<40} -> {kind} {shown} [{verdict.decision}] ({ms:.2f} ms)"


def dry_run(report: Report, families: list[str]) -> None:
    """Every sentence: what it means, and the exact commands its action would run."""
    tools.DRY_RUN = []
    try:
        for family in families:
            report.details.append(f"--- family {family}")
            for sentence in SENTENCES[family]:
                report.details.append(understand(sentence))
                found = rules.match(sentence)
                if not found or found[0] == "say":
                    if found is None:
                        report.fail(f"{sentence!r} wasn't understood")
                    continue
                tools.DRY_RUN.clear()
                try:
                    registry.get(found[0]).run(dict(found[1]))
                    lines = [f"would run: {c}" for c in tools.DRY_RUN] or ["reads only, changes nothing"]
                except tools.Unavailable as error:
                    lines = [f"unavailable: {error}"]
                except Exception as error:  # e.g. "no media player is open": shown, not a failure
                    lines = [f"would fail: {error}"]
                report.details.extend(f"{'':<44}   {line}" for line in lines)
    finally:
        tools.DRY_RUN = None


async def live(report: Report, families: list[str]) -> None:
    """The safe checks for real, through the gate; each change is undone and the undo checked."""
    gate = Gate()
    fired: list = []
    timers.ON_DUE[:] = [fired.append]
    timers.start()
    for family in families:
        report.details.append(f"--- family {family}")
        for kind, args in LIVE[family]:
            args = dict(args)
            if kind == "timer.set":
                args["due"] = time.time() + 2
            if kind == "power.profile":
                args["name"] = hands_system.power_profile()  # set it to what it already is
            start = time.perf_counter()
            outcome = await gate.submit(Action(kind, args, "cli"))
            report.timings[f"{kind} {args.get('topic', args.get('op', ''))}".strip()] = \
                round((time.perf_counter() - start) * 1000, 1)
            report.details.append(f"{kind:<22} -> {outcome.status:<6} {outcome.message[:100]}")
            if outcome.status not in ("done",) and "no media player" not in outcome.message:
                report.fail(f"{kind}: {outcome.message}")
            if registry.get(kind).undo and outcome.status == "done":
                undone = await gate.undo()
                report.details.append(f"{'':<22}    undo -> {undone.status}: {undone.message[:80]}")
                if undone.status != "done":
                    report.fail(f"undo of {kind}: {undone.message}")
    if "F" in families:
        timers.add(time.time() + 1, "usertest")
        ok = await asyncio.get_running_loop().run_in_executor(None, tools.wait_for, lambda: fired, 4)
        report.details.append(f"timer due -> {'fired: ' + fired[0].words() if ok else 'did NOT fire'}")
        if not ok:
            report.fail("a 1-second timer didn't fire")
    timers.stop()


def main() -> int:
    """Parse options, then explain one sentence, do the dry run, or do the live checks."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--live", action="store_true", help="run the safe, reversible checks for real")
    parser.add_argument("--family", choices=list(SENTENCES), help="only this family")
    parser.add_argument("--say", help="show how one sentence is understood (nothing runs)")
    args = parser.parse_args()
    families = [args.family] if args.family else list(SENTENCES)
    report = Report("Desktop control, families A–G (v1.10)", requires="Hyprland session; live mode changes "
                    "a workspace, a window, the clipboard and do-not-disturb, then undoes each")
    if not hands_desktop.available():
        report.result, report.reason = "SKIP", "not in a Hyprland session"
        report.print()
        return 0
    with temp_home():
        paths.ensure()
        config.write_default_file()
        if args.say:
            report.details.append(understand(args.say))
        elif args.live:
            asyncio.run(live(report, families))
        else:
            dry_run(report, families)
    report.should_see = ("dry run: every sentence mapped to an action and its commands; live: each check 'done' "
                         "and its undo 'done' (your screen flicks to an empty workspace and back)")
    report.next_step = "run with --live, then try the sentences by voice (Super+Z)"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
