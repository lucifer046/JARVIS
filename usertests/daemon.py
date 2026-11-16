"""Daemon check (v1.3): start a throw-away Jarvis daemon, talk to it over jarvis.sock, restart it, time it all.

  python usertests/daemon.py            full check with a temporary data folder (your real Jarvis is untouched)
  python usertests/daemon.py --mine     only look at YOUR running Jarvis: status + 5 s of live events
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import json  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402

from jarvis.ipc import socket as ipc  # noqa: E402
from usertests.harness import Report  # noqa: E402


def start_daemon() -> subprocess.Popen:
    """Start `python run.py` in the background and wait until its socket exists."""
    process = subprocess.Popen([sys.executable, str(ROOT / "run.py")], stdout=subprocess.DEVNULL,
                               stderr=subprocess.PIPE, text=True)
    for _ in range(200):
        if ipc.socket_path().exists():
            return process
        time.sleep(0.02)
    process.kill()
    raise RuntimeError(f"daemon did not start: {process.stderr.read()}")


def full_check() -> Report:
    """The full daemon check in a throw-away data folder (your real Jarvis is untouched)."""
    report = Report("Start a daemon, send commands, watch events, restart, refuse a second copy")
    folder = tempfile.mkdtemp(prefix="jv-", dir="/tmp")  # short path: Linux socket paths max ~108 chars
    os.environ["JARVIS_HOME"], os.environ["XDG_RUNTIME_DIR"] = f"{folder}/home", f"{folder}/run"
    os.makedirs(f"{folder}/run", mode=0o700)
    try:
        with report.timer("start daemon until socket ready"):
            daemon = start_daemon()
        times = []
        for _ in range(20):
            start = time.perf_counter()
            ipc.request("ping")
            times.append((time.perf_counter() - start) * 1000)
        report.timings["ping round trip (avg of 20)"] = round(sum(times) / len(times), 2)

        events = ipc.watch(timeout=5)
        report.details.append(f"snapshot: {json.dumps(next(events))[:110]}…")
        start = time.perf_counter()
        ipc.request("ask", {"text": "open chrome"})
        states = []
        for event in events:
            if event["event"] == "state":
                if not states:
                    report.timings["ask -> first state event"] = round((time.perf_counter() - start) * 1000, 2)
                states.append(f"{event['rev']}:{event['state']}")
                if event["state"] == "idle":
                    break
        report.details.append(f"state changes for one turn: {' -> '.join(states)}")
        if [s.split(':')[1] for s in states] != ["thinking", "speaking", "idle"]:
            report.fail(f"unexpected states {states}")

        second = subprocess.run([sys.executable, str(ROOT / "run.py")], capture_output=True, text=True, timeout=20)
        report.details.append(f"second daemon: exit {second.returncode}, says {second.stdout.strip()!r}")
        if second.returncode == 0:
            report.fail("a second daemon started")

        with report.timer("shutdown"):
            ipc.request("shutdown")
            daemon.wait(10)
        if ipc.socket_path().exists():
            report.fail("socket file left behind after shutdown")
        with report.timer("restart until socket ready"):
            daemon = start_daemon()
        snapshot = ipc.request("status")
        report.details.append(f"after restart: state {snapshot['state']}, rev {snapshot['rev']} (fresh state)")
        ipc.request("shutdown")
        daemon.wait(10)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    report.should_see = "PASS; thinking -> speaking -> idle; second daemon refused; ping well under 5 ms"
    report.next_step = "start your own: python run.py  then in another terminal: python run.py ctl watch"
    return report


def mine() -> Report:
    """Show the status of your own running Jarvis and 5 s of its live events."""
    report = Report("Look at your running Jarvis", requires="python run.py running")
    try:
        report.details.append(json.dumps(ipc.request("status"), indent=1))
        end = time.time() + 5
        for event in ipc.watch(timeout=5):
            report.details.append(f"event: {json.dumps(event)[:120]}")
            if time.time() > end:
                break
    except (ConnectionError, TimeoutError) as error:
        report.result, report.reason = "SKIP", str(error)
    report.should_see = "your Jarvis status, then any events during 5 s (try `python run.py ctl ask hi` meanwhile)"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mine", action="store_true", help="only inspect your running Jarvis")
    result = mine() if parser.parse_args().mine else full_check()
    result.print()
    sys.exit(1 if result.result == "FAIL" else 0)
