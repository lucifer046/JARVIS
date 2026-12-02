"""Web UI check (v1.4): start a throw-away Jarvis, test the web server's security and live events, time it.

  python usertests/ui.py            full check in a temporary data folder (your real Jarvis is untouched)
  python usertests/ui.py --open     open the web UI of YOUR running Jarvis in the browser (same as: python run.py ui)
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import asyncio  # noqa: E402
import os  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402
import time  # noqa: E402

import aiohttp  # noqa: E402

from jarvis.ipc import web  # noqa: E402
from usertests.harness import Report  # noqa: E402

HEADERS = {"X-Jarvis": "1"}


async def checks(base: str, report: Report) -> None:
    """Every security rule from ui.md §11, then one live turn over the WebSocket."""
    jar = aiohttp.CookieJar(unsafe=True)  # keep cookies from 127.0.0.1
    async with aiohttp.ClientSession(cookie_jar=jar) as s:
        # 1. what an outsider gets: the empty page shell, and refusals everywhere else
        expected = [
            ("page loads (public, no data in it)", s.get(f"{base}/"), 200),
            ("status without login is refused", s.get(f"{base}/api/status"), 401),
            ("another host name is refused (DNS rebinding)", s.get(f"{base}/", headers={"Host": "evil.com"}), 403),
            ("another website is refused (Origin)", s.post(f"{base}/api/login", json={},
                                                          headers={**HEADERS, "Origin": "http://evil.com"}), 403),
            ("a POST without X-Jarvis is refused (CSRF)", s.post(f"{base}/api/login", json={}), 403),
            ("a wrong token is refused", s.post(f"{base}/api/login", json={"token": "x"}, headers=HEADERS), 401),
        ]
        for label, call, status in expected:
            async with call as response:
                ok = response.status == status
                report.details.append(f"{'ok  ' if ok else 'FAIL'} {label}: HTTP {response.status}")
                if not ok:
                    report.fail(f"{label}: expected {status}, got {response.status}")

        # 2. log in like the page does, then one turn and time the live events
        with report.timer("log in"):
            async with s.post(f"{base}/api/login", json={"token": web.ui_token()}, headers=HEADERS) as r:
                assert r.status == 200
        async with s.ws_connect(f"{base}/ws", headers={"Origin": base}) as ws:
            await ws.receive_json()  # snapshot
            start = time.perf_counter()
            async with s.post(f"{base}/api/ask", json={"text": "hello from the usertest"}, headers=HEADERS):
                pass
            states = []
            while not states or states[-1] != "idle":
                event = await asyncio.wait_for(ws.receive_json(), 5)
                if event["event"] == "state":
                    if not states:
                        elapsed = (time.perf_counter() - start) * 1000
                        report.timings["send request -> first live event"] = round(elapsed, 2)
                    states.append(event["state"])
        report.details.append(f"live states for one turn: {' -> '.join(states)}")


def full_check() -> Report:
    """Start a throw-away daemon (temp folder, free port), run the checks, stop it."""
    report = Report("Web UI server: security rules, login, live events")
    folder = tempfile.mkdtemp(prefix="jv-", dir="/tmp")  # short path for the socket
    os.environ.update(JARVIS_HOME=f"{folder}/home", XDG_RUNTIME_DIR=f"{folder}/run")
    os.makedirs(f"{folder}/run", mode=0o700)
    daemon = subprocess.Popen([sys.executable, str(ROOT / "run.py")], stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL)
    try:
        with report.timer("daemon + web server ready"):
            while not web.port_file().exists():
                time.sleep(0.02)
        base = f"http://127.0.0.1:{web.port_file().read_text()}"
        report.details.append(f"serving {base} (your real Jarvis uses 28653, or a free port if busy)")
        asyncio.run(checks(base, report))
    finally:
        subprocess.run([sys.executable, str(ROOT / "run.py"), "ctl", "shutdown"], capture_output=True)
        daemon.wait(10)
        shutil.rmtree(folder, ignore_errors=True)
    report.should_see = "PASS, every line 'ok', states thinking -> speaking -> idle, live event in a few ms"
    report.next_step = "start Jarvis (python run.py), then: python run.py ui   — type something and watch the orb"
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--open", action="store_true", help="open the web UI of your running Jarvis")
    if parser.parse_args().open:
        sys.exit(subprocess.run([sys.executable, str(ROOT / "run.py"), "ui"]).returncode)
    result = full_check()
    result.print()
    sys.exit(1 if result.result == "FAIL" else 0)
