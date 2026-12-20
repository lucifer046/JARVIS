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
must name a confirmed group (of any of the owner's communities, or a standalone one), and the extension gets the same
list to check again.
"""

import asyncio
import contextlib
import contextvars
import itertools
import json

from jarvis.core import log, paths
from jarvis.whatsapp import community

logger = log.get("whatsapp")

# the extension's whole command list (whatsapp.md §6), and which of them name a group
COMMANDS = {"health", "probe", "list_communities", "list_groups", "list_chats", "unread", "read", "send", "react",
            "poll", "members", "media", "delete_own", "edit_own", "allow", "probe_send", "probe_kinds", "reload",
            "last_own", "clear_box", "open_group", "close_chat", "fresh", "me", "chat", "probe_archived"}
# probe / probe_send / probe_archived: structure (no text; probe_archived opens the Archived folder and puts the page
# back); fresh: unread among the rows on screen, no scrolling (real-time
# checks); me: the owner's WhatsApp name; reload:
# the extension re-reads its files from disk after an update (it only reloads itself; nothing on the page);
# list_chats (v1.46, D312): the groups in no community, for the owner to confirm (names no group, opens nothing)
GROUP_COMMANDS = {"read", "send", "react", "poll", "members", "media", "delete_own", "edit_own", "probe_send",
                  "last_own", "clear_box", "open_group"}
# chat (v1.46 part 10, D313): mute, pin, archive or mark read through the chat row's menu. It touches only the owner's
# own list and reads nothing (opening the chat to check it is a group does mark it read), so a confirmed group
# counts whatever its mode: a switched-off group is how an archived group is brought back. It is checked against the
# whole confirmed list (find_group), not the groups that are on.
LISTED_COMMANDS = {"chat"}
# close_chat names no group: the extension closes the open chat only when it is one of the allowed groups
TEST_ONLY = {"clear_box"}  # never for a community group: only the owner's test chat (the usertest)
TIMEOUT_S = 20  # a read scrolls back through up to 100 messages: give the page time
# 70-100 messages of text fit easily; a bigger line is refused. A media reply carries a file of up to 8 MB as base64
# (a third more, ~10.7 MB): the extension to Chrome's host direction allows it (only host-to-Chrome has the 1 MB cap)
MAX_LINE = 16 * 1024 * 1024
OPEN_WAIT_S = 45  # Chrome start + page load + chat list (F17); F131: after a Jarvis restart the extension took 26 s
# F86 (11-21 12:46): the extension connected at 12:46:05.9, the next step ran 1.8 s later and failed "WhatsApp
# changed its page": the chat list wasn't drawn yet. For this long after a connect, that answer means "still
# loading" and the command is tried again each second (the check runs before anything is done, so it is safe).
LOADING_S = 20
# what the extension says while the app is still starting; worth another try until OPEN_WAIT_S is up
STARTING = ("isn't open in this chrome profile", "logged out", "changed its page", "didn't answer",
            "receiving end", "still loading")


# F38 (11-21 09:43-09:50): a background check found no WhatsApp page and opened the app, seconds after the owner
# closed it. Work nobody asked for runs with this set to True: it never opens the app (it skips the round instead).
BACKGROUND: contextvars.ContextVar[bool] = contextvars.ContextVar("whatsapp_background", default=False)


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
        self.connected_at = 0.0  # loop time of the latest connect (F86: a young page may still be loading)
        self.connections = 0  # F449: how many times the extension has connected (a reload counts)
        self.opener = None  # async function the daemon sets: launches the WhatsApp app, returns "" or a reason (F17)
        # F376: the extension answered but found no WhatsApp page (Chrome is open, WhatsApp was closed); the
        # periodic loop opens it again. A command that works clears it
        self.no_page = False
        self._ids = itertools.count(1)
        self._tasks: set[asyncio.Task] = set()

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

    async def request(self, cmd: str, args: dict | None = None, timeout: float = TIMEOUT_S, test: bool = False,
                      open_if_needed: bool = True):
        """Send one command and wait for its result. Raises community.Outside before anything leaves when a
        group isn't inside, Unavailable when the extension isn't there and the app couldn't be opened (F17: the
        channel starts the owner's WhatsApp app first), RuntimeError when it failed.
        test=True (the usertest's test commands only): the group must be exactly the owner's test chat.
        open_if_needed=False (and inside background work, BACKGROUND): never start the app; Unavailable instead
        (F38)."""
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
        elif cmd in LISTED_COMMANDS:
            community.find_group(settings, str(args.get("group", "")))
        wanted = community.key(str(args.get("community", "")))
        if cmd == "list_groups" and wanted not in [community.key(c) for c in settings["communities"]]:
            raise community.Outside("that isn't your chosen community")
        # 2. send it; when WhatsApp isn't open, start the owner's WhatsApp app and try again (F17)
        if self.connected:
            try:
                return await self._send(cmd, args, timeout)
            except RuntimeError as error:  # the extension is there but no WhatsApp window is open
                said = str(error).lower()
                if "still loading" in said or ("changed its page" in said and self._loading()):
                    return await self._send_when_loaded(cmd, args, timeout, "still loading" in said)  # F86, F308
                if "isn't open" not in str(error).lower():
                    raise
                self.no_page = True
        # 3. only a request the owner made may open the app (F38): background work skips this round
        if not open_if_needed or BACKGROUND.get():
            raise Unavailable("WhatsApp isn't open (not opened for background work)")
        return await self._open_then_send(cmd, args, timeout)

    def _loading(self) -> bool:
        """Did the extension connect less than LOADING_S ago (so WhatsApp may still be drawing its chat list)?"""
        return asyncio.get_running_loop().time() - self.connected_at < LOADING_S

    async def _send_when_loaded(self, cmd: str, args: dict, timeout: float, page_says_loading: bool = False):
        """F86: try the command once a second until the page is drawn or LOADING_S is up (counted from the connect,
        or from now when the page itself says it is still loading, F308: it took over a minute at 12-03 20:55);
        then one plain failure that says WhatsApp is still loading. The extension refuses before doing anything
        while the page isn't ready, so a retry can never send or delete twice."""
        logger.info("WhatsApp is still loading; %s waits for the chat list", cmd)
        loop = asyncio.get_running_loop()
        deadline = (loop.time() if page_says_loading else self.connected_at) + LOADING_S
        while loop.time() < deadline and self.connected:
            await asyncio.sleep(1)
            try:
                return await self._send(cmd, args, timeout)
            except RuntimeError as error:
                if not any(words in str(error).lower() for words in ("still loading", "changed its page")):
                    raise
        raise RuntimeError("WhatsApp is still loading; ask me again in a moment")

    async def _open_then_send(self, cmd: str, args: dict, timeout: float):
        """Launch the WhatsApp app, then send once it is ready. Nothing was done before this point (the extension
        found no page, or isn't connected), so trying again can never send or delete twice."""
        # 1. launch it (through the safety gate); no opener or a refusal = tell the owner why
        reason = await self.opener() if self.opener else "no way to open it"
        if reason:
            raise Unavailable(f"WhatsApp isn't open and I couldn't open it: {reason}")
        # 2. wait for Chrome to start, the extension to connect and the chat list to load
        loop = asyncio.get_running_loop()
        deadline = loop.time() + OPEN_WAIT_S
        last = "WhatsApp didn't open in time"
        while loop.time() < deadline:
            if self.connected:
                try:
                    return await self._send(cmd, args, timeout)
                except RuntimeError as error:
                    last = str(error)
                    if not any(word in last.lower() for word in STARTING):
                        raise  # a real failure, not "still starting"
            await asyncio.sleep(1)
        # 3. out of time: "logged out" here means the QR code is waiting
        raise Unavailable(f"WhatsApp is open but not ready: {last}")

    async def _send(self, cmd: str, args: dict, timeout: float):
        """One command to the connected extension and its reply (the same id comes back)."""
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
        self.no_page = False  # it answered from a WhatsApp page
        result = reply.get("result")
        if isinstance(result, dict) and result.get("chat_left_open"):
            # F237: the work was done, but the chat it opened stayed open (later messages there may be seen)
            logger.warning("WhatsApp %s: the chat stayed open: %s", cmd, result["chat_left_open"])
        if cmd == "unread" and isinstance(result, dict):  # D315: Rule 1 again, for every caller of unread
            result["groups"] = community.only_community_archived(community.load(), result.get("groups") or [])
        if isinstance(result, dict) and result.get("archived_now") is False and args.get("group"):
            # D315: the group was not in Archived when the command started: its flag was stale
            if community.set_archived({str(args["group"]): False}):
                task = asyncio.get_running_loop().create_task(self.send_allowed())
                self._tasks.add(task)  # kept until done: a task nobody holds can be collected half-way
                task.add_done_callback(self._tasks.discard)
        if isinstance(result, dict) and result.get("rearchive_failed"):
            # D315: an archived group was moved out of Archived by the work and could not be put back
            logger.warning("WhatsApp %s: a group is no longer archived and was not put back: %s", cmd,
                           result["rearchive_failed"])
        elif isinstance(result, dict) and result.get("rearchived"):
            logger.info("WhatsApp %s: an archived group was put back in Archived", cmd)
        return result

    async def send_allowed(self) -> None:
        """Tell the extension which groups are inside (it checks them again before reading or sending)."""
        if self.connected:
            settings = community.load()
            await self._write({"id": "allow", "cmd": "allow",
                               "args": {"community": (settings["communities"] or [""])[-1],
                                        "communities": settings["communities"], "test": settings["test_chat"],
                                        "groups": [g["name"] for g in settings["groups"] if g["mode"] != "off"],
                                        "listed": [g["name"] for g in settings["groups"]],
                                        # D315: the community groups (the only ones looked for in Archived) and the
                                        # ones seen there; a group in no community is never in either list
                                        "communityGroups": [g["name"] for g in settings["groups"]
                                                            if g["community"] and g["mode"] != "off"],
                                        "archived": [g["name"] for g in settings["groups"]
                                                     if g["community"] and g["archived"]],
                                        # F475: a group's community, to tell it from a chat of the same name in
                                        # another community (each community can have, say, its own "Sports Team")
                                        "groupCommunity": {g["name"]: g["community"] for g in settings["groups"]
                                                           if g["community"] and g["mode"] != "off"}}})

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
        self.connected_at = asyncio.get_running_loop().time()
        self.connections += 1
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
