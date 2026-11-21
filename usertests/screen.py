"""Screen reading check (v1.11): OCR of the focused window, finding a phrase, clicking it.

  python usertests/screen.py                   focus a window within 3 s; shows timings and what was read
  python usertests/screen.py --find "Save"     also shows where "Save" is (nothing is clicked)
  python usertests/screen.py --click "Save"    clicks it for real, through the safety gate (may ask you)
  python usertests/screen.py --wait 0          read the window that is focused now (this terminal)
  python usertests/screen.py --look "click the Join now button"
                                               v1.30: ONE screen-agent look (a picture to Claude, Haiku): prints
                                               the step and the screen point, clicks nothing
  python usertests/screen.py --look "…" --glide   also glides the pointer to that point (no click)
  python usertests/screen.py --agent "click the Join now button"
                                               the whole screen-agent loop for real, through the safety gate
                                               (clicks; a risky click asks you here first)

The text read stays in this terminal; the pictures are deleted straight after reading.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import time  # noqa: E402

from jarvis.actions import screen  # noqa: E402, F401  (registers the screen actions)
from jarvis.actions.gate import Gate  # noqa: E402
from jarvis.actions.registry import Action  # noqa: E402
from jarvis.core import config, paths  # noqa: E402
from jarvis.hands import hyprland, tools  # noqa: E402
from jarvis.hands import screen as hands_screen  # noqa: E402
from usertests.harness import Report, temp_home  # noqa: E402


async def click(report: Report, phrase: str) -> None:
    """Click the phrase through the real gate; a risky word asks you here first."""
    gate = Gate()
    window = hyprland.active()
    args = {"text": phrase, "address": window.address if window else "", "title": window.title[:40] if window else ""}
    outcome = await gate.submit(Action("screen.click", args, "cli"))
    if outcome.status == "asked":
        question = f"   Jarvis asks: {outcome.message} [y/N] "
        answer = await asyncio.get_running_loop().run_in_executor(None, input, question)
        outcome = (await gate.answer(outcome.token, answer.strip().lower().startswith("y"), "cli"))[0]
    report.details.append(f"click {phrase!r} -> {outcome.status}: {outcome.message}")
    if outcome.status == "failed":
        report.fail(outcome.message)


async def look(report: Report, goal: str, glide: bool) -> None:
    """v1.30: one look (timed): the picture, Claude's step, and where on screen it would click."""
    from jarvis.services import screen_agent

    _monitor, shown = hands_screen.screen_windows()
    if private := hands_screen.private_window(shown):
        report.fail(f"a private window is on screen ({private}): nothing is sent")
        return
    with report.timer("whole-screen picture"):
        shot = hands_screen.screen_shot()
    report.details.append(f"picture {round(shot.w * shot.scale)}x{round(shot.h * shot.scale)} px, "
                          f"{len(shot.image) // 1024} KB, scale {shot.scale:.2f}")
    with report.timer("one look (Haiku)"):
        step = await screen_agent.locate(shot, goal, [], hard=False)
    report.details.append(f"step: {step.do} {step.label!r} {step.text!r} {step.key!r}  why: {step.why}")
    if step.do == "click":
        x, y = shot.to_screen(step.x, step.y)
        report.details.append(f"would click at screen {x}, {y}")
        if glide:
            from jarvis.hands import keymouse

            keymouse.glide(x, y)


async def agent(report: Report, goal: str) -> None:
    """v1.30: the whole loop through a real gate; a question is answered in this terminal."""
    from types import SimpleNamespace

    from jarvis.actions import screen as _screen_actions  # noqa: F401  (registers screen.point)
    from jarvis.services import screen_agent

    screen_agent.ALLOWED["yes"] = True  # you started this test: that is your yes to the pictures
    conv = SimpleNamespace(gate=Gate())

    async def report_outcome(outcome):
        report.details.append(f"  -> {outcome.status}: {outcome.message}")
    conv.report = report_outcome
    with report.timer("screen agent, whole task"):
        outcome = await screen_agent.run(conv, goal, "cli")
        if outcome.status == "asked":
            answer = await asyncio.get_running_loop().run_in_executor(None, input, f"   {outcome.message} [y/N] ")
            outcome = (await conv.gate.answer(outcome.token, answer.strip().lower().startswith("y"), "cli"))[0]
    report.details.append(f"agent {goal!r} -> {outcome.status}: {outcome.message}")
    if outcome.status == "failed":
        report.fail(outcome.message)


def main() -> int:
    """Wait for you to focus a window, read it, then find or click a phrase if asked."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--find", help="show where this phrase is")
    parser.add_argument("--click", help="click this phrase for real (through the gate)")
    parser.add_argument("--wait", type=float, default=3, help="seconds to focus another window first")
    parser.add_argument("--look", help="v1.30: one screen-agent look for this goal (clicks nothing)")
    parser.add_argument("--glide", action="store_true", help="with --look: glide the pointer to the point")
    parser.add_argument("--agent", help="v1.30: run the screen agent for this goal, for real")
    args = parser.parse_args()
    report = Report("Read the focused window with OCR (v1.11)", requires="Hyprland, grim, tesseract")
    if hyprland.socket_path() is None:
        report.result, report.reason = "SKIP", "not in a Hyprland session"
        report.print()
        return 0
    if args.wait:
        print(f"Focus the window to read … {args.wait:g} s")
        time.sleep(args.wait)
    with temp_home():
        paths.ensure()
        config.write_default_file()
        try:
            with report.timer("screenshot + OCR"):
                words, title = hands_screen.read_window()
        except tools.Unavailable as error:
            report.result, report.reason = "SKIP", str(error)
            report.print()
            return 0
        lines = hands_screen.lines(words)
        report.details.append(f"window {title[:50]!r}: {len(words)} words on {len(lines)} lines")
        report.details.extend(f"  | {line[:100]}" for line in lines[:12])
        if not words:
            report.fail("no text read")
        if args.find:
            with report.timer(f"find {args.find!r}"):
                points = hands_screen.find(words, args.find)
            report.details.append(f"{args.find!r} found at {points or 'nowhere'}")
        if args.click:
            asyncio.run(click(report, args.click))
        if args.look:
            asyncio.run(look(report, args.look, args.glide))
        if args.agent:
            asyncio.run(agent(report, args.agent))
    report.should_see = "the window's text, in reading order; OCR takes about 0.5-1 s"
    report.next_step = "try --find with a button name, then say \"click <button>\" with Super+Z"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
