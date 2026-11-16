"""Actions and safety check (v1.9): every registered action, through the real safety gate.

  python usertests/actions.py                 run each action's example through the gate (asks you when it would)
  python usertests/actions.py --list          every action + what the policy decides at ask / task / free
  python usertests/actions.py --only shell.run --level ask
  python usertests/actions.py --shell "git status"     how a shell command would be treated (nothing runs)

Generated from the action registry (D65): actions added in later steps appear here automatically.
Uses a throw-away data folder, so settings changed by the examples never touch your real config.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import time  # noqa: E402

from jarvis.actions import builtin, policy, registry  # noqa: E402, F401  (builtin registers the actions)
from jarvis.actions.gate import Gate, audit_tail  # noqa: E402
from jarvis.actions.registry import Action  # noqa: E402
from jarvis.core import config, paths  # noqa: E402
from usertests.harness import Report, temp_home  # noqa: E402


def policy_table(report: Report) -> None:
    """One line per action: risk class and the decision at each level."""
    for spec in registry.specs():
        example = Action(spec.kind, spec.example, "cli")
        decisions = [f"{level}={policy.classify(example, spec, level).decision}" for level in policy.LEVELS]
        undo = "undo" if spec.undo else "no undo"
        report.details.append(f"{spec.kind:<16} {spec.risk:<7} {undo:<8} {'  '.join(decisions)}   e.g. {spec.example}")


async def run_examples(report: Report, only: str | None, level: str) -> None:
    """Each example through the gate; when it asks, you answer in the terminal."""
    paths.ensure()
    config.write_default_file()
    config.set_value("safety.level", level)
    gate = Gate()
    loop = asyncio.get_running_loop()
    for spec in registry.specs():
        if only and spec.kind != only:
            continue
        start = time.perf_counter()
        outcome = await gate.submit(Action(spec.kind, spec.example, "cli"))
        if outcome.status == "asked":
            answer = await loop.run_in_executor(None, input, f"   Jarvis asks: {outcome.message} [y/N] ")
            start = time.perf_counter()
            outcome = (await gate.answer(outcome.token, answer.strip().lower().startswith("y"), "cli"))[0]
        report.timings[f"{spec.kind}: gate + run"] = round((time.perf_counter() - start) * 1000, 1)
        report.details.append(f"{spec.kind:<16} -> {outcome.status:<7} {outcome.message[:90]!r}")
        if spec.undo and outcome.status == "done":
            undone = await gate.undo()
            report.details.append(f"{'':<16}    undo -> {undone.status}: {undone.message}")
    report.details.append("audit log of this run:")
    for entry in audit_tail(30):
        report.details.append(f"   {entry['decision']:<9} {entry['kind']:<16} {entry['result']}")


def main() -> int:
    """Parse options, then show the table, analyse a command, or run the examples."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="show actions and policy decisions only")
    parser.add_argument("--only", help="run just this action kind")
    parser.add_argument("--level", choices=policy.LEVELS, default="task", help="safety level for the run")
    parser.add_argument("--shell", help="analyse a shell command line (nothing is run)")
    args = parser.parse_args()
    report = Report("Every action through the safety gate", requires="nothing (a notification may appear)")
    if args.shell is not None:
        risk, why = policy.shell_risk(args.shell)
        report.details.append(f"{args.shell!r}: {risk} — {why}")
    elif args.list:
        policy_table(report)
    else:
        with temp_home():
            asyncio.run(run_examples(report, args.only, args.level))
    report.should_see = "read actions just run; changes run at task/free and ask at 'ask'; floor ones always ask"
    report.next_step = "try --level ask, and --shell with commands you use (rm/sudo are refused, unknown ones ask)"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
