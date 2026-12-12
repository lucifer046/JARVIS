"""Web UI server: serves the Vue web UI (built into ui/web/dist, v1.8) and a live connection to the daemon.

Runs inside the daemon on this computer only: 127.0.0.1 and ::1 (phones/LAN come in v1.28). Its
address is http://jarvis.localhost:<port> (D101: any *.localhost name always means this computer,
RFC 6761). The page gets the same events as jarvis.sock over a WebSocket (/ws) and sends the same
commands over POST /api/<command>.

Security (ui.md §11, D73), all checked in `guard` before any handler runs:
  - Host must be jarvis.localhost, localhost, 127.0.0.1 or [::1] with our port -> blocks DNS-rebinding attacks
  - Origin, when the browser sends one, must be this page -> other websites can't drive Jarvis
  - /api and /ws need the login cookie; the token comes from `python run.py ui` (URL fragment, never logged)
  - POSTs need the header "X-Jarvis: 1" -> a plain form on another site can't send it (CSRF)
  - every response gets a strict Content-Security-Policy: only this server's own files may run
"""

import asyncio
import contextlib
import hmac
import os
import secrets
import shutil
import socket
import subprocess
from collections.abc import Callable
from pathlib import Path

from aiohttp import WSMsgType, web

from jarvis.core import log, paths, platform
from jarvis.core.events import Bus

logger = log.get("web")

DIST = Path(__file__).resolve().parents[2] / "ui" / "web" / "dist"  # the built UI (code assets, not user data)
COOKIE = "jarvis_token"
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; img-src 'self' data: blob:; "
       "font-src 'self'; manifest-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
# D214: the answer reader only may use style attributes (KaTeX places each part of a formula with them); scripts
# stay Jarvis's own files, as everywhere
READER_CSP = CSP.replace("style-src 'self'", "style-src 'self' 'unsafe-inline'")
HOST = "jarvis.localhost"  # the friendly name (D101); browsers map every *.localhost name to this computer
PORT_TRIES, PORT_WAIT_S = 20, 0.25  # F324: the configured port is tried for 5 s before another one is taken
# web UI pages that can be opened straight on (App.vue; "agents": v1.34)
PAGES = ("home", "chat", "timeline", "history", "memory", "safety", "settings", "devices", "agents", "browser")
CHROMES = ("google-chrome-stable", "google-chrome", "chromium", "brave")  # the first one installed opens the app window
NOT_BUILT = ("The Jarvis web UI isn't built yet.\n\nBuild it with:  python setup.py   (needs Node.js)\n"
             "or by hand:      cd ui/web && npm install && npm run build\n")


# ---------- token and port files ----------

def token_file() -> Path:
    """~/.jarvis/config/ui-token: the secret the browser logs in with (mode 600)."""
    return paths.folder("config") / "ui-token"


def ui_token() -> str:
    """The login token, created on first use. It stays the same across restarts, so the page reconnects."""
    file = token_file()
    if not file.exists():
        paths.write_text_atomic(file, secrets.token_urlsafe(32))
    return file.read_text().strip()


def port_file() -> Path:
    """$XDG_RUNTIME_DIR/jarvis/ui-port: the port the running daemon actually got."""
    return paths.runtime_dir() / "ui-port"


def ui_url(page: str = "") -> str:
    """The address to open in the browser, with the token in the #fragment (never sent to any server log).
    page: one of PAGES to open straight on it (the bar panel's History, Memory, Settings buttons)."""
    if not port_file().exists():
        raise ConnectionError("Jarvis is not running (start it with: python run.py)")
    if page and page not in PAGES:
        raise ValueError(f"page must be one of {', '.join(PAGES)}")
    return f"http://{HOST}:{port_file().read_text().strip()}/#token={ui_token()}" + (f"&page={page}" if page else "")


