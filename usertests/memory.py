"""Long-term memory check (v1.24): save, replace, recall and the brain block, timed.

  python usertests/memory.py                 a demo in a throw-away folder: saves a few memories, replaces one,
                                             recalls, shows the block a brain turn would get (changes nothing)
  python usertests/memory.py --real-data     list what Jarvis really remembers (read only)
  python usertests/memory.py --model         download the memory model (23 MB, pinned) if it isn't there yet

Without the model, memory uses a built-in fallback (character 3-grams); `engine` in the report says which.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import time  # noqa: E402

from usertests.harness import Report, temp_home  # noqa: E402


def demo(report: Report) -> None:
    """Save, replace, recall, block: the whole path in a temporary folder."""
    from jarvis.actions import memory
    from jarvis.core import paths

    paths.ensure()
    for text in ("my roll number is 21CS042", "I like the male voice", "exam on Friday", "my bike is red"):
        with report.timer(f"save: {text}"):
            memory.save(text)
    with report.timer("save (replaces)"):
        _, replaced = memory.save("my roll number is 21CS099")
    report.details.append(f"replaced: {replaced!r}")
    with report.timer("recall"):
        found = memory.recall("what is my roll number")
    report.details.append(f"recall 'what is my roll number' -> {[m['text'] for m in found]}")
    report.details.append("block for 'when is my exam':\n" + memory.block("when is my exam"))
    if [m["text"] for m in found][:1] != ["My roll number is 21CS099"]:
        report.fail("the newest roll number should come first")


def main() -> int:
    """Parse options, run, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--real-data", action="store_true", help="list your real memories (read only)")
    parser.add_argument("--model", action="store_true", help="download the memory model if missing")
    args = parser.parse_args()
    report = Report("Long-term memory", requires="nothing (the model is optional)")
    with temp_home(args.real_data or args.model):
        from jarvis.core import embed

        if args.model:
            start = time.perf_counter()
            report.details.append(f"model in {embed.ensure_model()}")
            report.timings["download"] = round((time.perf_counter() - start) * 1000, 1)
        elif args.real_data:
            from jarvis.actions import memory

            for key, rows in memory.everything().items():
                report.details.append(f"{key}: {len(rows)}")
                report.details += [f"  - {m['text']}" for m in rows[:20]]
        else:
            demo(report)
        report.details.insert(0, f"engine: {embed.engine()}")
    report.should_see = "the newest roll number replaces the old one; the exam is in the block with its date"
    report.next_step = "say \"remember that …\" to Jarvis, then ask about it; see the Memory page"
    report.print()
    return 1 if report.result == "FAIL" else 0


if __name__ == "__main__":
    sys.exit(main())
