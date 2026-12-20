"""The brain's front door (v1.7): control words, the orchestrator, and what the daemon does with them."""

import asyncio
import socket
import time

import pytest

import main
import setup
from jarvis.brain import orchestrator
from jarvis.brain.fastpath import control


@pytest.mark.parametrize("text, action", [
    ("Stop.", "cancel"), ("Jarvis, stop please", "cancel"), ("hey jarvis never mind", "cancel"),
    ("Say that again?", "repeat"), ("text only", "mute_voice"), ("Voice on.", "unmute_voice"),
    ("Hands-free", "hands_free"),
    # owner, 2026-11-17: every usual way of saying it, with or without "mode"
    ("Turn on hands-free mode.", "hands_free"), ("Jarvis, turn off the hands-free mode", "hands_free_off"),
    ("enable hands free", "hands_free"), ("disable hands free mode", "hands_free_off"),
    ("hands-free mode off", "hands_free_off"), ("turn hands free on", "hands_free"), ("push to talk", "hands_free_off"),
])
def test_control_words(text, action):
    assert control.match(text) == action


@pytest.mark.parametrize("text", ["stop the music", "open chrome", "cancel my meeting", "", "jarvis"])
def test_not_control_words(text):
    assert control.match(text) is None  # only whole requests are control words


@pytest.mark.parametrize("text, action", [
    # F350 (12-07 14:23): said with extra words, these went to Claude, which restarted the computer
    ("Just do restart yourself once.", "restart"), ("Can you restart Jarvis?", "restart"),
    ("reboot yourself again please", "restart"), ("restart jarvis", "restart"),
    ("Okay just shut yourself down", "quit"), ("turn yourself off now", "quit"),
])
def test_restarting_jarvis_itself_is_a_control_word(text, action):
    assert control.match(text) == action


@pytest.mark.parametrize("text", [
    "restart yourself and the computer", "restart the computer jarvis", "Jarvis, turn off the wifi",
    "jarvis restart the music", "jarvis stop the music", "restart",  # bare "restart" asks "me or the computer?"
])
def test_restart_words_that_are_not_about_jarvis(text):
    assert control.match(text) is None


def test_claude_can_not_restart_the_computer_for_restart_yourself():
    """F350: if "restart yourself" ever reaches a model, its power restart is refused; the computer's still works."""
    orchestrator._STATE["asked"] = "just do restart yourself once"
    with pytest.raises(ValueError, match="Jarvis itself"):
        orchestrator.tool_actions("power", {"op": "restart"})
    with pytest.raises(ValueError, match="Jarvis itself"):
        orchestrator.tool_actions("power", {"op": "shutdown"})
    orchestrator._STATE["asked"] = "restart my laptop"
    assert [a.kind for a in orchestrator.tool_actions("power", {"op": "restart"})] == ["power.action"]
    orchestrator._STATE["asked"] = ""


def test_orchestrator_routes():
    assert orchestrator.decide("stop").tier == "control"
    decision = orchestrator.decide("put chrome next to the terminal")  # no rule knows it: a brain's request
    assert decision.tier == "placeholder" and decision.text == "put chrome next to the terminal"


def run_daemon(check):
    """Run a real (muted) daemon, call async check(daemon), stop it."""
    async def scenario():
        daemon = main.Daemon()
        task = asyncio.create_task(daemon.run())
        await asyncio.sleep(0.2)
        try:
            return await check(daemon)
        finally:
            daemon.stop.set()
            await task
    return asyncio.run(scenario())


def test_daemon_control_actions(capsys):
    async def check(daemon):
        queue = daemon.bus.subscribe()
        await daemon.conversation.respond("hello there", "test")
        await daemon.conversation.respond("say that again", "test")  # repeat: same reply again
        await daemon.conversation.respond("text only", "test")
        muted = daemon.snapshot()["muted"]
        await daemon.conversation.respond("voice on", "test")
        events = [queue.get_nowait() for _ in range(queue.qsize())]
        return muted, daemon.conversation.muted, events

    muted, still_muted, events = run_daemon(check)
    captions = [e["text"] for e in events if e["event"] == "caption"]
    off = "I can't answer that right now: my brains are switched off (brain.enabled)."  # tests: no Claude
    assert captions[:2] == [off, off]
    assert muted is True and still_muted is False
    turns = [(e["tier"], e["action"]) for e in events if e["event"] == "turn"]
    assert turns[1] == ("control", "repeat") and turns[2] == ("control", "mute_voice")


@pytest.mark.linux_only
def test_sd_notify(tmp_path, monkeypatch):
    path = str(tmp_path / "notify.sock")
    with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as server:
        server.bind(path)
        monkeypatch.setenv("NOTIFY_SOCKET", path)
        main.sd_notify("READY=1")
        assert server.recv(100) == b"READY=1"
    monkeypatch.delenv("NOTIFY_SOCKET")
    main.sd_notify("READY=1")  # outside systemd: does nothing, no error


