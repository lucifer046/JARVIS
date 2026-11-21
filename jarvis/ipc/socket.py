"""jarvis.sock: how the overlay, the bar panel, the web UI and `ctl` talk to the daemon.

One JSON object per line (JSON-lines), versioned, every request carries an id and an origin:
  request  {"v": 1, "id": "7", "origin": "cli", "cmd": "ask", "args": {"text": "hi"}}
  reply    {"v": 1, "id": "7", "ok": true, "result": {...}}      or  {"v": 1, "id": "7", "ok": false, "error": "..."}
  events   {"v": 1, "event": "state", "rev": 3, "state": "thinking", ...}   after a "subscribe" request
The server side runs inside the daemon; the client side (request / watch) is plain blocking code for the CLI.
"""

import asyncio
import contextlib
import itertools
import json
import os
import socket as _socket
from collections.abc import Awaitable, Callable
from pathlib import Path

from jarvis.core import log, paths
from jarvis.core.events import PROTOCOL_VERSION, Bus

logger = log.get("ipc")
Handler = Callable[[dict, str], Awaitable[object]]  # (args, origin) -> result


def socket_path() -> Path:
    """$XDG_RUNTIME_DIR/jarvis/jarvis.sock."""
    return paths.runtime_dir() / "jarvis.sock"


def _line(message: dict) -> bytes:
    """One message as a JSON line (compact, newline-terminated, bytes)."""
    return (json.dumps(message, separators=(",", ":")) + "\n").encode()


# ---------- server (inside the daemon) ----------

async def serve(handlers: dict[str, Handler], bus: Bus, snapshot: Callable[[], dict]) -> asyncio.base_events.Server:
    """Start listening on jarvis.sock. `snapshot()` is sent first to every subscriber."""
    path = socket_path()
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.unlink(missing_ok=True)  # safe: the daemon lock guarantees no other daemon owns it

    async def handle(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """One client connection: answer requests line by line until it closes or subscribes."""
        try:
            while line := await reader.readline():
                reply, subscribe = await _answer(line, handlers)
                writer.write(_line(reply))
                await writer.drain()
                if subscribe:  # this connection now only receives events
                    await _stream(writer, bus, snapshot)
                    return
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()

    server = await asyncio.start_unix_server(handle, path=str(path))
    path.chmod(0o600)  # only you can talk to your Jarvis
    logger.info("listening on %s", path)
    return server


async def _answer(line: bytes, handlers: dict[str, Handler]) -> tuple[dict, bool]:
    """Check and run one request line. Returns (reply, wants_events)."""
    # 1. it must be JSON
    try:
        request = json.loads(line)
    except json.JSONDecodeError:
        return {"v": PROTOCOL_VERSION, "id": None, "ok": False, "error": "not valid JSON"}, False
    rid = request.get("id")
    fail = {"v": PROTOCOL_VERSION, "id": rid, "ok": False}
    # 2. same protocol version, and an origin (voice, ui, cli, remote:…) for logging and safety rules
    if request.get("v") != PROTOCOL_VERSION:
        return {**fail, "error": f"protocol version must be {PROTOCOL_VERSION}"}, False
    origin, cmd = request.get("origin"), request.get("cmd")
    if not isinstance(origin, str) or not origin:
        return {**fail, "error": "every request needs an origin"}, False
    # 3. "subscribe" switches this connection to events; anything else runs a command handler
    if cmd == "subscribe":
        return {"v": PROTOCOL_VERSION, "id": rid, "ok": True, "result": "subscribed"}, True
    if cmd not in handlers:
        return {**fail, "error": f"unknown command {cmd!r}; try 'help'"}, False
    try:
        result = await handlers[cmd](request.get("args") or {}, origin)
    except Exception as error:  # a bad command must never take the daemon down
        # F87: the overlay keeps polling (ram, status) while Jarvis restarts: expected, so not a warning
        log_it = logger.info if str(error) == "Jarvis is shutting down" else logger.warning
        log_it("command %s from %s failed: %s", cmd, origin, error)
        return {**fail, "error": str(error)}, False
    return {"v": PROTOCOL_VERSION, "id": rid, "ok": True, "result": result}, False


async def _stream(writer: asyncio.StreamWriter, bus: Bus, snapshot: Callable[[], dict]) -> None:
    """Send the snapshot, then every event, until the listener disconnects."""
    queue = bus.subscribe()  # subscribe first, then send the snapshot: nothing can fall in between
    try:
        writer.write(_line({"v": PROTOCOL_VERSION, "event": "snapshot", **snapshot()}))
        await writer.drain()
        while True:
            writer.write(_line(await queue.get()))
            await writer.drain()
    finally:
        bus.unsubscribe(queue)


# ---------- client (CLI, scripts, tests) ----------

_ids = itertools.count(1)


def _connect(timeout: float) -> _socket.socket:
    """Open a client connection to jarvis.sock, with a clear error if Jarvis isn't running."""
    sock = _socket.socket(_socket.AF_UNIX, _socket.SOCK_STREAM)
    sock.settimeout(timeout)
    try:
        sock.connect(str(socket_path()))
    except (FileNotFoundError, ConnectionRefusedError) as error:
        sock.close()
        raise ConnectionError("Jarvis is not running (start it with: python run.py)") from error
    except OSError as error:  # e.g. a socket path longer than Linux allows (~108 characters)
        sock.close()
        raise ConnectionError(f"can't reach Jarvis at {socket_path()}: {error}") from error
    return sock


def request(cmd: str, args: dict | None = None, origin: str = "cli", timeout: float = 10) -> object:
    """Send one command and return its result. Raises ConnectionError or RuntimeError."""
    with _connect(timeout) as sock, sock.makefile("rwb") as stream:
        rid = f"{os.getpid()}-{next(_ids)}"
        stream.write(_line({"v": PROTOCOL_VERSION, "id": rid, "origin": origin, "cmd": cmd, "args": args or {}}))
        stream.flush()
        line = stream.readline()
    if not line:
        raise ConnectionError("Jarvis closed the connection")
    reply = json.loads(line)
    if not reply.get("ok"):
        raise RuntimeError(reply.get("error", "unknown error"))
    return reply.get("result")


def watch(origin: str = "cli", timeout: float | None = None):
    """Yield every event from the daemon (the first one is a full snapshot). Ends when the daemon stops."""
    with _connect(10) as sock, sock.makefile("rwb") as stream:
        stream.write(_line({"v": PROTOCOL_VERSION, "id": "watch", "origin": origin, "cmd": "subscribe"}))
        stream.flush()
        sock.settimeout(timeout)
        stream.readline()  # the "subscribed" reply
        for line in stream:
            yield json.loads(line)
