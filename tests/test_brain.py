"""The brain's front door (v1.7): control words, the orchestrator, and what the daemon does with them."""

import asyncio
import socket

import pytest

import main
import setup
from jarvis.brain import orchestrator
from jarvis.brain.fastpath import control


@pytest.mark.parametrize("text, action", [
    ("Stop.", "cancel"), ("Jarvis, stop please", "cancel"), ("hey jarvis never mind", "cancel"),
    ("Say that again?", "repeat"), ("text only", "mute_voice"), ("Voice on.", "unmute_voice"),
    ("Hands-free", "hands_free"),
])
def test_control_words(text, action):
    assert control.match(text) == action


@pytest.mark.parametrize("text", ["stop the music", "open chrome", "cancel my meeting", "", "jarvis"])
def test_not_control_words(text):
    assert control.match(text) is None  # only whole requests are control words


def test_orchestrator_routes():
    assert orchestrator.decide("stop").tier == "control"
    decision = orchestrator.decide("open chrome on workspace two")
    assert decision.tier == "placeholder" and decision.text == "open chrome on workspace two"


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
    """The Super+Z line is added once (with a backup) and removed cleanly; other lines are untouched."""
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
    assert text.count('o.bind("SUPER + Z"') == 1 and "ctl talk toggle" in text
    assert list(tmp_path.glob("bindings.lua.bak.*"))  # backup made before the change
    assert (tmp_path / "plugins" / "jarvis.assistant").is_symlink()
    assert ["omarchy", "plugin", "enable", "jarvis.assistant"] in commands
    setup.undo_desktop()
    assert bindings.read_text() == 'o.bind("SUPER + B", "Browser", { launch = "chromium" })\n'
    assert not (tmp_path / "plugins" / "jarvis.assistant").exists()
