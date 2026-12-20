"""Browser control check (v1.20): your Chrome profiles, the Open Browser Use link, opening and reading a page.

  python usertests/browser.py                  list profiles and which are connected (changes nothing)
  python usertests/browser.py --open example.com [--profile work]
                                               open the page in a new Jarvis tab, read it, show its elements,
                                               then close that tab again (your own tabs are never touched)
  python usertests/browser.py --tabs           list every open tab, named by profile (read only)
  python usertests/browser.py --search "python asyncio"
                                               the agent (v1.22): Google search, open the first result, list its
                                               elements, take the annotated screenshot (saved to
                                               ~/.jarvis/cache/look-test.jpg so you can see the boxes), close
  python usertests/browser.py --watch 60       log every connect / disconnect for 60 s (open / close a Chrome
                                               window meanwhile)
  python usertests/browser.py --site-search x.com claude
                                               D331 (F498): search inside any site by its address; prints how
                                               (learned address or the site's own box) and the address learned,
                                               opens the first result and closes that tab; then opens example.com
                                               and closes it by its site, checked (F497). Your own tabs stay

Everything goes through the real gate (browser.* actions), as when you ask Jarvis.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import time  # noqa: E402

from jarvis.actions import browser, browser_agent, web_skills  # noqa: E402, F401  (registers the browser actions)
from jarvis.actions.gate import Gate  # noqa: E402
from jarvis.actions.registry import Action  # noqa: E402
from jarvis.browser import look, obu, sites  # noqa: E402
from jarvis.core import paths  # noqa: E402
from usertests.harness import Report  # noqa: E402


async def act(report: Report, kind: str, args: dict, label: str) -> str:
    """One browser action through the real gate; timed; its answer printed."""
    start = time.perf_counter()
    outcome = await Gate().submit(Action(kind, args, "cli"))
    report.timings[label] = round((time.perf_counter() - start) * 1000, 1)
    print(f"\n--- {label} ({outcome.status}) ---\n{outcome.message[:1500]}")
    if outcome.status != "done":
        report.fail(f"{label}: {outcome.message}")
    return outcome.message


async def watch(report: Report, seconds: int) -> None:
    """Heartbeat every 2 s for `seconds`, printing every change by profile name."""
    connected: set[str] = set()
    end = time.monotonic() + seconds
    print(f"Watching the browser link for {seconds} s: open or close a Chrome window now.")
    while time.monotonic() < end:
        connected, changes = obu.heartbeat(connected)
        for change in changes:
            print(f"{time.strftime('%H:%M:%S')}  {change}")
            report.details.append(change)
        await asyncio.sleep(2)


async def main_async(args, report: Report) -> None:
    """Run the chosen check."""
    await act(report, "browser.profiles", {}, "profiles")
    if args.tabs:
        await act(report, "browser.tabs", {}, "tabs")
    if args.open:
        given = {"url": args.open, **({"profile": args.profile} if args.profile else {})}
        await act(report, "browser.open", given, "open")
        if report.result == "PASS":
            await act(report, "browser.read", {}, "read text")
            await act(report, "browser.read", {"elements": True}, "read elements")
            await act(report, "browser.close", {}, "close my tab")
    if args.search:
        await act(report, "browser.open", {"query": args.search}, "search")
        await act(report, "browser.result", {"n": 1}, "first result")
        await act(report, "browser.read", {"elements": True}, "elements")
        profile, tab = browser._current()
        shot = look.look(profile, tab)
        (paths.folder("cache") / "look-test.jpg").write_bytes(shot.image)
        report.details.append(f"look: {len(shot.marks)} boxes, picture in {paths.folder('cache') / 'look-test.jpg'}")
        await act(report, "browser.close", {}, "close my tab")
    if args.site_search:
        site, words = args.site_search[0], " ".join(args.site_search[1:]) or "claude"
        before = sites.pattern(site)
        report.details.append(f"learned address before: {before or 'none (its own search box will be used)'}")
        await act(report, "web.search", {"site": site, "query": words}, f"search {site}")
        after = sites.pattern(site) or "none (the words are not in its address)"
        report.details.append(f"learned address after: {after}")
        await act(report, "browser.result", {"n": 1}, "first result")
        await act(report, "browser.close", {}, "close my tab")  # only the tab Jarvis opened, never yours
        # F497: close by its site, on a page only this check opens, and see that it is really gone
        await act(report, "browser.open", {"url": "example.com", "new_tab": True}, "open example.com")
        await act(report, "browser.close_tab", {"target": "example.com"}, "close example.com by its site")
    if args.watch:
        await watch(report, args.watch)


def main() -> int:
    """Parse options, run, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--open", metavar="URL", help="open this page in a new Jarvis tab, read it, close it")
    parser.add_argument("--profile", help="the Chrome profile for --open (default: browser.profile)")
    parser.add_argument("--tabs", action="store_true", help="list every open tab by profile")
    parser.add_argument("--search", metavar="WORDS", help="search, open the first result, look at it, close")
    parser.add_argument("--watch", type=int, metavar="SECONDS", help="log connects and disconnects")
    parser.add_argument("--site-search", nargs="+", metavar=("SITE", "WORDS"),
                        help="search inside a site by its address, open the first result, close its tabs")
    args = parser.parse_args()
    report = Report("Browser control through Open Browser Use",
                    requires="Chrome with the Open Browser Use extension (python setup.py sets it up)")
    asyncio.run(main_async(args, report))
    report.should_see = "your profiles (Personal connected while a Chrome window is open); with --open the page " \
                        "title, its text and numbered elements, then 'Closed 1 tab I opened.'"
    report.next_step = "say \"open github.com in work profile\" or \"what tabs are open\" to Jarvis"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
