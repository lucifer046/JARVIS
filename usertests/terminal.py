"""The terminal check (v1.48, D334): how command lines are judged, and the read-only ones run on your PC.
Changes nothing on the machine unless asked: the default runs only commands judged "read".

  python usertests/terminal.py                  how sample lines are judged (read, change, loss, always, deny), then
                                                the read-only ones run here: memory per app, swap, kills in the log
  python usertests/terminal.py --line "ps -eo rss,comm | sort -rn | head"   judge one line (and run it if it only reads)
  python usertests/terminal.py --ask            "which apps are using a lot of memory?" through the running Jarvis
                                                (python run.py ctl ask): the AI looks with the terminal and answers
  python usertests/terminal.py --copy-test      copies a test file Jarvis makes in ~/Downloads to ~/Documents by voice
                                                words (ctl ask), then checks it is there; both test files are removed

--ask and --copy-test need Jarvis running and use your Claude plan (one request each). The real checks of the plan
(closing test windows Jarvis opened) are done by hand: say "open two terminals", then "close the two terminals".
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import subprocess  # noqa: E402

from jarvis.actions import terminal  # noqa: E402
from usertests.harness import Report  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SAMPLES = ("free -h", "ps -eo rss,comm --sort=-rss | head -8",
           "journalctl -k --since today -q | grep -i 'killed process'", "touch /tmp/jarvis-terminal-test",
           "rm /tmp/jarvis-terminal-test", "sudo pacman -Syu", "curl example.com", "pkill chrome", "echo $HOME")
TEST_FILE = "jarvis-terminal-test.txt"


def ctl_ask(words: str) -> str:
    """Ask the running Jarvis by typed words (as the web UI would); its answer."""
    done = subprocess.run([sys.executable, str(ROOT / "run.py"), "ctl", "ask", words], capture_output=True, text=True,
                          timeout=240, check=False)
    return (done.stdout + done.stderr).strip()


def main() -> int:
    """Parse the flags, judge and run, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--line", help="judge this one line (run it only if it reads)")
    parser.add_argument("--ask", action="store_true", help="ask the running Jarvis about memory (uses your plan)")
    parser.add_argument("--copy-test", action="store_true", help="copy a test file by voice words (uses your plan)")
    args = parser.parse_args()
    report = Report("the terminal: judging and running command lines", requires="Linux; Jarvis running for --ask")
    lines = [args.line] if args.line else list(SAMPLES)
    for line in lines:  # 1. the judgement of each line
        risk, why = terminal.judge(line)
        report.details.append(f"{risk:7} {line}   ({why})")
        if risk == "read":  # 2. only reads run here
            with report.timer(f"run: {line[:40]}"):
                code, output = terminal.run(line)
            shown = (output or f"(exit code {code}, no output)").splitlines()[:8]
            report.details += [f"        {row}" for row in shown]
    if args.ask:  # 3. through Jarvis
        with report.timer("ask Jarvis about memory"):
            report.details.append("Jarvis: " + ctl_ask("which apps are using a lot of memory?"))
    if args.copy_test:
        source, target = Path.home() / "Downloads" / TEST_FILE, Path.home() / "Documents" / TEST_FILE
        if target.exists():
            report.fail(f"{target} is there already: remove it first (it is never overwritten here)")
        else:
            source.write_text("a test file from usertests/terminal.py\n", encoding="utf-8")
            with report.timer("copy by voice words"):
                report.details.append("Jarvis: " + ctl_ask(f"copy {TEST_FILE} from Downloads to Documents"))
            if not target.exists():
                report.fail("the copy is not in Documents")
            source.unlink(missing_ok=True)
            target.unlink(missing_ok=True)
    report.should_see = ("read for free/ps/journalctl, change for touch, loss for rm, always for sudo and curl, deny "
                         "for pkill and $HOME; the memory per app; with --ask a sentence naming the heaviest apps")
    report.next_step = "say \"which apps are using a lot of memory?\" and watch the Chat page"
    report.print()
    return 0 if report.result == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
