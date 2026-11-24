"""Phone app smoothness check (v1.33 fixes, F151): how evenly the Jarvis app draws its frames on the phone.

  python usertests/phone_frames.py               10 s on the screen that is open now (the app must be in front)
  python usertests/phone_frames.py --seconds 30  longer: do things on the phone meanwhile (talk, switch tabs, scroll)

Reads Android's own record of when each frame of the app reached the screen (`dumpsys SurfaceFlinger --latency`
on the app's SurfaceView, the last ~127 frames, read every 0.3 s) and the app's CPU use (`top`). Changes
nothing on the phone or the PC. Needs the phone on USB with USB debugging on, the screen unlocked.
A smooth 120 Hz screen shows frames 8.3 ms apart; "slow" frames took more than 1.5 refresh periods (a visible
hitch); the reactor's idle motion is meant to run at 30 fps, so idle frames 33 ms apart are expected, not slow.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import statistics  # noqa: E402
import subprocess  # noqa: E402
import time  # noqa: E402

from usertests.harness import Report  # noqa: E402

ADB = os.environ.get("ADB", str(Path.home() / "Android/Sdk/platform-tools/adb"))
PACKAGE = "local.jarvis.jarvis_phone"


def adb(*args: str, timeout: int = 15) -> str:
    """One adb shell command; its output as text ('' if adb failed)."""
    try:
        return subprocess.run([ADB, "shell", *args], capture_output=True, text=True, timeout=timeout,
                              check=False).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def layer() -> str:
    """The SurfaceView layer the app draws into ('' when the app is not on screen)."""
    for line in adb("dumpsys", "SurfaceFlinger", "--list").splitlines():
        m = re.search(r"(SurfaceView\[" + re.escape(PACKAGE) + r"[^\]]*\]\(BLAST\)#\d+)", line)
        if m:
            return m.group(1)
    return ""


def presents(name: str) -> tuple[float, set[int]]:
    """(refresh period ms, the times frames were shown, in ns) from SurfaceFlinger's latency record."""
    # quoted: adb runs this through the phone's shell, and the name has brackets and parentheses in it
    lines = adb("dumpsys", "SurfaceFlinger", "--latency", f"'{name}'").split("\n")
    period = int(lines[0]) / 1e6 if lines and lines[0].strip().isdigit() else 8.33
    shown = set()
    for line in lines[1:]:
        parts = line.split()
        # columns: desired present, actual present, frame ready; 0 or a huge number = not shown yet
        if len(parts) == 3 and 0 < int(parts[1]) < 2**62:
            shown.add(int(parts[1]))
    return period, shown


def cpu() -> float:
    """The app's CPU use now, in % of one core (top -n 1)."""
    pid = adb("pidof", PACKAGE).strip().split(" ")[0]
    if not pid:
        return 0.0
    for line in adb("top", "-b", "-n", "1", "-p", pid).splitlines():
        if line.strip().startswith(pid):
            fields = line.split()
            try:
                return float(fields[8])
            except (IndexError, ValueError):
                return 0.0
    return 0.0


def main() -> int:
    """Watch the app's frames for a while, print the report."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--seconds", type=int, default=10, help="how long to watch (default 10)")
    args = parser.parse_args()
    report = Report("Phone app smoothness: frame times and CPU on the phone", requires="the phone on USB, Jarvis open")
    report.should_see = "most frames at the screen's period; few slow frames; CPU low while idle"
    report.next_step = "Run it again while talking to Jarvis, switching tabs and scrolling Chat (--seconds 30)"

    name = layer()
    if not name:
        report.fail("The Jarvis app is not on the phone's screen (or adb can't reach the phone).")
        report.print()
        return 1
    # 1. read the latency record often (it holds only ~127 frames: about one second at 120 Hz) and collect every
    #    frame shown; where two readings did not overlap, frames may be missing, so that gap is not counted
    shown: set[int] = set()
    unknown: set[int] = set()  # frame times that start a stretch after a reading that may have missed frames
    loads = []
    period = 8.33
    end = time.monotonic() + args.seconds
    reads = 0
    while time.monotonic() < end:
        period, got = presents(name)
        if got and shown and min(got) > max(shown):
            unknown.add(min(got))
        shown |= got
        reads += 1
        if reads % 5 == 0:
            loads.append(cpu())  # top is slow; every fifth reading is enough
        time.sleep(0.3)
    loads = loads or [cpu()]
    times = sorted(shown)
    # a gap over 250 ms means nothing moved (the app draws only when something changes), not a slow frame
    gaps = [(b - a) / 1e6 for a, b in zip(times, times[1:], strict=False)
            if (b - a) / 1e6 < 250 and b not in unknown]
    if len(gaps) < 5:
        report.details.append(f"only {len(gaps)} frames in {args.seconds} s: the app was still (nothing moving), "
                              f"CPU {statistics.mean(loads):.0f} %")
        report.print()
        return 0
    # 2. the numbers
    slow = [g for g in gaps if g > period * 1.5]
    gaps.sort()
    fps = (len(gaps) + 1) / args.seconds
    report.details.append(f"{len(gaps) + 1} frames in {args.seconds} s ({fps:.0f} fps), screen period {period:.1f} ms")
    report.details.append(f"frame gap: median {statistics.median(gaps):.1f} ms, 90 % {gaps[int(len(gaps) * 0.9)]:.1f} "
                          f"ms, worst {gaps[-1]:.1f} ms")
    report.details.append(f"slow frames (> {period * 1.5:.1f} ms): {len(slow)} ({100 * len(slow) / len(gaps):.0f} %)")
    report.details.append(f"CPU: mean {statistics.mean(loads):.0f} %, max {max(loads):.0f} % of one core")
    report.print()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
