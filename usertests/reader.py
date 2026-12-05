"""Answer reader check (D214, D216, D217; Quickshell trial D229; follow-ups D234, their mic D235): Claude's full
worked answers, well formatted with real formulas, beside the hover bot, moving with it and resizable. ui.reader picks
the reader: quickshell (a card drawn by Quickshell, the default during the trial) or web (the Chrome window).

  python usertests/reader.py               read only: the answers Jarvis has saved (newest first), which reader opens,
                                           whether the web page is built, and whether a web reader window is open
  python usertests/reader.py --quickshell  read only: draws the sample answer as the Quickshell page in a scratch
                                           folder (Markdown -> Qt rich text, formulas -> pictures by MathJax) and says
                                           how long it took and how many formulas became pictures, and a sample
                                           follow-up as a question bubble with its reply below the answer
  python usertests/reader.py --sample      CHANGES: saves a sample answer (headings, steps, inline and display
                                           formulas, a table, code) in your answers folder and opens the reader on it
                                           (Jarvis must be running with this code: restart it after an update)
  python usertests/reader.py --follow-up "why is that?"
                                           CHANGES: asks the running Jarvis that follow-up about the newest answer
                                           (it uses your Claude plan) and waits for the reply: says how long the
                                           first words and the whole reply took; the reply is added to that answer
  python usertests/reader.py --mic         opens the reader's mic through the running Jarvis: speak a question, then
                                           pause; prints the live words and the final ones (nothing is sent)

The real way to use it: ask Jarvis to explain a concept or solve an assignment question; the short answer is spoken
and the full one opens beside the hover bot. Drag the bot and the reader follows it; the bottom-right grip resizes it
(the size is remembered); the answer scrolls inside. Close it with its X; a new answer replaces what it shows.
In the Quickshell reader, type a follow-up in the box at the bottom and press Enter: your question shows as a bubble
under the answer and the reply is written below it, like a chat; the next follow-up goes below that. Or tap the mic
in the box and speak: the words appear in the box (right-click the mic: send them by itself when you stop).
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import os  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402

from jarvis.core import config, paths  # noqa: E402
from jarvis.ipc import reader, reader_qt, web  # noqa: E402
from jarvis.ipc import socket as ipc  # noqa: E402
from usertests.harness import Report  # noqa: E402

SAMPLE = r"""## The idea

**Jensen's inequality:** for a convex function $f$ and a random variable $X$,

$$f(\mathbb{E}[X]) \le \mathbb{E}[f(X)]$$

## Worked steps

1. Take $f(x) = x^2$, which is convex because $f''(x) = 2 > 0$.
2. Then $(\mathbb{E}[X])^2 \le \mathbb{E}[X^2]$, so the variance is never negative:
   $$\operatorname{Var}(X) = \mathbb{E}[X^2] - (\mathbb{E}[X])^2 \ge 0$$
3. A famous sum, lined up:
   $$\begin{aligned} \sum_{n=1}^{\infty} \frac{1}{n^2} &= 1 + \frac{1}{4} + \frac{1}{9} + \cdots \\
   &= \frac{\pi^2}{6} \end{aligned}$$

| Function | Convex? | Inequality |
|---|---|---|
| $x^2$ | yes | $\le$ |
| $\sqrt{x}$ | no (concave) | $\ge$ |

```python
import numpy as np
x = np.random.rand(1000)
print(np.mean(x) ** 2 <= np.mean(x ** 2))  # True
```

