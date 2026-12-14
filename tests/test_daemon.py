"""The daemon end to end, in-process: socket commands, events, errors, lock and clean shutdown."""

import asyncio
import json
import socket
import time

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
        # F236: the daemon answers while it still starts (the sound library loads in a thread): wait for it
        for _ in range(100):
            if ipc.request("status")["state"] != "starting":
                break
            time.sleep(0.05)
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


def test_a_command_during_shutdown_gets_a_plain_refusal(capsys):
    """F6 (11-17 02:08): an overlay answer during shutdown failed with "cannot schedule new futures after
    shutdown". Once shutdown begins, every command says Jarvis is shutting down, and nothing new starts."""
    async def scenario():
        daemon = main.Daemon()
        task = asyncio.create_task(daemon.run())
        for _ in range(100):
            if ipc.socket_path().exists():
                break
            await asyncio.sleep(0.02)
        answer = daemon.commands["answer"]
        daemon.stop.set()
        # run() wakes and refuses commands before closing anything. F248: start-up may still be finishing (the sound
        # library loads in a thread after the socket is up, F236), so wait for the refusal instead of two ticks
        for _ in range(250):
            if daemon.commands["answer"] is not answer:
                break
            await asyncio.sleep(0.02)
        with pytest.raises(RuntimeError, match="shutting down"):
            await daemon.commands["answer"]({"yes": True}, "overlay")
        await task
        return answer is not daemon.commands["answer"]

    paths.ensure()
    assert asyncio.run(scenario())


def test_a_suspend_is_not_reported_as_a_stalled_event_loop():
    """F7: the ~2 s "stall" at every wake-up was the suspend (boot clock jumped, monotonic didn't)."""
    import main

    assert round(main.loop_lag_ms(0.0, 0.0, 0.3, 0.3)) == 200  # a real 200 ms stall
    assert main.loop_lag_ms(0.0, 0.0, 2.0, 1800.0) == 0.0  # slept half an hour: not a stall


def test_a_clock_change_is_measured_but_normal_time_is_not():
    """F8: start lines stamped hours off (clock set after boot). A wall-clock jump is now measured and logged."""
    import main

    assert abs(main.clock_jump_s(100.0, 1000.0, 100.1, 1000.1)) < 0.001  # time simply ran on
    assert round(main.clock_jump_s(100.0, 1000.0, 100.1, 1000.1 + 3 * 3600)) == 3 * 3600  # synced 3 h ahead


def test_a_stall_logs_where_the_event_loop_is_stuck(caplog, monkeypatch):
    """F92 (11-21 10:49, 3611 ms): the lag check only saw a stall after it ended. The watcher thread logs the
    loop thread's stack while it is stuck, once per stall, so the blocking call is named."""
    import threading
    import time

    def slow_blocking_part():
        time.sleep(0.8)  # like a synchronous subprocess.run on the loop

    monkeypatch.setattr(main, "BEAT", {"at": 0.0})
    stop = threading.Event()
    watcher = threading.Thread(target=main.watch_stalls, args=(threading.get_ident(), stop), daemon=True)
    watcher.start()
    with caplog.at_level("WARNING", logger="jarvis.daemon"):
        main.BEAT["at"] = time.monotonic()
        slow_blocking_part()
        time.sleep(0.25)  # the heartbeat is still old: the same stall is not logged twice
    stop.set()
    watcher.join(1)
    dumps = [r.getMessage() for r in caplog.records if "stalled" in r.getMessage()]
    assert len(dumps) == 1 and "slow_blocking_part" in dumps[0]


def test_a_loop_waiting_in_its_selector_is_not_a_stall(caplog, monkeypatch):
    """F441 (12-01 12:00:09, 2794 ms, a second before "system woke up"): a loop that only waits in select/poll is
    idle, not stuck, so nothing is logged."""
    import selectors
    import threading
    import time

    monkeypatch.setattr(main, "BEAT", {"at": 0.0})
    stop = threading.Event()
    watcher = threading.Thread(target=main.watch_stalls, args=(threading.get_ident(), stop), daemon=True)
    watcher.start()
    with caplog.at_level("WARNING", logger="jarvis.daemon"), selectors.DefaultSelector() as idle:
        main.BEAT["at"] = time.monotonic()
        idle.select(timeout=0.8)  # the event loop waiting for its next event
    stop.set()
    watcher.join(1)
    assert not [r for r in caplog.records if "stalled" in r.getMessage()]


def test_the_chosen_safety_level_survives_a_restart():
    """D150 (owner's choice 2026-11-21, replaces D128's reset): "free" stays free after a restart, like any level.
    The level is only in config.toml, and nothing at start writes it any more."""
    import inspect

    import main
    from jarvis.core import config

    assert not hasattr(main, "reset_free_level")
    assert 'set_value("safety.level"' not in inspect.getsource(main)  # the start never writes the level
    for level in ("free", "ask", "task"):
        config.set_value("safety.level", level)
        assert config.get("safety.level") == level  # read fresh from config.toml, as after a restart


def test_a_command_during_shutdown_is_logged_quietly(caplog):
    """F87 (11-21 12:40): the overlay's polling during a restart logged a WARNING every time."""
    import asyncio
    import json as json_module
    import logging

    from jarvis.ipc import socket as ipc_socket

    async def stopping(args, origin):
        raise RuntimeError("Jarvis is shutting down")

    line = json_module.dumps({"v": ipc_socket.PROTOCOL_VERSION, "id": 1, "origin": "ui", "cmd": "ram"}).encode()
    with caplog.at_level(logging.INFO):
        reply, _ = asyncio.run(ipc_socket._answer(line, {"ram": stopping}))
    assert reply["ok"] is False and "shutting down" in reply["error"]
    assert not [r for r in caplog.records if r.levelno >= logging.WARNING]


# ---------- F199: a stop never hangs on one part ----------

def test_a_stuck_shutdown_step_is_cut_at_its_limit_and_logged(caplog):
    async def stuck():
        await asyncio.sleep(30)  # a phone that never answers the close

    async def quick():
        await asyncio.sleep(0)

    caplog.set_level("INFO", logger="jarvis.daemon")
    asyncio.run(main.stop_step("phone listener", stuck(), limit=0.6))
    assert "stop: phone listener still busy after 0.6 s, left behind" in caplog.text
    assert "stop: phone listener took 0." in caplog.text  # the time it held the stop up
    caplog.clear()
    asyncio.run(main.stop_step("web UI", quick()))
    assert caplog.text == ""  # a quick step says nothing


def test_the_servers_wait_only_seconds_for_a_close_and_open_requests():
    from jarvis.ipc import phone

    assert phone.CLOSE_WAIT_S <= 2 and phone.SHUTDOWN_WAIT_S <= 3  # aiohttp's own: 10 s per close, 60 s


def test_the_sound_library_is_loaded_off_the_event_loop():
    """F236 (11-28 15:59, 17:37): `import sounddevice` in Speaker.start blocked the loop for 2 s at start. The
    daemon loads it in a thread before the conversation (and its speaker) starts."""
    import inspect
    source = inspect.getsource(main.Daemon.run)
    preload = source.index('run_in_executor(None, importlib.import_module, "sounddevice")')
    assert preload < source.index("self.conversation.start()")
