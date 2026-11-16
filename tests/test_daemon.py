"""The daemon end to end, in-process: socket commands, events, errors, lock and clean shutdown."""

import asyncio
import json
import socket

import pytest

import main
from jarvis.core import paths
from jarvis.ipc import socket as ipc


def run_with_daemon(check):
    """Start a real Daemon, run `check()` (blocking client code) in a thread, then shut it down."""
    async def scenario():
        daemon = main.Daemon()
        task = asyncio.create_task(daemon.run())
        for _ in range(100):  # wait for the socket
            if ipc.socket_path().exists():
                break
            await asyncio.sleep(0.02)
        try:
            return await asyncio.to_thread(check)
        finally:
            daemon.stop.set()
            await task

    paths.ensure()
    return asyncio.run(scenario())


def test_commands_and_events(capsys):
    def check():
        assert ipc.request("ping") == "pong"
        assert ipc.request("status")["state"] == "idle"
        events = ipc.watch(timeout=5)
        assert next(events)["event"] == "snapshot"
        ipc.request("ask", {"text": "tell me a joke"})
        seen = []
        for event in events:
            seen.append(event)
            if event.get("state") == "idle":
                break
        return seen

    seen = run_with_daemon(check)
    states = [e["state"] for e in seen if e["event"] == "state"]
    assert states == ["thinking", "speaking", "idle"]
    assert any(e["event"] == "caption" and "can't answer that right now" in e["text"] for e in seen)  # no Claude
    assert not ipc.socket_path().exists()  # removed on shutdown


def test_errors_never_kill_the_daemon(capsys):
    def check():
        with pytest.raises(RuntimeError, match="unknown command"):
            ipc.request("bogus")
        with pytest.raises(RuntimeError, match="section.name"):
            ipc.request("set", {"key": "nope", "value": 1})
        raw = socket.socket(socket.AF_UNIX)
        raw.connect(str(ipc.socket_path()))
        raw.sendall(b'{"v": 99, "id": "x", "origin": "test", "cmd": "ping"}\nnot json\n')
        with raw, raw.makefile() as stream:
            replies = stream.readline(), stream.readline()
        assert ipc.request("ping") == "pong"  # still alive
        return [json.loads(r) for r in replies if r]

    replies = run_with_daemon(check)
    assert "protocol version" in replies[0]["error"]


def test_set_changes_config(capsys):
    result = run_with_daemon(lambda: ipc.request("set", {"key": "voice.name", "value": "F3"}))
    assert result == {"voice.name": "F3"}


def test_only_one_daemon():
    paths.ensure()
    first = main.take_lock()
    with pytest.raises(main.AlreadyRunning):
        main.take_lock()
    first.close()
    main.take_lock().close()  # free again once the first one is gone


def test_not_running_message():
    with pytest.raises(ConnectionError, match="not running"):
        ipc.request("ping")
