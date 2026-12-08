"""Website check (D281): serve the public website in site/ on this PC, as GitHub Pages will, and look at it.

  python usertests/site.py            serve it at http://127.0.0.1:8930/JARVIS/ until Ctrl+C
  python usertests/site.py --open     the same, and open it in your browser
  python usertests/site.py --port 9000

The site is served under /JARVIS/ like on github.io, so a link that only works at the root shows up here as broken.
Changes nothing on the machine: it only reads site/. Things to look at: the core's rings power on, the example turn
types while the core listens, thinks and speaks; the mouse over the core shows a crosshair and the part's name, a
click pings and plays the next turn; panels rise in with their titles decrypting and get corner brackets on hover;
every Copy button copies (with a burst); the version, APK size and .zip link fill in from the latest release (needs
the internet); one column and a Menu button on a phone (the browser's device toolbar, 390 px wide); the same
proportions on a big screen (1920 or 2560 wide).
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import setup  # noqa: E402

setup.ensure_venv()

import argparse  # noqa: E402
import functools  # noqa: E402
import http.server  # noqa: E402
import threading  # noqa: E402
import webbrowser  # noqa: E402

PREFIX = "/JARVIS"  # the path GitHub Pages serves the project's site under


class _Handler(http.server.SimpleHTTPRequestHandler):
    """Serves site/ under /JARVIS/ only; any other path is a 404, as on github.io."""

    def translate_path(self, path):
        if not path.startswith(PREFIX + "/"):
            return str(ROOT / "site" / "missing")  # a path that never exists: the server answers 404
        return super().translate_path(path[len(PREFIX):])

    def log_message(self, *args):
        pass  # keep the terminal quiet; the browser shows what loaded


def main() -> None:
    """Serve the site until Ctrl+C, opening the browser when asked."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--open", action="store_true", help="open the site in your browser")
    parser.add_argument("--port", type=int, default=8930, help="the local port (default 8930)")
    args = parser.parse_args()

    # 1. serve site/ from its own folder, only on this computer
    handler = functools.partial(_Handler, directory=str(ROOT / "site"))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    url = f"http://127.0.0.1:{args.port}{PREFIX}/"
    print(f"Serving site/ at {url}  (Ctrl+C to stop)")

    # 2. open it once the server is listening
    if args.open:
        threading.Timer(0.5, webbrowser.open, [url]).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
