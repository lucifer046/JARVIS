"""System admin check (v1.26, D152 and part 4): updates, packages, Docker, git, the security check, notes, the one
inbox, deadlines, the local model, phone, dry run.

  python usertests/system.py                     read only, on YOUR computer: waiting updates, packages, Docker
                                                 containers, git projects with unsaved work, the security check,
                                                 a notes search (--notes words), "who messaged me" (WhatsApp and
                                                 Gmail only where already open), what's due, and which LM Studio
                                                 model is loaded; nothing is changed
  python usertests/system.py --watch 20          ALSO watches desktop notifications for 20 s, then says who
                                                 messaged (send yourself a Telegram/Slack message meanwhile)
  python usertests/system.py --model-speed       ALSO measures the loaded local model (two tiny local requests)
  python usertests/system.py --notes "exam"      the words to look for in your notes (default: "todo")
  python usertests/system.py --phone             ALSO sends one test notification to your phone (needs the key
                                                 NTFY_TOPIC); the only thing this file sends anywhere
  python usertests/system.py --dry-run           shows what "update my system" and "install htop" WOULD do

Nothing here runs sudo or opens a terminal; updates and installs are only described (--dry-run).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402

from usertests.harness import Report, temp_home  # noqa: E402


def read_only(report: Report, words: str) -> None:
    """Every read-only admin action on the real machine, timed; a missing tool is shown, not a failure."""
    from jarvis.actions import inbox, local_model, notes, registry, study, sysadmin  # noqa: F401  (registers them)

    for kind, args in (("sys.updates", {}), ("sys.packages", {}), ("docker.status", {}), ("git.status", {}),
                       ("system.security", {}), ("notes.search", {"query": words}), ("inbox.all", {}),
                       ("study.deadlines", {}), ("localmodel.status", {})):
        try:
            with report.timer(kind):
                report.details.append(f"{kind}: {registry.get(kind).run(args)[:500]}")
        except Exception as error:  # "unavailable" is an honest answer, not a test failure
            report.details.append(f"{kind}: unavailable ({error})")


def watch(report: Report, seconds: float) -> None:
    """Watch desktop notifications for a while (only the app and the sender are kept), then ask the one inbox."""
    import time

    from jarvis.actions import inbox, registry

    if not inbox.start():
        report.fail("the notification watcher didn't start (is dbus-monitor installed?)")
        return
    print(f"   Watching notifications for {seconds:g} s: send yourself a message on Telegram, Slack or Discord.")
    time.sleep(seconds)
    report.details.append(f"inbox.all after watching: {registry.get('inbox.all').run({})}")
    inbox.stop()


def model_speed(report: Report) -> None:
    """How fast the loaded local model writes (nothing loads or unloads here)."""
    from jarvis.actions import local_model, registry  # noqa: F401

    try:
        with report.timer("localmodel.speed"):
            report.details.append(registry.get("localmodel.speed").run({}))
    except Exception as error:  # no model loaded / LM Studio not running: honest, not a failure
        report.details.append(f"localmodel.speed: unavailable ({error})")


def dry_run(report: Report) -> None:
    """The gate in dry-run mode: the root actions are described with what the policy would say, not run."""
    from jarvis.actions import sysadmin  # noqa: F401
    from jarvis.actions.gate import Gate
    from jarvis.actions.registry import Action
    from jarvis.core import paths

    paths.ensure()  # the throw-away Jarvis folder needs its logs/ for the audit lines
    gate = Gate()
    gate.dry_run = True
    for kind, args in (("sys.update", {}), ("sys.install", {"name": "htop"})):
        outcome = asyncio.run(gate.submit(Action(kind, args, "cli")))
        report.details.append(f"{kind}: {outcome.message}")
        if not outcome.message.startswith("DRY RUN"):
            report.fail(f"{kind} should only be described in a dry run")


def phone(report: Report) -> None:
    """One real notification to your phone."""
    from jarvis.actions import notes, registry  # noqa: F401

    try:
        with report.timer("phone.push"):
            report.details.append(registry.get("phone.push").run({"text": "Test from Jarvis", "title": "Jarvis"}))
    except Exception as error:
        report.fail(f"phone.push: {error}")


def main() -> int:
    """Parse options, run, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--notes", default="todo", help="words to search your notes for (default: todo)")
    parser.add_argument("--phone", action="store_true", help="also send one test notification to your phone")
    parser.add_argument("--dry-run", action="store_true", help="show what update / install would do")
    parser.add_argument("--watch", type=float, default=0, help="also watch notifications for N seconds")
    parser.add_argument("--model-speed", action="store_true", help="also measure the loaded local model")
    args = parser.parse_args()
    report = Report("System admin (updates, packages, Docker, git, security, notes)", requires="nothing")
    with temp_home(real_data=args.phone):  # the phone test needs your real key; nothing else reads your data
        if args.dry_run:
            dry_run(report)
        else:
            read_only(report, args.notes)
        if args.watch:
            watch(report, args.watch)
        if args.model_speed:
            model_speed(report)
        if args.phone:
            phone(report)
    report.should_see = ("waiting updates, package counts, containers (or 'unavailable'), projects with unsaved "
                         "work, the security findings worst first, matching notes, who messaged you, what's due, "
                         "and which local model is loaded")
    report.next_step = ('say "check for updates", "who messaged me", "my DBMS exam is on 3 December", "quiz me on '
                        'this pdf" or "which local model is loaded"')
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
