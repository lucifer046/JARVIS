"""No-lock mode check (D188): the PC never locks by itself or sleeps while you are away; the screensaver still runs
and Jarvis closes it when it needs the screen.

  python usertests/no_lock.py                read only: is No-lock on and until when, is the guard in your idle
                                             plugin (and does it skip the lock, tried with a pretend flag in a
                                             throw-away folder), your screensaver and lock times, the sleep blocks
                                             that run now, the screensaver, and which words turn it on and off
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
import re  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402
from datetime import datetime  # noqa: E402

from jarvis.brain.fastpath import rules  # noqa: E402
from jarvis.core import paths  # noqa: E402
from jarvis.hands import desktop, hyprland, system, tools  # noqa: E402
from usertests.harness import Report, temp_home  # noqa: E402

PLUGIN = Path.home() / ".config/omarchy/plugins/alex.idle/Service.qml"
SHELL = Path.home() / ".config/omarchy/shell.json"


def _guard(report: Report) -> None:
    """Is the No-lock guard in the idle plugin, and does it skip the lock for a flag in the future (and only then)?
    Tried in a throw-away folder with `echo` in place of the lock: nothing locks."""
    try:
        found = re.search(r'jarvisNoLockGuard: "(.*)"$', PLUGIN.read_text(), re.M)
    except OSError:
        found = None
    if not found:
        report.fail(f"the No-lock guard isn't in {PLUGIN}: the automatic lock (if you set one) would still lock")
        return
    guard = found.group(1).replace('\\"', '"')
    results = {}
    with tempfile.TemporaryDirectory(prefix="jarvis-nolock-") as folder:
        flag = Path(folder) / "jarvis" / "no-lock"
        flag.parent.mkdir()
        for case, until in (("no flag", None), ("on", time.time() + 600), ("over", time.time() - 5)):
            if until is not None:
                flag.write_text(f"{int(until)}\n1\n")
            said = subprocess.run(["bash", "-c", guard + "echo WOULD-LOCK"], env={"XDG_RUNTIME_DIR": folder,
                                  "PATH": "/usr/bin:/bin"}, capture_output=True, text=True, timeout=5, check=False)
            results[case] = "skips the lock" if "skipped" in said.stdout else "locks"
    report.details.append(f"idle plugin guard: no flag -> {results['no flag']}, on -> {results['on']}, "
                          f"over -> {results['over']}")
    if results != {"no flag": "locks", "on": "skips the lock", "over": "locks"}:
        report.fail("the guard in the idle plugin doesn't behave as it should")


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
                    requires="Omarchy with the alex.idle plugin, systemd-inhibit")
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
        _guard(report)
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
    report.should_see = ("the guard skipping the lock only while a flag is on; with --on, 'on until …' and one "
                         "sleep block; after --off, none")
    report.next_step = "On the phone, tap No-lock on Home, then lock nothing and leave the PC for over 5 minutes."
    report.print(args.json)


if __name__ == "__main__":
    main()