def test_desktop_install_and_undo(tmp_path, monkeypatch):
    """The line that loads Jarvis's shortcuts (keys.lua, D218) is added once (with a backup) and removed cleanly;
    other lines are untouched."""
    bindings = tmp_path / "bindings.lua"
    bindings.write_text('o.bind("SUPER + B", "Browser", { launch = "chromium" })\n')
    monkeypatch.setattr(setup, "HYPR_BINDINGS", bindings)
    monkeypatch.setattr(setup, "PLUGIN_LINK", tmp_path / "plugins" / "jarvis.assistant")
    monkeypatch.setattr(setup, "SHELL_JSON", tmp_path / "shell.json")
    commands = []
    monkeypatch.setattr(setup, "run", lambda argv: commands.append(argv))
    monkeypatch.setattr(setup.subprocess, "run", lambda *a, **k: type("R", (), {"stdout": "jarvis.assistant"})())
    setup.install_desktop()
    setup.install_desktop()  # second run changes nothing
    text = bindings.read_text()
    assert text.count("pcall(dofile, ") == 1 and "keys.lua" in text
    assert list(tmp_path.glob("bindings.lua.bak.*"))  # backup made before the change
    assert (tmp_path / "plugins" / "jarvis.assistant").is_symlink()
    assert ["omarchy", "plugin", "enable", "jarvis.assistant"] in commands
    setup.undo_desktop()
    assert bindings.read_text() == 'o.bind("SUPER + B", "Browser", { launch = "chromium" })\n'
    assert not (tmp_path / "plugins" / "jarvis.assistant").exists()


def test_a_claude_process_that_ended_by_itself_is_logged(caplog):
    """F30 (11-20 21:12): three "claude started" in 40 s and nothing said why the earlier ones were gone."""
    from types import SimpleNamespace

    from jarvis.brain.claude.agent import Claude

    brain = Claude()
    brain.proc = SimpleNamespace(pid=4242, returncode=1)
    brain.stderr.append("some error")
    brain._note_exit()
    assert any("4242" in r.getMessage() and "exited by itself" in r.getMessage() and "some error" in r.getMessage()
               for r in caplog.records)


def test_a_cut_off_answer_frees_the_claude_process_at_once(monkeypatch):
    """F30 (reproduced 2026-11-21 with the real CLI): a turn cut off while its answer was being spoken left the
    answer stream paused and holding the process's lock, so 2 s later the process was killed and the next request
    started a new one. The stream is now closed with the turn, and the lock is free straight away."""
    import contextlib

    from jarvis.brain import orchestrator

    class Brain:
        """Holds a lock while answering, like the Claude process."""
        def __init__(self):
            self.lock = asyncio.Lock()

        async def ask(self, text, snapshot="", picture=None, carry="", effort=""):
            async with self.lock:
                for n in range(100):
                    yield ("text", f"{n} ")

    from jarvis.core import config

    brain = Brain()
    config.set_value("brain.enabled", True)
    monkeypatch.setitem(orchestrator._STATE, "claude", brain)

    async def scenario():
        async def turn():
            async with contextlib.aclosing(orchestrator.think("count", lambda n, g: None)) as events:
                async for kind, _ in events:
                    if kind == "text":
                        await asyncio.sleep(1)  # speaking a clause
        task = asyncio.create_task(turn())
        await asyncio.sleep(0.05)
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        return brain.lock.locked()

    assert asyncio.run(scenario()) is False



# ---------- usage limits (F491) ----------

LIMIT_NOW = "You've hit your 5-hour limit · resets 11:30pm (Asia/Kolkata)"  # the CLI's wording since 12-19


def test_the_new_limit_wording_is_a_usage_limit():
    """F491: none of the old limit words are in the CLI's new message, so it was taken for an outage (a one-minute
    rest): every Claude brain was tried again each minute for an hour, and the mind backed off on its own."""
    from jarvis.brain.claude import agent

    assert agent.is_limit(LIMIT_NOW) and agent.is_limit("Claude AI usage limit reached")
    assert not agent.is_limit("Connection refused") and not agent.is_limit("the answer is 5")


def test_a_limit_rests_every_claude_brain_until_the_time_it_names(monkeypatch):
    """The rest lasts until the reset (plus a minute), and the reason says "usage limit" for the rest of Jarvis; a
    reset that only just passed, or none that can be read, is the usual 30 minutes, never a day."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    from jarvis.brain import router

    kolkata = ZoneInfo("Asia/Kolkata")
    assert router.reset_in(LIMIT_NOW, datetime(2026, 12, 19, 22, 28, tzinfo=kolkata)) == 63 * 60
    assert router.reset_in(LIMIT_NOW, datetime(2026, 12, 19, 23, 31, tzinfo=kolkata)) is None  # just passed
    assert router.reset_in("limit · resets Dec 23, 4am", datetime(2026, 12, 20, 1, 0)) == 75 * 3600 + 60
    assert router.reset_in("Claude AI usage limit reached") is None
    monkeypatch.setattr(router, "reset_in", lambda why, now=None: 3600.0)
    router.failed("claude", "limited", LIMIT_NOW)
    try:
        for brain in router.SAME_PLAN:
            assert 3500 < router.resting_until(brain) - time.time() <= 3600, brain
        assert router._RESTING["sonnet"][1].startswith("usage limit: You've hit")  # brains are off in tests
    finally:
        router.reset()