def reader_url() -> str:
    """The answer reader's address (D214), logged in like ui_url(): its own page, so Hyprland can tell its window
    apart from the web UI's (Chrome names an app window after its address)."""
    return ui_url().replace("/#token=", "/reader#token=", 1)


def open_command(url: str) -> list[str]:
    """How to open the web UI: a Chrome app window (no tabs or address bar, D101) in Jarvis's own small Chrome
    (D250), or the default browser when no Chrome-like browser is installed.
    D250 (F326): the window used to open in your own Chrome profile. Open Browser Use then counted it as one of that
    profile's windows and could put a new Jarvis tab in it, where Chrome refuses tab groups ("Grouping is not
    supported by tabs in this window"). Its own --user-data-dir makes it a separate Chrome that the extension never
    sees. The UI keeps no logins, so the basic password store avoids a keyring prompt on its first start.
    On a Mac (P3 part 4) the program inside the browser's app is run the same way (its windows are told apart from
    your Chrome's by that --user-data-dir: hands/macos.py), and `open` shows the page when there is no Chrome."""
    mac = platform.system() == "macos"
    found = next(filter(None, (platform.mac_browser(b) for b in platform.MAC_BROWSERS)), "") if mac else \
        next((name for name in CHROMES if shutil.which(name)), "")
    if found:
        return outside_jarvis([found, f"--user-data-dir={paths.ui_chrome_dir()}", "--no-first-run",
                               "--no-default-browser-check", "--password-store=basic", f"--app={url}"])
    return ["open", url] if mac else outside_jarvis(["xdg-open", url])


def ui_errors():
    """Where the web UI window's own error output goes: nowhere on Linux (as always); on a Mac (P3, while it is
    being tested) appended to ~/Library/Logs/Jarvis/ui-chrome.log, so a window that never opens can be explained."""
    if platform.system() != "macos":
        return subprocess.DEVNULL
    folder = Path.home() / "Library" / "Logs" / "Jarvis"
    folder.mkdir(parents=True, exist_ok=True)
    return open(folder / "ui-chrome.log", "ab")  # noqa: SIM115  (handed to the child; it keeps it open)


def outside_jarvis(command: list[str]) -> list[str]:
    """The command started in a systemd scope of its own when Jarvis runs as the jarvis.service (F356).
    F356 (12-08): Restart in the web UI closed the web UI's window and never brought it back. The window was opened
    by the daemon, so its Chrome lived in jarvis.service, and `systemctl restart` stops every process of a service.
    In a scope of its own the window outlives the restart, stays on the same address and reconnects by itself (the
    login token and the port are kept across restarts, F324). INVOCATION_ID is set only inside a systemd unit; from
    a terminal (`python run.py ui`) the window already belongs to the terminal, and the command is left as it is."""
    if not os.environ.get("INVOCATION_ID") or not shutil.which("systemd-run"):
        return command
    return ["systemd-run", "--user", "--scope", "--collect", "--quiet", "--unit", f"jarvis-ui-{secrets.token_hex(4)}",
            "--", *command]


# ---------- the server ----------

async def read_json(request: web.Request) -> dict:
    """The request body as a JSON object; {} if it is empty or not an object (never raises)."""
    if not request.can_read_body:
        return {}
    with contextlib.suppress(ValueError):
        body = await request.json()
        return body if isinstance(body, dict) else {}
    return {}


