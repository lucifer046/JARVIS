#!/usr/bin/env python3
"""The Native Messaging host for the Jarvis WhatsApp extension (v1.19, D103): a plain pipe.

Chrome starts this when the extension calls connectNative("com.jarvis.whatsapp") (only that extension
may: the allowed_origins in the host manifest, installed by `python setup.py --whatsapp`). It connects
to the Jarvis daemon's WhatsApp socket and passes messages both ways, unchanged:

    Chrome  <- 4-byte length + JSON (Chrome's Native Messaging framing) ->  this host
    host    <- one JSON object per line ->  $XDG_RUNTIME_DIR/jarvis/whatsapp.sock  (jarvis/whatsapp/channel.py)

It understands nothing and decides nothing: the daemon asks, the extension answers. Standard library only
(Chrome runs it with the system Python, outside Jarvis's .venv). It exits when either side goes away; the
extension starts it again a little later. Nothing is written to disk.
"""

import json
import os
import socket
import struct
import sys
import threading
import time

MAX_TO_CHROME = 1024 * 1024  # Chrome refuses a message from a host larger than 1 MB


def socket_path() -> str:
    """The daemon's WhatsApp socket (the same rule as jarvis/core/paths.py runtime_dir)."""
    runtime = os.environ.get("XDG_RUNTIME_DIR", "").strip()
    base = runtime if runtime else os.path.join(os.environ.get("JARVIS_HOME") or os.path.expanduser("~/.jarvis"), "run")
    return os.path.join(base, "jarvis", "whatsapp.sock")


def to_chrome(message: dict) -> None:
    """One framed message to the extension (stdout)."""
    data = json.dumps(message, ensure_ascii=False).encode()
    if len(data) > MAX_TO_CHROME:
        data = json.dumps({"id": message.get("id"), "error": "message too large for Chrome"}).encode()
    sys.stdout.buffer.write(struct.pack("=I", len(data)) + data)
    sys.stdout.buffer.flush()


def from_chrome():
    """Framed messages from the extension (stdin), one at a time, until Chrome closes the pipe."""
    while header := sys.stdin.buffer.read(4):
        if len(header) < 4:
            return
        (length,) = struct.unpack("=I", header)
        yield sys.stdin.buffer.read(length)


def connect() -> socket.socket | None:
    """Connect to the daemon; a few tries in case Jarvis is just starting. None if it isn't running."""
    for _ in range(3):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.connect(socket_path())
            return sock
        except OSError:
            sock.close()
            time.sleep(1)
    return None


def pipe_to_jarvis(sock: socket.socket) -> None:
    """Extension -> daemon: each framed message becomes one JSON line."""
    for data in from_chrome():
        try:
            line = json.dumps(json.loads(data), ensure_ascii=False) + "\n"  # one line, whatever its contents
        except ValueError:
            continue
        sock.sendall(line.encode())


def pipe_to_chrome(sock: socket.socket) -> None:
    """Daemon -> extension: each JSON line becomes one framed message."""
    with sock.makefile("rb") as lines:
        for line in lines:
            try:
                to_chrome(json.loads(line))
            except ValueError:
                continue


def main() -> int:
    """Connect, then pipe both ways until either side closes."""
    sock = connect()
    if sock is None:
        to_chrome({"error": "Jarvis isn't running"})
        return 1
    # either direction ending ends the host: the extension reconnects with a fresh one
    for work in (pipe_to_jarvis, pipe_to_chrome):
        threading.Thread(target=lambda w=work: (w(sock), os._exit(0)), daemon=True).start()
    threading.Event().wait()
    return 0


if __name__ == "__main__":
    sys.exit(main())
