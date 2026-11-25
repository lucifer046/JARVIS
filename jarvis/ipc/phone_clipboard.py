"""The PC's clipboard on the phone, automatically (D180, docs/planning/clipboard-sync.md).

    server.clipboard = Feed()                    # ipc/phone.py, one per phone listener
    GET /api/clipboard/next?after=<seq>&boot=<id> # a phone with the switch on: the newest copy, or waits ≤ 50 s

`wl-paste --watch` tells the Feed each time the clipboard changes (one long-running child, started when the first
phone with the switch on asks). The new text is kept IN MEMORY ONLY (never a file, a log, the bus or an alert) and
skipped when it is empty, over CLIPBOARD_MAX characters, the same as before, marked secret by the app that copied it
(`x-kde-passwordManagerHint`, set by KeePassXC and others), or copied while a private window is in front (a
password manager, a bank, a sign-in: hands/screen.PRIVATE_WINDOW). A phone holds one request open (a long-poll)
instead of asking every few seconds.
"""

import asyncio
import contextlib
import secrets

from aiohttp import web

from jarvis.core import log
from jarvis.hands import hyprland, keymouse, screen, tools
from jarvis.ipc import devices

logger = log.get("phone")
CLIPBOARD_MAX = 100_000  # characters (the same limit as the clipboard buttons, D179)
LONG_POLL_S = 50  # a phone's request waits at most this long, then asks again
SECRET_TYPE = "x-kde-passwordManagerHint"  # the mark password managers put on a copied password


def _types() -> list[str]:
    """The kinds of data on the clipboard now ("text/plain", the secret mark …)."""
    try:
        return tools.read(["wl-paste", "--list-types"]).split()
    except RuntimeError:  # an empty clipboard
        return []


def _front() -> str:
    """'app: title' of the window in front ("" when it can't be told)."""
    try:
        window = hyprland.active()
    except (RuntimeError, tools.Unavailable):
        return ""
    return f"{window.app}: {window.title}" if window else ""


class Feed:
    """The newest copy for the phones, numbered (seq), and the watcher that fills it."""

    def __init__(self):
        self.seq, self.text = 0, ""
        self.boot = secrets.token_hex(4)  # this run of Jarvis: after a restart the numbers start again
        self.watcher: asyncio.Task | None = None
        self.unavailable = False  # no wl-paste: nothing to watch
        self._changed = asyncio.Event()
        self._process = None

    # ---------- a copy ----------

    def _read_copy(self) -> str | None:
        """The clipboard's text if it may go to the phone, else None (see the module note). Runs subprocesses: off
        the event loop in the watcher."""
        text = keymouse.clipboard()
        if not text or len(text) > CLIPBOARD_MAX or text == self.text:
            return None
        if SECRET_TYPE in _types() or screen.PRIVATE_WINDOW.search(_front()):
            logger.info("a copy was kept off the phone (secret or private window)")
            return None
        return text

    def take(self, text: str | None) -> bool:
        """Keep a new copy and wake the waiting phones (on the daemon's loop). False when there is none."""
        if text is None:
            return False
        self.seq, self.text = self.seq + 1, text
        self._changed.set()
        self._changed = asyncio.Event()  # the next change wakes whoever waits after this one
        logger.info("a copy is ready for the phone (%d characters)", len(text))  # never the text itself
        return True

    def take_copy(self) -> bool:
        """Read the clipboard now and keep it if it may go to the phone (tests; the watcher does both halves)."""
        return self.take(self._read_copy())

    # ---------- a phone waits ----------

    async def next(self, after: int, boot: str = "", timeout: float = LONG_POLL_S) -> dict:
        """{boot, seq, text} of a copy newer than `after`, at once or when one comes; text None after `timeout`.

        after -1: a phone that just started: only the current number, never the copy already there (it would paste
        an old copy after every phone restart). `boot` from another run of Jarvis: the numbers started again, so
        everything here is new to that phone."""
        if after < 0:
            return {"boot": self.boot, "seq": self.seq, "text": None}
        if boot and boot != self.boot:
            after = 0
        if self.seq <= after:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(self._changed.wait(), timeout)
        return {"boot": self.boot, "seq": self.seq, "text": self.text if self.seq > after else None}

    # ---------- the watcher ----------

    async def ensure_watching(self) -> None:
        """Start `wl-paste --watch` once (it prints a line at each change); nothing when wl-paste is missing."""
        if self.watcher and not self.watcher.done():
            return
        if not tools.have("wl-paste"):
            self.unavailable = True
            logger.info("clipboard to the phone is unavailable: wl-paste is not installed")
            return
        # argument list, no shell; a long-running child by design, ended in stop()
        self._process = await asyncio.create_subprocess_exec(
            "wl-paste", "--watch", "echo", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
        self.watcher = asyncio.create_task(self._watch())

    async def _watch(self) -> None:
        """Each change: read the copy off the loop, then keep it on the loop."""
        loop = asyncio.get_running_loop()
        while self._process and (line := await self._process.stdout.readline()):
            del line  # only a signal: the text is read again with its types and the window in front
            self.take(await loop.run_in_executor(None, self._read_copy))

    async def stop(self) -> None:
        """End the watcher (phone access off, or shutdown)."""
        if self.watcher:
            self.watcher.cancel()
        if self._process and self._process.returncode is None:
            self._process.kill()
            with contextlib.suppress(ProcessLookupError):
                await self._process.wait()
        self.watcher, self._process = None, None


# ---------- the route ----------

def route(server, device_key) -> web.RouteDef:
    """GET /api/clipboard/next?after=N for the PhoneServer: only for a phone whose switch is on."""
    async def next_copy(request: web.Request) -> web.Response:
        """The newest copy, or wait for one (≤ 50 s)."""
        device = request[device_key]
        if not device.clipboard_sync:
            return web.json_response({"ok": False, "error": "clipboard to this phone is off"}, status=403)
        await server.clipboard.ensure_watching()
        try:
            after = int(request.query.get("after", "-1"))
        except ValueError:
            after = -1
        result = await server.clipboard.next(after, request.query.get("boot", ""))
        return web.json_response({"ok": True, "result": result})

    return web.get("/api/clipboard/next", next_copy)


def switch(device_id: str, on: bool) -> str:
    """The per-phone switch (the clipboard_sync command): on/off in devices.json."""
    devices.set_clipboard_sync(device_id, on)
    return "on" if on else "off"
