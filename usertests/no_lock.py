"""No-lock mode check (D188, D321): the PC never locks by itself or sleeps while you are away. On Omarchy it turns
on Omarchy's own Stay awake (no screensaver, no automatic lock), with a systemd timer that turns it off at the end.

  python usertests/no_lock.py                read only: is No-lock on and until when, Omarchy's Stay awake and its
                                             end timer, your screensaver and lock times, the sleep blocks that run
                                             now, the screensaver, and which words turn it on and off
  python usertests/no_lock.py --dry-run      what turning it on WOULD do (nothing is changed)
  python usertests/no_lock.py --on 0.1       CHANGES: No-lock on for 0.1 hours (6 minutes), for real
  python usertests/no_lock.py --off          CHANGES: No-lock off
  python usertests/no_lock.py --wake 330     CHANGES: waits 330 s (leave the PC alone: the screensaver starts at
                                             5 minutes), then closes the screensaver the way Jarvis does

--on here has no end reminder (that comes when Jarvis turns it on: voice, the phone's tile or the web). The real way
to use it is the phone's No-lock tile or saying "turn on no lock".
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import json  # noqa: E402
import time  # noqa: E402
from datetime import datetime  # noqa: E402

from jarvis.brain.fastpath import rules  # noqa: E402
from jarvis.core import paths  # noqa: E402
from jarvis.hands import desktop, hyprland, system, tools  # noqa: E402
from usertests.harness import Report, temp_home  # noqa: E402

SHELL = Path.home() / ".config/omarchy/shell.json"


def _stay_awake(report: Report) -> None:
    """D321: Omarchy's Stay awake now, and the timer that turns it off at No-lock's end (read only)."""
    if not tools.have(system.STAY_AWAKE):
        report.details.append("Stay awake: not on Omarchy, so No-lock is the sleep block alone")
        return
    try:
        state = json.loads(tools.read([system.STAY_AWAKE, "status"]) or "{}")
    except (RuntimeError, ValueError) as error:
        report.fail(f"Omarchy's Stay awake can't be read: {error}")
        return
    report.details.append(f"Omarchy's Stay awake: {'on' if state.get('enabled') else 'off'}")
    timer = tools.read(["systemctl", "--user", "list-timers", f"{system.END_UNIT}.timer", "--no-pager",
                        "--no-legend"]) if tools.have("systemctl") else ""
    report.details.append(f"its end timer: {' '.join(timer.split()[:4]) if timer.strip() else 'none'}")


def main() -> None:
    """Report the parts of No-lock mode, or change it when asked."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="what turning it on would do")
    parser.add_argument("--on", type=float, metavar="HOURS", help="turn it on for real, for HOURS")
    parser.add_argument("--off", action="store_true", help="turn it off for real")
    parser.add_argument("--wake", type=float, metavar="SECONDS", help="wait, then close the screensaver")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = Report("No-lock mode: no automatic lock, no sleep, the screensaver closed when Jarvis needs the screen",
                    requires="Omarchy (its Stay awake switch), systemd-inhibit")
    with temp_home():
        paths.ensure()  # the throw-away Jarvis folder's data folder (the end reminder is saved there)
        # 1. what was asked for (the only parts that change anything)
        if args.dry_run:
            tools.DRY_RUN = []
            system.set_no_lock(True, 4)
            report.details += [f"would: {line}" for line in tools.DRY_RUN]
            tools.DRY_RUN = None
        if args.on is not None:
            with report.timer("turn on"):
                system.set_no_lock(True, args.on)
        if args.off:
            with report.timer("turn off"):
                system.set_no_lock(False)
        if args.wake is not None:
            print(f"Waiting {args.wake:g} s: leave the PC alone so the screensaver can start …")
            time.sleep(args.wake)
            with report.timer("close the screensaver"):
                closed = desktop.wake_screen()
            report.details.append("screensaver: closed" if closed else "screensaver: wasn't up (or the PC is locked)")
        # 2. the state now
        until = system.no_lock_until()
        report.details.append(f"No-lock: on until {datetime.fromtimestamp(until):%H:%M}" if until else "No-lock: off")
        try:
            idle = json.loads(SHELL.read_text()).get("idle", {})
            report.details.append(f"your idle times: screensaver {idle.get('screensaver')} s, "
                                  f"lock {idle.get('lock')} s (0 = never by itself)")
        except (OSError, ValueError):
            report.details.append(f"idle times: {SHELL} can't be read")
        _stay_awake(report)
        blocks = tools.read(["systemd-inhibit", "--list", "--no-pager"]) if tools.have("systemd-inhibit") else ""
        report.details.append("sleep blocks by Jarvis: " + (
            "; ".join(" ".join(line.split()) for line in blocks.splitlines() if "Jarvis" in line)
            or "none"))
        try:
            report.details.append(f"screensaver up now: {'yes' if hyprland._screensavers() else 'no'}")
        except (tools.Unavailable, RuntimeError):
            report.details.append("screensaver up now: Hyprland can't be reached")
        # 3. the words
        for words in ("turn on no lock", "no lock mode off"):
            report.details.append(f'"{words}" -> {rules.match(words)}')
    report.should_see = ("with --on: 'on until …', Stay awake on with its end timer, and one sleep block; after "
                         "--off: Stay awake back as it was, no timer, no block")
    report.next_step = "On the phone, tap No-lock on Home, then lock nothing and leave the PC for over 5 minutes."
    report.print(args.json)


if __name__ == "__main__":
    main()