**In short:** the average of a convex function is at least the function of the average.
"""


def main() -> int:
    """Read-only report, or (--sample) save a sample answer and open the reader on it."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sample", action="store_true", help="CHANGES: save a sample answer and open the reader")
    parser.add_argument("--quickshell", action="store_true", help="read only: draw the sample as the Quickshell page")
    parser.add_argument("--follow-up", metavar="QUESTION", help="CHANGES: ask a follow-up about the newest answer")
    parser.add_argument("--mic", action="store_true", help="speak a question into the reader's mic (nothing is sent)")
    args = parser.parse_args()
    report = Report("the answer reader: saved answers, the page, the window",
                    requires="Jarvis running (python run.py) with the web UI built")
    # 1. what is saved
    found = reader.answers()
    report.details.append(f"saved answers: {len(found)}" + (f", newest: {found[0]['request'][:60]!r}" if found else ""))
    # 2. the page and the window
    built = web.DIST.joinpath("reader.html").exists()
    report.details.append(f"reader page built: {built}" + ("" if built else " (run: npm run build in ui/web)"))
    report.details.append(f"reader that opens (ui.reader): {config.get('ui.reader')}")
    report.details.append(f"web reader window open now: {reader.is_open()}")
    report.details.append(f"size it opens at: {reader.saved_size()[0]} x {reader.saved_size()[1]}")
    if not built:
        report.fail("the reader page isn't built")
    # 3. --quickshell: the sample as Reader.qml gets it, made in a scratch Jarvis folder (the real cache is untouched)
    if args.quickshell:
        with tempfile.TemporaryDirectory() as scratch:
            real, os.environ["JARVIS_HOME"] = os.environ.get("JARVIS_HOME"), scratch
            try:
                with report.timer("Markdown and formulas -> the Qt page (first time: MathJax)"):
                    blocks = reader_qt.page({"text": SAMPLE}, 8.2, "#e8ecef", 330, 14.5)
                with report.timer("the same page again (formulas from the cache)"):
                    reader_qt.page({"text": SAMPLE}, 8.2, "#e8ecef", 330, 14.5)
                # a thread (D234): the sample with one follow-up saved below it, as reader_chat.add writes it
                thread = reader_qt.page({"text": SAMPLE + FOLLOW_UP}, 8.2, "#e8ecef", 330, 14.5)
            finally:
                os.environ.pop("JARVIS_HOME") if real is None else os.environ.update(JARVIS_HOME=real)
        # the page is a list of blocks since F297: count in their HTML (this counted list items, so always 0)
        body = "".join(b.get("html", "") for b in blocks)
        pictures, latex = body.count("<img "), body.count("<code>")
        report.details.append(f"formulas as pictures: {pictures}; shown as LaTeX (not drawn): {latex}")
        if not pictures:
            report.fail("no formula became a picture: is Node on PATH and mathjax-full in ui/web/node_modules?")
        asks = [b for b in thread if b["kind"] == "ask"]
        report.details.append(f"follow-up thread: {len(thread) - len(blocks)} blocks after the answer, "
                              f"questions as bubbles: {len(asks)}")
        if len(asks) != 1 or thread[len(blocks)]["kind"] != "ask":
            report.fail("the sample follow-up didn't come right after the answer as a question bubble")
    # 4. --sample: one answer saved the way brain_turn saves them, then the reader through the running Jarvis
    if args.sample and built:
        file = paths.folder("data") / "answers" / time.strftime("answer-%Y%m%d-%H%M%S.md")
        paths.write_text_atomic(file, f"# Sample: Jensen's inequality (usertests/reader.py)\n\n{SAMPLE}")
        report.details.append(f"saved {file.name}")
        try:
            with report.timer("open the reader"):
                report.details.append(str(ipc.request("reader")))
        except Exception as error:  # Jarvis not running, or running older code without the command
            report.fail(f"Jarvis didn't open it: {error} (restart Jarvis after an update)")
    # 5. --follow-up: the running Jarvis answers it about the newest answer; the reply is followed like the reader does
    if args.follow_up:
        follow_up(report, args.follow_up)
    # 6. --mic: the box's mic through the running Jarvis, its words printed as they come
    if args.mic:
        mic(report)
    report.should_see = ("with --sample: the reader beside the hover bot (on the side with room) with headings, "
                         "numbered steps, a table, code and real formulas (fractions, the sum, E[X]) on the text's "
                         "line; dragging the bot moves it along, its bottom-right grip resizes it down to 260 x 180, "
                         "and the text scrolls smoothly with the touchpad (following the fingers, stopping with them) "
                         "and the mouse wheel; the Quickshell one also over a fullscreen window. In the Quickshell "
                         "reader: a follow-up box at the bottom; Enter shows your question as a bubble, \"Thinking…\", "
                         "then the reply written below it, and the next one under that; the square stops a reply")
    report.next_step = "ask Jarvis to explain a concept: the full answer opens there by itself"
    report.print()
    return 0 if report.result == "PASS" else 1


FOLLOW_UP = """

---

> **You asked:** why is the variance never negative?

Because $\\operatorname{Var}(X) = \\mathbb{E}[(X - \\mu)^2]$ is an average of squares.
"""


def follow_up(report: Report, question: str) -> None:
    """Ask the running Jarvis a follow-up about the newest saved answer (reader_ask) and follow it to the end the way
    the reader does (reader_live), timing the first words and the whole reply."""
    found = reader.answers(1)
    if not found:
        report.fail("no saved answer to ask about")
        return
    report.details.append(f"asking about {found[0]['name']}: {found[0]['request'][:60]!r}")
    try:
        started = time.perf_counter()
        ipc.request("reader_ask", {"name": found[0]["name"], "text": question})
        first, live = None, {}
        while time.perf_counter() - started < 180:  # a long worked reply takes a minute or so
            live = ipc.request("reader_live", {"ex": 8.2, "width": 330})
            if first is None and live.get("blocks"):
                first = time.perf_counter() - started
            if live.get("phase") in ("done", "stopped", "failed"):
                break
            time.sleep(0.25)
    except Exception as error:  # Jarvis not running, or older code without the commands
        report.fail(f"Jarvis didn't answer it: {error} (restart Jarvis after an update)")
        return
    total = time.perf_counter() - started
    report.details.append(f"phase: {live.get('phase')}; first words after {first or 0:.1f} s; done after {total:.1f} s")
    if live.get("phase") != "done":
        report.fail(f"the follow-up didn't finish: {live.get('error') or live.get('phase')}")
        return
    turns = reader.answers(1)[0]["text"].count("> **You asked:**")
    report.details.append(f"follow-ups saved below that answer now: {turns}")


def mic(report: Report) -> None:
    """Open the reader's mic (reader_listen) and print the live words and the final ones, timing the end after you
    stop talking. Nothing is sent: in the reader the words would go into the box."""
    try:
        events = ipc.watch(timeout=120)
        next(events)  # the snapshot
        said = ipc.request("reader_listen", {"op": "start"})
        print(f"Speak a question now, then pause (auto-send is {'on' if said['send'] else 'off'}) …", flush=True)
        started, last = time.perf_counter(), ""
        for event in events:
            if event.get("event") == "partial" and event.get("text") != last:
                last = event["text"]
                print(f"  … {last}", flush=True)
            elif event.get("event") == "reader_listen" and event.get("phase") != "listening":
                break
    except Exception as error:  # Jarvis not running, the mic busy, or older code without the command
        report.fail(f"the mic didn't open: {error} (restart Jarvis after an update)")
        return
    report.details.append(f"mic: {event.get('phase')} after {time.perf_counter() - started:.1f} s: "
                          f"{event.get('text') or event.get('error')!r}")
    if event.get("phase") != "done":
        report.fail(f"no words: {event.get('error') or event.get('phase')}")


if __name__ == "__main__":
    sys.exit(main())
