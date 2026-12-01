"""Answer reader check (D214, D216, D217): Claude's full worked answers, well formatted with real formulas, in a window
beside the hover bot that moves with it and can be resized.

  python usertests/reader.py            read only: the answers Jarvis has saved (newest first), whether the reader
                                        page is built, and whether a reader window is open now
  python usertests/reader.py --sample   CHANGES: saves a sample answer (headings, steps, inline and display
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
import time  # noqa: E402

from jarvis.core import paths  # noqa: E402
from jarvis.ipc import reader, web  # noqa: E402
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
    args = parser.parse_args()
    report = Report("the answer reader: saved answers, the page, the window",
                    requires="Jarvis running (python run.py) with the web UI built")
    # 1. what is saved
    found = reader.answers()
    report.details.append(f"saved answers: {len(found)}" + (f", newest: {found[0]['request'][:60]!r}" if found else ""))
    # 2. the page and the window
    built = web.DIST.joinpath("reader.html").exists()
    report.details.append(f"reader page built: {built}" + ("" if built else " (run: npm run build in ui/web)"))
    report.details.append(f"reader window open now: {reader.is_open()}")
    report.details.append(f"size it opens at: {reader.saved_size()[0]} x {reader.saved_size()[1]}")
    if not built:
        report.fail("the reader page isn't built")
    # 3. --sample: one answer saved the way brain_turn saves them, then the window through the running Jarvis
    if args.sample and built:
        file = paths.folder("data") / "answers" / time.strftime("answer-%Y%m%d-%H%M%S.md")
        paths.write_text_atomic(file, f"# Sample: Jensen's inequality (usertests/reader.py)\n\n{SAMPLE}")
        report.details.append(f"saved {file.name}")
        try:
            with report.timer("open the reader"):
                report.details.append(str(ipc.request("reader")))
        except Exception as error:  # Jarvis not running, or running older code without the command
            report.fail(f"Jarvis didn't open it: {error} (restart Jarvis after an update)")
    report.should_see = ("with --sample: a window beside the hover bot (on the side with room) with headings, numbered "
                         "steps, a table, code and real formulas (fractions, the sum, E[X]); dragging the bot moves it "
                         "along, its bottom-right grip resizes it down to 260 x 180, and the text scrolls")
    report.next_step = "ask Jarvis to explain a concept: the full answer opens there by itself"
    report.print()
    return 0 if report.result == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
