"""The daemon's end of the link to the WhatsApp extension (v1.19, D103): its own socket, never jarvis.sock.

    channel = Channel()
    await channel.start()                                   # $XDG_RUNTIME_DIR/jarvis/whatsapp.sock (0600)
    health = await channel.request("health")                # -> the extension -> the WhatsApp tab
    await channel.request("read", {"group": "Events", "count": 70})   # refused unless "Events" is inside

How a message travels: the daemon writes one JSON line here -> the Native Messaging host
(extension/jarvis-whatsapp/host.py, started by Chrome) -> the extension's worker -> the content script
in the WhatsApp tab, and the reply comes back the same way.

Why its own socket (whatsapp.md §3): the extension reads text anyone in a group can write, so it must
never be able to send Jarvis a command. Here the daemon asks and the extension only answers: a line that
isn't a reply to an open request (or the extension's hello) is dropped and logged.

The boundary is checked here, before a request leaves (whatsapp.md §4): every command that names a group
must name a confirmed group of the owner's community, and the extension gets the same list to check again.
"""

import asyncio
import contextlib
import itertools
import json

from jarvis.core import log, paths
from jarvis.whatsapp import community

logger = log.get("whatsapp")

# the extension's whole command list (whatsapp.md §6), and which of them name a group
COMMANDS = {"health", "probe", "list_communities", "list_groups", "unread", "read", "send", "react", "poll",
            "delete_own", "allow", "probe_send", "reload",
            "last_own", "clear_box"}  # probe / probe_send: structure (no text); reload:
# the extension re-reads its files from disk after an update (it only reloads itself; nothing on the page)
GROUP_COMMANDS = {"read", "send", "react", "poll", "delete_own", "probe_send", "last_own", "clear_box"}
TEST_ONLY = {"clear_box"}  # never for a community group: only the owner's test chat (the usertest)
TIMEOUT_S = 20  # a read scrolls back through up to 100 messages: give the page time
MAX_LINE = 4 * 1024 * 1024  # 70-100 messages of text fit easily; a bigger line is refused


class Unavailable(Exception):
    """The extension isn't connected (Chrome closed, WhatsApp not open, or not installed yet)."""


class Channel:
    """One connection from the host at a time (a newer one replaces an older one)."""

    def __init__(self) -> None:
        """Nothing runs until start()."""
        self.server: asyncio.base_events.Server | None = None
        self.writer: asyncio.StreamWriter | None = None
        self.pending: dict[str, asyncio.Future] = {}
        self.hello: dict = {}  # what the extension said about itself (its version)
        self._ids = itertools.count(1)

    @staticmethod
    def socket_path():
        """$XDG_RUNTIME_DIR/jarvis/whatsapp.sock: the host connects here."""
        return paths.runtime_dir() / "whatsapp.sock"

    @property
    def connected(self) -> bool:
        """Is the extension connected right now?"""
        return self.writer is not None and not self.writer.is_closing()

    async def start(self) -> None:
        """Listen for the host. Only you can connect (0600, in your private runtime folder)."""
        path = self.socket_path()
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.unlink(missing_ok=True)  # left over from a crash
        self.server = await asyncio.start_unix_server(self._connection, path=str(path), limit=MAX_LINE)
        path.chmod(0o600)

    async def stop(self) -> None:
        """Close the connection and the socket."""
        if self.writer:
            self.writer.close()
        if self.server:
            self.server.close()
        self.socket_path().unlink(missing_ok=True)

    # ---------- asking the extension ----------

    async def request(self, cmd: str, args: dict | None = None, timeout: float = TIMEOUT_S, test: bool = False):
        """Send one command and wait for its result. Raises community.Outside before anything leaves when a
        group isn't inside, Unavailable when the extension isn't there, RuntimeError when it failed.
        test=True (the usertest's test commands only): the group must be exactly the owner's test chat."""
        args = dict(args or {})
        # 1. only the known commands, and only inside the community (the first of two boundary checks)
        if cmd not in COMMANDS:
            raise ValueError(f"unknown WhatsApp command {cmd!r}")
        settings = community.load()
        if cmd in TEST_ONLY and not test:
            raise community.Outside(f"{cmd} is only for your test chat")
        if cmd in GROUP_COMMANDS and test:
            community.check_test(settings, str(args.get("group", "")))
        elif cmd in GROUP_COMMANDS:
            community.check_target(settings, str(args.get("group", "")))
        wanted = community.key(str(args.get("community", "")))
        if cmd == "list_groups" and wanted != community.key(settings["community"]):
            raise community.Outside("that isn't your chosen community")
        if not self.connected:
            raise Unavailable("WhatsApp isn't connected: open WhatsApp in Chrome (Profile 1) with the Jarvis extension")
        # 2. send it, wait for the reply with the same id
        rid = f"w{next(self._ids)}"
        future = asyncio.get_running_loop().create_future()
        self.pending[rid] = future
        try:
            await self._write({"id": rid, "cmd": cmd, "args": args})
            reply = await asyncio.wait_for(future, timeout)
        except TimeoutError:
            # wait_for's own TimeoutError has no text: logs and Jarvis said "failed: " with nothing after it
            raise TimeoutError(f"WhatsApp didn't answer within {timeout:.0f} s") from None
        finally:
            self.pending.pop(rid, None)
        if not reply.get("ok"):
            raise RuntimeError(str(reply.get("error") or "WhatsApp didn't do that"))
        return reply.get("result")

    async def send_allowed(self) -> None:
        """Tell the extension which groups are inside (it checks them again before reading or sending)."""
        if self.connected:
            settings = community.load()
            await self._write({"id": "allow", "cmd": "allow",
                               "args": {"community": settings["community"], "test": settings["test_chat"],
                                        "groups": [g["name"] for g in settings["groups"] if g["mode"] != "off"]}})

    async def _write(self, message: dict) -> None:
        """One JSON line to the host."""
        self.writer.write((json.dumps(message, ensure_ascii=False) + "\n").encode())
        await self.writer.drain()

    # ---------- the host's connection ----------

    async def _connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """A host connected: it replaces any older one; read its lines until it goes away."""
        if self.writer:
            self.writer.close()
        self.writer = writer
        logger.info("WhatsApp extension connected")
        try:
            while line := await reader.readline():
                self._received(line)
        except (ConnectionError, ValueError, asyncio.LimitOverrunError) as error:
            logger.warning("WhatsApp link closed: %s", error)
        finally:
            if self.writer is writer:
                self.writer = None
                for future in self.pending.values():  # nobody will answer these now
                    if not future.done():
                        future.set_exception(Unavailable("WhatsApp disconnected"))
                logger.info("WhatsApp extension disconnected")
            with contextlib.suppress(ConnectionError):
                writer.close()

    def _received(self, line: bytes) -> None:
        """One line from the extension: a reply to an open request, or its hello. Anything else is dropped."""
        try:
            message = json.loads(line)
        except json.JSONDecodeError:
            logger.warning("WhatsApp extension sent something that isn't JSON (dropped)")
            return
        if not isinstance(message, dict):
            return
        if message.get("hello"):  # the extension says which version it is; then it gets the allowed groups
            self.hello = {"version": str(message.get("version", ""))}
            asyncio.get_running_loop().create_task(self.send_allowed())
            return
        future = self.pending.get(str(message.get("id")))
        if future is None or future.done():
            # never a command: the extension can only answer what the daemon asked (whatsapp.md §9)
            logger.warning("WhatsApp extension sent a line that answers nothing (dropped)")
            return
        future.set_result(message)
