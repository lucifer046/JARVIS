"""The personal browser benchmark (browser.md §8, v1.23): your usual web tasks, run through the real gate, scored.

  python usertests/browser_bench.py            run every automatic task (new Jarvis tabs, read only), then close them
  python usertests/browser_bench.py --list     show the tasks (edit ~/.jarvis/data/browser-bench.json to add yours)
  python usertests/browser_bench.py --only wiki    run the tasks whose name contains "wiki"

Each task is a few steps (the same actions Jarvis uses) and a check (words the final page's title or address
must contain). Results are added to ~/.jarvis/data/browser-bench-results.jsonl (success, steps, seconds), so a
change that makes browsing slower or worse shows up. Tasks marked "manual" need you (a call, your Sheets file):
they are listed with what to say to Jarvis. Seeded with the two failures Kayra had (Sheets first result, Meet
screen share).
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

from jarvis.actions import browser, browser_agent, browser_recipes, web_skills  # noqa: E402, F401
from jarvis.actions.gate import Gate  # noqa: E402
from jarvis.actions.registry import Action  # noqa: E402
from jarvis.browser import obu  # noqa: E402
from jarvis.core import paths  # noqa: E402
from usertests.harness import Report  # noqa: E402

SEED = [
    {"name": "wikipedia article", "steps": [["web.search", {"site": "wikipedia", "query": "Hyprland"}]],
     "check": "Hyprland"},
    {"name": "google first result", "steps": [["browser.open", {"query": "python asyncio docs"}],
                                              ["browser.result", {"n": 1}]], "check": "asyncio"},
    {"name": "youtube search", "steps": [["web.search", {"site": "youtube", "query": "lofi hip hop"}]],
     "check": "youtube"},
    {"name": "flipkart sorted by price", "steps": [["web.search", {"site": "flipkart", "query": "earbuds",
                                                                   "sort": "price"}]], "check": "flipkart"},
    {"name": "github search", "steps": [["web.search", {"site": "github", "query": "open browser use"}]],
     "check": "github"},
    {"name": "elements of a page", "steps": [["browser.open", {"url": "example.com"}],
                                             ["browser.read", {"elements": True}]], "check": "Example"},
    {"name": "gmail unread (read only)", "steps": [["web.page", {"site": "gmail", "name": "unread"}]],
     "check": "mail.google.com"},
    {"name": "calendar today (read only)", "steps": [["web.page", {"site": "calendar", "name": "today"}]],
     "check": "calendar.google.com"},
    {"name": "sheets first result", "manual": "say: open my attendance sheet and read the first row"},
    {"name": "meet screen share", "manual": "join a test Meet, then say: share my screen (then: stop sharing)"},
]


def tasks_file() -> Path:
    """~/.jarvis/data/browser-bench.json (written with the seed on first use)."""
    file = paths.folder("data") / "browser-bench.json"
    if not file.exists():
        paths.write_text_atomic(file, json.dumps(SEED, indent=1))
    return file


async def run_task(task: dict, gate: Gate, run: str) -> dict:
    """Run one task's steps through the gate; then check the Jarvis tab's title/address. Returns the score row."""
    start, steps, note = time.perf_counter(), 0, ""
    ok = True
    for kind, args in task["steps"]:
        steps += 1
        outcome = await gate.submit(Action(kind, args, "cli"))
        if outcome.status != "done":
            ok, note = False, f"{kind}: {outcome.status}: {outcome.message[:120]}"
            break
    if ok:
        try:
            profile, tab = browser._current()
            seen = str(obu.evaluate(profile, tab, "document.title + ' ' + location.href") or "")
            ok = task["check"].lower() in seen.lower()
            note = "" if ok else f"the page was {seen[:100]!r}"
        except (obu.Unavailable, LookupError) as error:
            ok, note = False, str(error)
    return {"at": time.strftime("%Y-%m-%dT%H:%M:%S"), "run": run, "task": task["name"], "ok": ok, "steps": steps,
            "seconds": round(time.perf_counter() - start, 2), "note": note}


async def main_async(args, report: Report) -> None:
    """Run the chosen automatic tasks, close Jarvis's tabs, append the scores."""
    tasks = json.loads(tasks_file().read_text(encoding="utf-8"))
    if args.list:
        for task in tasks:
            report.details.append(f"{task['name']}: " + (f"manual: {task['manual']}" if task.get("manual")
                                                          else f"{len(task['steps'])} steps, check {task['check']!r}"))
        return
    gate, rows, run = Gate(), [], time.strftime("%Y-%m-%dT%H:%M:%S")  # run: groups this run's rows
    for task in tasks:
        if args.only and args.only.lower() not in task["name"].lower():
            continue
        if task.get("manual"):
            report.details.append(f"MANUAL  {task['name']}: {task['manual']}")
            continue
        row = await run_task(task, gate, run)
        rows.append(row)
        report.details.append(f"{'PASS' if row['ok'] else 'FAIL'}    {row['task']} ({row['steps']} steps, "
                              f"{row['seconds']} s){'  ' + row['note'] if row['note'] else ''}")
        report.timings[row["task"]] = row["seconds"] * 1000
    await gate.submit(Action("browser.close", {}, "cli"))
    with open(paths.folder("data") / "browser-bench-results.jsonl", "a", encoding="utf-8") as file:
        for row in rows:
            file.write(json.dumps(row) + "\n")
    passed = sum(row["ok"] for row in rows)
    report.details.insert(0, f"{passed} of {len(rows)} automatic tasks passed")
    if rows and passed < len(rows):
        report.fail(f"{len(rows) - passed} task(s) failed")


def main() -> int:
    """Parse options, run, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--list", action="store_true", help="show the tasks")
    parser.add_argument("--only", help="run only tasks whose name contains this")
    args = parser.parse_args()
    report = Report("Personal browser benchmark", requires="Chrome with Open Browser Use (Personal connected)")
    asyncio.run(main_async(args, report))
    report.should_see = "every automatic task PASS; timings comparable with earlier runs in browser-bench-results.jsonl"
    report.next_step = "add your own tasks to ~/.jarvis/data/browser-bench.json (your college portal, your Sheets)"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
