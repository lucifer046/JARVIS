"""Website check (D281, D284): build the public website (site/, a Vue app) and serve it on this PC as GitHub Pages
will, then look at it.

  python usertests/site.py            build, then serve it at http://127.0.0.1:8930/JARVIS/ until Ctrl+C
  python usertests/site.py --open     the same, and open it in your browser
  python usertests/site.py --no-build serve the last build (site/dist) as it is
  python usertests/site.py --port 9000

The site is served under /JARVIS/ like on github.io, so a link that only works at the root shows up here as broken.
As on Pages, each page is its own prerendered folder (/JARVIS/install/), and any other address gets 404.html (the
app, showing "not found") with the 404 status. Building needs Node and npm (npm ci the first time). Changes nothing
on the machine outside site/ (node_modules and dist). Things to look at: the core's rings power on, the example turn
types while the core listens, thinks and speaks; the mouse over the core shows a crosshair and the part's name, a
click pings and plays the next turn; panels rise in with their titles decrypting and get corner brackets on hover;
every Copy button copies (with a burst); the version, APK size and .zip link fill in from the latest release (needs
the internet); one column and a Menu button on a phone (the browser's device toolbar, 390 px wide); the same
proportions on a big screen (1920 or 2560 wide). Each top-bar link opens its own page with its link lit, without a
page load (D284); reloading any page or opening its address directly shows the same page. Docs lists the documents
and each opens in the reader (/docs/<name>, read from GitHub's main, so it needs the internet): the list on the
left, "On this page" on the right lighting as you scroll, Copy on code, wide tables scrolling in their box,
/docs/user-manual#18-troubleshooting landing on that section, a link to another document staying on the site.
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
import shutil  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import webbrowser  # noqa: E402

PREFIX = "/JARVIS"  # the path GitHub Pages serves the project's site under
SITE = ROOT / "site"
DIST = SITE / "dist"


class _Slice:
    """An open file and how many bytes of it a range answer sends."""

    def __init__(self, file, left: int):
        self.file, self.left = file, left

    def close(self) -> None:
        """do_GET closes what send_head returned."""
        self.file.close()


class _Handler(http.server.SimpleHTTPRequestHandler):
    """Serves site/dist under /JARVIS/ only, as GitHub Pages does: a page's folder answers with its index.html
    (/JARVIS/install redirects to /JARVIS/install/), and an address with no file answers 404 with 404.html, which
    is the app (prerender.js), so it shows its own "not found" page. Anything outside /JARVIS/ is a plain 404."""

    def translate_path(self, path):
        if not path.startswith(PREFIX + "/"):
            return str(DIST / "missing")  # a path that never exists: the server answers 404
        return super().translate_path(path[len(PREFIX):])

    def log_message(self, *args):
        pass  # keep the terminal quiet; the browser shows what loaded

    def end_headers(self):
        """Every answer says byte ranges are welcome: without it a browser treats a video as unseekable (Pages says so
        too)."""
        self.send_header("Accept-Ranges", "bytes")
        super().end_headers()

    def send_head(self):
        """A "Range: bytes=a-b" request for a file answers 206 with just those bytes, as Pages does, so the demo
        videos' seek bar works here (the standard library's server only sends whole files)."""
        wanted = self.headers.get("Range", "")
        path = Path(self.translate_path(self.path))
        if not wanted.startswith("bytes=") or "," in wanted or not path.is_file():
            return super().send_head()
        size = path.stat().st_size
        first, _, last = wanted[6:].partition("-")
        try:
            # "a-b", "a-" (to the end) or "-n" (the last n bytes)
            start, end = (int(first), int(last) if last else size - 1) if first else (size - int(last), size - 1)
        except ValueError:
            return super().send_head()
        start, end = max(0, start), min(end, size - 1)
        if start > end:
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.end_headers()
            return None
        self.send_response(206)
        self.send_header("Content-Type", self.guess_type(str(path)))
        self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.send_header("Content-Length", str(end - start + 1))
        self.end_headers()
        file = open(path, "rb")  # copyfile() below reads it; do_GET closes it
        file.seek(start)
        return _Slice(file, end - start + 1)

    def copyfile(self, source, outputfile):
        """Copy a whole file, or only a range's bytes."""
        if not isinstance(source, _Slice):
            return super().copyfile(source, outputfile)
        left = source.left
        while left > 0:
            chunk = source.file.read(min(65536, left))
            if not chunk:
                break
            outputfile.write(chunk)
            left -= len(chunk)

    def send_error(self, code, message=None, explain=None):
        """A missing page under /JARVIS/: the site's own 404.html, with the 404 status (as on Pages)."""
        if code != 404 or not self.path.startswith(PREFIX + "/"):
            return super().send_error(code, message, explain)
        body = (DIST / "404.html").read_bytes()
        self.send_response(404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)


def build() -> bool:
    """npm ci (once) and npm run build in site/. False, with the reason printed, when it can't."""
    npm = shutil.which("npm")
    if not npm:
        print("npm is unavailable: install Node.js (sudo pacman -S nodejs npm), or use --no-build.")
        return False
    steps = ([[npm, "ci"]] if not (SITE / "node_modules").is_dir() else []) + [[npm, "run", "build"]]
    for step in steps:
        print("$ npm", " ".join(step[1:]))
        if subprocess.run(step, cwd=SITE, shell=False, timeout=600).returncode != 0:
            print("The build failed: see the lines above.")
            return False
    return True


def main() -> None:
    """Serve the site until Ctrl+C, opening the browser when asked."""
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--open", action="store_true", help="open the site in your browser")
    parser.add_argument("--port", type=int, default=8930, help="the local port (default 8930)")
    parser.add_argument("--no-build", action="store_true", help="serve the last build in site/dist as it is")
    args = parser.parse_args()

    # 1. build the app into site/dist (unless asked not to)
    if not args.no_build and not build():
        raise SystemExit(1)
    if not (DIST / "index.html").is_file():
        raise SystemExit("site/dist has no build yet: run without --no-build.")

    # 2. serve site/dist, only on this computer
    handler = functools.partial(_Handler, directory=str(DIST))
    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), handler)
    url = f"http://127.0.0.1:{args.port}{PREFIX}/"
    print(f"Serving site/dist at {url}  (Ctrl+C to stop)")

    # 3. open it once the server is listening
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