class WebUI:
    """The web server. `start()` binds 127.0.0.1 and ::1, `stop()` closes everything. Owned by the daemon."""

    def __init__(self, handlers: dict, bus: Bus, snapshot: Callable[[], dict], port: int):
        """Keep what the server needs: the daemon's commands, its event bus, and the wanted port."""
        self.handlers, self.bus, self.snapshot, self.wanted_port = handlers, bus, snapshot, port
        self.port = 0
        self.allowed_hosts: set[str] = set()
        self.runner: web.AppRunner | None = None
        self.sockets: set[web.WebSocketResponse] = set()

    async def start(self) -> int:
        """Bind the port (the configured one, or any free one if it is taken), start serving. Returns the port."""
        # 1. the sockets: configured port first, a free one if that is busy. IPv4 first; then the same port on
        #    ::1, because this computer answers jarvis.localhost with ::1 (no IPv6 = IPv4 only, still works)
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        # F324: right after a restart something may hold the port for a moment (on 12-06 a test's Jarvis took it in
        # the 2 s between stop and start). An open web UI only finds Jarvis on its own port, so wait for it first
        for attempt in range(PORT_TRIES):
            try:
                sock.bind(("127.0.0.1", self.wanted_port))
                break
            except OSError:
                if attempt == PORT_TRIES - 1 or not self.wanted_port:
                    logger.warning("port %s is busy; using a free one", self.wanted_port)
                    sock.bind(("127.0.0.1", 0))
                    break
                await asyncio.sleep(PORT_WAIT_S)
        self.port = sock.getsockname()[1]
        sock6 = None
        with contextlib.suppress(OSError):
            sock6 = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
            sock6.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock6.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
            sock6.bind(("::1", self.port))
        if sock6 is not None and sock6.getsockname()[1] != self.port:
            sock6.close()
            sock6 = None
        self.allowed_hosts = {f"{name}:{self.port}" for name in (HOST, "localhost", "127.0.0.1", "[::1]")}

        # 2. the app: one security check in front of every route
        app = web.Application(middlewares=[self.guard])
        app.add_routes([
            web.get("/", self.index),
            web.get("/reader", self.reader),
            web.get("/ws", self.websocket),
            web.post("/api/login", self.login),
            web.get("/api/status", self.status),
            web.post("/api/{command}", self.command),
        ])
        if (DIST / "assets").is_dir():  # hashed JS/CSS/fonts from the Vue build
            app.router.add_static("/assets", DIST / "assets", follow_symlinks=False)
        # no access log: URLs never end up in files; F199: open requests get 3 s at a stop (aiohttp: 60 s)
        self.runner = web.AppRunner(app, access_log=None, shutdown_timeout=3.0)
        await self.runner.setup()
        await web.SockSite(self.runner, sock).start()
        if sock6 is not None:
            await web.SockSite(self.runner, sock6).start()

        # 3. tell `python run.py ui` where we are
        ui_token()
        paths.write_text_atomic(port_file(), str(self.port))
        logger.info("web UI on http://%s:%d (ipv6 %s)", HOST, self.port, "on" if sock6 else "off")
        return self.port

    async def stop(self) -> None:
        """Close live connections, stop the server and remove the port file."""
        for ws in list(self.sockets):
            await ws.close()
        if self.runner:
            await self.runner.cleanup()
        port_file().unlink(missing_ok=True)

    # ----- security -----

    @web.middleware
    async def guard(self, request: web.Request, handler):
        """Every request passes here first: host, origin, login and CSRF checks, then security headers."""
        # 1. only our own address (blocks DNS rebinding: evil.com resolving to 127.0.0.1)
        if request.host not in self.allowed_hosts:
            return web.Response(status=403, text="wrong host")
        # 2. a browser always says which page made the request; it must be ours
        origin = request.headers.get("Origin")
        if origin is not None and origin not in {f"http://{host}" for host in self.allowed_hosts}:
            return web.Response(status=403, text="wrong origin")
        # 3. data and commands need the login cookie (the page itself and its files don't)
        private = request.path.startswith(("/api/", "/ws")) and request.path != "/api/login"
        if private and not self.logged_in(request):
            return web.json_response({"ok": False, "error": "not logged in: open Jarvis with `python run.py ui`"},
                                     status=401)
        # 4. CSRF: another site's form can't add a custom header without CORS, and we never allow CORS
        if request.method == "POST" and request.headers.get("X-Jarvis") != "1":
            return web.Response(status=403, text="missing X-Jarvis header")
        response = await handler(request)
        if not isinstance(response, web.WebSocketResponse):
            response.headers.update({
                "Content-Security-Policy": READER_CSP if request.path == "/reader" else CSP,
                "X-Content-Type-Options": "nosniff",
                "Referrer-Policy": "no-referrer", "X-Frame-Options": "DENY", "Cache-Control": "no-store"})
        return response

    def logged_in(self, request: web.Request) -> bool:
        """True if the request carries the right token cookie (constant-time compare)."""
        return hmac.compare_digest(request.cookies.get(COOKIE, ""), ui_token())

    # ----- routes -----

    async def index(self, request: web.Request) -> web.StreamResponse:
        """The page shell (no data in it; data comes over /ws after login), or how to build it."""
        page = DIST / "index.html"
        if not page.exists():
            return web.Response(text=NOT_BUILT, content_type="text/plain")
        return web.FileResponse(page)

    async def reader(self, request: web.Request) -> web.StreamResponse:
        """The answer reader's page shell (D214), like index()."""
        page = DIST / "reader.html"
        if not page.exists():
            return web.Response(text=NOT_BUILT, content_type="text/plain")
        return web.FileResponse(page)

    async def login(self, request: web.Request) -> web.Response:
        """Swap the token from `python run.py ui` for a cookie the page can't read (HttpOnly) or leak (Strict)."""
        body = await read_json(request)
        if not hmac.compare_digest(str(body.get("token", "")), ui_token()):
            logger.warning("web UI login with a wrong token")
            return web.json_response({"ok": False, "error": "wrong token"}, status=401)
        response = web.json_response({"ok": True})
        response.set_cookie(COOKIE, ui_token(), httponly=True, samesite="Strict", path="/", max_age=30 * 86400)
        return response

    async def status(self, request: web.Request) -> web.Response:
        """Same as `ctl status`: a GET so the page can check its login."""
        return web.json_response({"ok": True, "result": self.snapshot()})

    async def command(self, request: web.Request) -> web.Response:
        """POST /api/<command> with JSON arguments -> the same handler `ctl` uses, with origin "ui"."""
        name = request.match_info["command"]
        if name not in self.handlers:
            return web.json_response({"ok": False, "error": f"unknown command {name!r}"}, status=404)
        args = await read_json(request)
        try:
            result = await self.handlers[name](args or {}, "ui")
        except Exception as error:  # a bad command must never take the daemon down
            return web.json_response({"ok": False, "error": str(error)}, status=400)
        return web.json_response({"ok": True, "result": result})

    async def websocket(self, request: web.Request) -> web.WebSocketResponse:
        """Live events: a snapshot first, then everything the daemon publishes, in order."""
        ws = web.WebSocketResponse(heartbeat=20, timeout=2.0)  # F199: a close waits 2 s for the page, not 10 s
        await ws.prepare(request)
        self.sockets.add(ws)
        queue = self.bus.subscribe()  # subscribe before the snapshot so nothing falls in between
        reader = asyncio.create_task(self.drain(ws))
        try:
            await ws.send_json({"v": 1, "event": "snapshot", **self.snapshot()})
            while not ws.closed:
                getter = asyncio.create_task(queue.get())
                done, _ = await asyncio.wait({getter, reader}, return_when=asyncio.FIRST_COMPLETED)
                if reader in done:  # the browser went away
                    getter.cancel()
                    break
                await ws.send_json(getter.result())
        except ConnectionError:
            pass
        finally:
            self.bus.unsubscribe(queue)
            self.sockets.discard(ws)
            reader.cancel()
        return ws

    async def drain(self, ws: web.WebSocketResponse) -> None:
        """Read (and ignore) what the browser sends, so we notice when it closes. Commands use /api."""
        async for message in ws:
            if message.type in (WSMsgType.CLOSE, WSMsgType.ERROR):
                break
