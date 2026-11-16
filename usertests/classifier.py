"""Local classifier check (v1.15): Kayra's 53-case matrix + 10 reworded commands, live on LM Studio.

  python usertests/classifier.py                  the whole matrix (63 cases) with timings
  python usertests/classifier.py --one "could you turn it up a bit"   one request, what it would become
  python usertests/classifier.py --model qwen/qwen3.5-9b   the matrix on another LOADED model (D46)

Every case goes through the real decision path — control words, rules, learned shortcuts, then the
local classifier — and is compared with what Jarvis should do. NOTHING is run: the decision is only
printed. The model must already be loaded in LM Studio (Jarvis never loads one). Uses a throw-away
data folder unless --real-data is given.

Kayra's matrix (tests/test_dmm_matrix.py there) checked Kayra's command words; here each case names
Jarvis's typed actions instead, or "agent" when a model brain (Claude) must answer. Its cases that
named apps not installed here use Obsidian; "Open Chrome and Telegram" stays, to check that an app
that isn't installed is refused instead of guessed.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import statistics  # noqa: E402
import time  # noqa: E402

from usertests.harness import Report, temp_home  # noqa: E402

AGENT = "agent"  # a model brain must answer it (a question, chat, or something no simple action does)
# (group, what you say, expected: a set of action kinds / "control:<word>" / AGENT)
CASES = [
    # conversation, real-time and research questions: never an action
    ("knowledge", "Explain quantum computing to me.", AGENT),
    ("knowledge", "Who was Akbar?", AGENT),
    ("knowledge", "What do you think about remote work?", AGENT),
    ("knowledge", "Tell me more about him.", AGENT),
    ("realtime", "What's the weather right now?", AGENT),
    ("realtime", "What is today's news?", AGENT),
    ("realtime", "Who is the current prime minister of India?", AGENT),
    ("realtime", "Search the web for the latest iPhone price.", AGENT),
    ("research", "Do deep research on fusion energy developments.", AGENT),
    ("research", "Do a deep dive on solid state battery scaling.", AGENT),
    # apps
    ("app", "Open Chrome.", {"app.open"}),
    ("app", "Open github.com", AGENT),  # a website: the browser arrives in v1.20
    ("app", "Close Chrome.", {"app.close"}),
    ("app", "Open Chrome and Telegram.", AGENT),  # Telegram isn't installed: refused, never guessed
    # windows
    ("window", "Close this window.", {"window.close"}),
    ("window", "Minimize everything.", AGENT),  # no "minimize all" action yet
    ("window", "Maximize this window.", {"window.state"}),
    ("window", "Snap this to the left.", AGENT),
    ("window", "Show me the desktop.", AGENT),
    # tabs (keyboard shortcuts)
    ("tab", "Close this tab.", {"input.keys"}),
    ("tab", "Open a new tab.", {"input.keys"}),
    ("tab", "Refresh the page.", {"input.keys"}),
    # media
    ("media", "Pause the music.", {"media.control"}),
    ("media", "Skip to the next song.", {"media.control"}),
    ("media", "Stop the music.", {"media.control"}),
    ("media", "Play some jazz.", AGENT),  # needs a search: not a simple play
    # system
    ("system", "Mute the sound.", {"volume.mute"}),
    ("system", "Set brightness to 40 percent.", {"brightness.set"}),
    ("system", "Lock my pc.", {"session.lock"}),
    ("system", "Turn off wifi.", {"wifi.off"}),
    # questions about the computer
    ("sysinfo", "Check my battery status.", {"device.info"}),
    ("sysinfo", "How much RAM am I using?", {"device.info"}),
    ("sysinfo", "What's my IP address?", {"device.info"}),
    # input
    ("input", "Copy that.", {"input.keys"}),
    ("input", "Type hello world.", {"input.type"}),
    ("input", "Undo that.", "control:undo"),
    ("input", "Select all.", {"input.keys"}),
    # utilities
    ("utility", "Set a timer for 5 minutes.", {"timer.set"}),
    ("utility", "Take a screenshot.", {"screenshot.take"}),
    ("utility", "Write me an email to my boss about the delay.", AGENT),
    # several at once
    ("multi", "Open Chrome and search for today's weather.", AGENT),  # half of it needs the web
    ("multi", "Minimize all windows and take a screenshot.", AGENT),
    ("multi", "Mute the sound and lock the computer.", {"volume.mute", "session.lock"}),
    ("multi", "Who is Akshay Kumar and what's his net worth?", AGENT),
    # command words inside conversation: never an action
    ("negative", "What's the best way to close a business deal?", AGENT),
    ("negative", "How do I take a screenshot on a Mac?", AGENT),
    ("negative", "Tell me about the play Hamlet.", AGENT),
    ("negative", "I need to find a good restaurant nearby.", AGENT),
    ("negative", "Can you open up about how you work?", AGENT),
    ("negative", "Explain how to minimize latency in a web app.", AGENT),
    # long sentences
    ("long", "I've been trying to understand how transformer models handle long context windows, especially the "
             "attention mechanism and why it scales quadratically, so could you walk me through it in detail?", AGENT),
    ("long", "Open Obsidian for me and then set a timer for twenty five minutes because I want to do a focused "
             "work session.", {"app.open", "timer.set"}),
    ("exit", "Goodbye Jarvis.", AGENT),
    # Jarvis's own: reworded or misheard simple commands (what the classifier is for)
    ("reworded", "a switch to workspace 4", {"workspace.go"}),  # a real misheard turn from your log
    ("reworded", "could you turn it up a bit", {"volume.set"}),
    ("reworded", "make the screen a little dimmer", {"brightness.set"}),
    ("reworded", "kill the wifi", {"wifi.off"}),
    ("reworded", "how's my battery holding up", {"device.info"}),
    ("reworded", "throw this window onto desktop three", {"workspace.move_window"}),
    ("reworded", "bump the volume down a little", {"volume.set"}),
    ("reworded", "switch on do not disturb please", {"dnd.set"}),
    ("reworded", "is my bluetooth on", {"device.info"}),
    ("reworded", "please get rid of chrome", {"app.close"}),
]


def outcome(decision) -> object:
    """What a decision would do: "control:<word>", a set of action kinds, or AGENT."""
    if decision.tier == "control":
        return f"control:{decision.action}"
    if decision.tier in ("rule", "learned"):
        return AGENT if decision.action == "say" else {decision.action}
    if decision.tier == "classifier":
        return {a.kind for a in decision.actions}
    return AGENT


async def run(cases: list, report: Report, verbose: bool) -> None:
    """Decide every case (rules first, then the classifier) and score it."""
    from jarvis.brain import chat_api, orchestrator

    if not await chat_api.local_loaded(force=True):
        report.result, report.reason = "SKIP", "the model isn't loaded in LM Studio (load it there first)"
        return
    await orchestrator.classify(orchestrator.decide("warm up the cache please"))  # the prompt gets cached
    passed, groups, times, failures = 0, {}, [], []
    for group, text, expected in cases:
        start = time.perf_counter()
        decision = await orchestrator.classify(orchestrator.decide(text))
        ms = (time.perf_counter() - start) * 1000
        got = outcome(decision)
        ok = got == expected
        passed += ok
        stats = groups.setdefault(group, [0, 0])
        stats[0] += ok
        stats[1] += 1
        if decision.tier == "classifier" or (decision.tier == "agent" and ms > 50):
            times.append(ms)  # the cases the classifier was really asked about
        if not ok:
            failures.append(f"FAIL {group}: {text!r} -> {got} (want {expected})")
        if verbose or not ok:
            print(f"{'ok  ' if ok else 'FAIL'} {ms:7.0f} ms  {decision.tier:<10} {text[:60]!r} -> {got}")
    report.details.append(f"{passed}/{len(cases)} passed")
    report.details += [f"{group:<10} {ok}/{total}" for group, (ok, total) in groups.items()]
    report.details += failures
    if times:
        report.timings["classifier median"] = round(statistics.median(times), 1)
        report.timings["classifier slowest"] = round(max(times), 1)
    if passed < len(cases):
        report.fail(f"{len(cases) - passed} case(s) decided wrongly")


def main() -> int:
    """Parse options and run the matrix (or one request)."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--one", metavar="TEXT", help="decide just this request")
    parser.add_argument("--model", help="an LM Studio model key to test instead (it must be loaded)")
    parser.add_argument("--verbose", action="store_true", help="print every case, not only failures")
    parser.add_argument("--real-data", action="store_true", help="use your real ~/.jarvis (learned shortcuts)")
    args = parser.parse_args()
    report = Report("Local classifier: Kayra's matrix + reworded commands (v1.15)",
                    requires="LM Studio running with the model loaded")
    with temp_home(args.real_data):
        from jarvis.core import config, paths
        from jarvis.services import conversation  # noqa: F401  (registers the actions)

        paths.ensure()
        config.write_default_file()
        if args.model:
            config.set_value("brain.local_model", args.model)
        report.details.append(f"model {config.get('brain.local_model')}")
        cases = [("one", args.one, None)] if args.one else CASES
        asyncio.run(run(cases, report, verbose=bool(args.one) or args.verbose))
    report.should_see = "every case ok; the classifier's answers in about 0.3-0.5 s"
    report.next_step = "start Jarvis and say a reworded command, e.g. 'could you turn it up a bit'"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
