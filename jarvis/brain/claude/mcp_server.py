"""The MCP server Claude Code starts for the cloud brain: Jarvis's grouped tools, relayed to the daemon.

    python -m jarvis.brain.claude.mcp_server               (started by the claude CLI, never by hand)
    python -m jarvis.brain.claude.mcp_server coding_agent  only these tools (the coding desk, v1.34)
    python -m jarvis.brain.claude.mcp_server --origin=proactive apps …   the proactive mind's calls (D325)

MCP over stdio is newline-delimited JSON-RPC 2.0 with three methods that matter here: initialize,
tools/list and tools/call. That is small enough to write with the standard library, so Jarvis does
not need the `mcp` package and its dependencies (D93).

This process holds no state and runs nothing itself: each tools/call is sent to the daemon over
jarvis.sock as the command "tool" (origin "claude", or the --origin given: "proactive" for the mind, D325); the
daemon turns it into typed Actions and runs them through the safety gate. If the daemon isn't running, the tool
says so.
"""

import base64
import json
import re
import socket
import sys
from pathlib import Path

from jarvis.brain.claude.tools import TOOLS
from jarvis.core import paths
from jarvis.core.events import PROTOCOL_VERSION

CALL_TIMEOUT_S = 60  # an app may take 10 s to open; a question to the user is NOT waited for


ORIGINS = ("claude", "proactive")  # who a tool call may say it comes from (the mind's calls are checked again)


def relay(name: str, arguments: dict, origin: str = "claude") -> tuple[str, bool]:
    """Send one tool call to the daemon; (text for Claude, is_error)."""
    request = {"v": PROTOCOL_VERSION, "id": "tool", "origin": origin, "cmd": "tool",
               "args": {"name": name, "input": arguments}}
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(CALL_TIMEOUT_S)
            sock.connect(str(paths.runtime_dir() / "jarvis.sock"))
            sock.sendall(json.dumps(request).encode() + b"\n")
            with sock.makefile("rb") as stream:
                reply = json.loads(stream.readline())
    except (OSError, ValueError) as error:
        return f"Jarvis isn't reachable ({error}); nothing was done.", True
    if not reply.get("ok"):
        return f"error: {reply.get('error')}", True
    result = reply.get("result") or {}
    return str(result.get("text", "")), bool(result.get("error"))


LOOKS = "looks"  # $XDG_RUNTIME_DIR/jarvis/looks: the only folder a picture is ever read from
_PICTURE = re.compile(r"\n\[image: (\S+look-[0-9a-f]+\.jpg)\]\s*$")


def take_picture(text: str) -> tuple[str, str | None]:
    """A tool result ending in "[image: <path>]" (browser look, v1.22): the text without the marker, and the
    picture as base64. Only files in Jarvis's private looks folder are read, and each is deleted once read."""
    found = _PICTURE.search(text)
    if not found:
        return text, None
    file = Path(found.group(1))
    folder = paths.runtime_dir() / LOOKS
    if file.parent.resolve() != folder.resolve() or not file.is_file():
        return text[:found.start()], None
    picture = base64.b64encode(file.read_bytes()).decode()
    file.unlink(missing_ok=True)
    return text[:found.start()], picture


def answer(request: dict, only: frozenset = frozenset(), origin: str = "claude") -> dict | None:
    """The JSON-RPC reply to one request, or None for a notification (no id: nothing to answer).
    only: when given, the only tools listed AND callable (a process given fewer tools can't call the others).
    origin: who the daemon is told the call comes from."""
    method, rid = request.get("method"), request.get("id")
    if rid is None:
        return None  # e.g. notifications/initialized
    if method == "initialize":
        result = {"protocolVersion": (request.get("params") or {}).get("protocolVersion", "2025-06-18"),
                  "capabilities": {"tools": {}}, "serverInfo": {"name": "jarvis", "version": "1"}}
    elif method == "tools/list":
        result = {"tools": [t for t in TOOLS if not only or t["name"] in only]}
    elif method == "tools/call":
        params = request.get("params") or {}
        if only and str(params.get("name", "")) not in only:
            text, failed = f"error: the tool {params.get('name')} isn't available here", True
        else:
            text, failed = relay(str(params.get("name", "")), params.get("arguments") or {}, origin)
        text, picture = take_picture(text)
        content = [{"type": "text", "text": text}]
        if picture:  # v1.22: browser look's annotated screenshot, as an image Claude can see
            content.append({"type": "image", "data": picture, "mimeType": "image/jpeg"})
        result = {"content": content, "isError": failed}
    elif method == "ping":
        result = {}
    else:
        return {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": f"unknown method {method}"}}
    return {"jsonrpc": "2.0", "id": rid, "result": result}


def main() -> None:
    """Read requests from stdin until Claude Code closes it; answer each on stdout. Tool names given on the command
    line are the only ones offered (the coding desk: coding_agent); --origin=proactive marks the mind's calls."""
    given = [arg.removeprefix("--origin=") for arg in sys.argv[1:] if arg.startswith("--origin=")]
    origin = given[0] if given and given[0] in ORIGINS else "claude"
    only = frozenset(arg for arg in sys.argv[1:] if not arg.startswith("--"))
    for line in sys.stdin:
        if not line.strip():
            continue
        try:
            request = json.loads(line)
        except ValueError:
            continue  # not JSON: nothing sensible to answer
        reply = answer(request, only, origin)
        if reply is not None:
            sys.stdout.write(json.dumps(reply) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
