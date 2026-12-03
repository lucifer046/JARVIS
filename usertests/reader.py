"""Answer reader check (D214, D216, D217; Quickshell trial D229): Claude's full worked answers, well formatted with real
formulas, beside the hover bot, moving with it and resizable. ui.reader picks the reader: quickshell (a card drawn by
Quickshell, the default during the trial) or web (the Chrome window).

  python usertests/reader.py               read only: the answers Jarvis has saved (newest first), which reader opens,
                                           whether the web page is built, and whether a web reader window is open
  python usertests/reader.py --quickshell  read only: draws the sample answer as the Quickshell page in a scratch
                                           folder (Markdown -> Qt rich text, formulas -> pictures by MathJax) and says
                                           how long it took and how many formulas became pictures
  python usertests/reader.py --sample      CHANGES: saves a sample answer (headings, steps, inline and display
                                           formulas, a table, code) in your answers folder and opens the reader on it
                                           (Jarvis must be running with this code: restart it after an update)

The real way to use it: ask Jarvis to explain a concept or solve an assignment question; the short answer is spoken
and the full one opens beside the hover bot. Drag the bot and the reader follows it; the bottom-right grip resizes it
(the size is remembered); the answer scrolls inside. Close it with its X; a new answer replaces what it shows.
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
                    body = reader_qt.page({"text": SAMPLE}, 8.2, "#e8ecef", 330, 14.5)
                with report.timer("the same page again (formulas from the cache)"):
                    reader_qt.page({"text": SAMPLE}, 8.2, "#e8ecef", 330, 14.5)
            finally:
                os.environ.pop("JARVIS_HOME") if real is None else os.environ.update(JARVIS_HOME=real)
        pictures, latex = body.count("<img "), body.count("<code>")
        report.details.append(f"formulas as pictures: {pictures}; shown as LaTeX (not drawn): {latex}")
        if not pictures:
            report.fail("no formula became a picture: is Node on PATH and mathjax-full in ui/web/node_modules?")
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
    report.should_see = ("with --sample: the reader beside the hover bot (on the side with room) with headings, "
                         "numbered steps, a table, code and real formulas (fractions, the sum, E[X]) on the text's "
                         "line; dragging the bot moves it along, its bottom-right grip resizes it down to 260 x 180, "
                         "and the text scrolls smoothly with the touchpad (following the fingers, stopping with them) "
                         "and the mouse wheel; the Quickshell one also over a fullscreen window")
    report.next_step = "ask Jarvis to explain a concept: the full answer opens there by itself"
    report.print()
    return 0 if report.result == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
