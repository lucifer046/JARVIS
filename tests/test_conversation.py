"""v1.8 daemon side: turn history, corrections, settings + write-only keys, vocab, and the 'speaking' state."""

import asyncio
import json
import stat

import pytest

import main
from jarvis.brain import orchestrator
from jarvis.core import config, paths
from jarvis.stt import repair


def with_daemon(check):
    """Run a real muted daemon, give async check(daemon) the conversation + command table, stop it."""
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


def test_spoken_correction_is_a_control_word():
    decision = orchestrator.decide("No, I said Rekha Verma.")
    assert (decision.tier, decision.action, decision.arg) == ("control", "correct", "Rekha Verma")
    assert orchestrator.decide("I said").tier == "placeholder"  # nothing after "I said": not a correction


def test_turns_are_timed_and_kept(capsys):
    async def check(daemon):
        await daemon.commands["ask"]({"text": "tell me a joke"}, "ui")
        await daemon.conversation.turn
        return await daemon.commands["history"]({}, "ui")

    turns = with_daemon(check)
    last = turns[-1]
    assert last["text"] == "tell me a joke" and last["status"] == "done"
    assert last["reply"].startswith("I can't answer that right now")  # tests never reach Claude
    assert last["ms"]["decided"] <= last["ms"]["first_words"] <= last["ms"]["total"]
    saved = (paths.folder("data") / "turns.jsonl").read_text().splitlines()
    assert json.loads(saved[-1])["text"] == "tell me a joke"  # kept for the Timeline after a restart


def test_correction_teaches_a_name(capsys):
    async def check(daemon):
        return await daemon.commands["correct"]({"heard": "Reka", "meant": "Rekha Verma"}, "ui")

    assert "Rekha Verma" in with_daemon(check)
    assert repair.vocabulary()[0] == "Rekha Verma"  # newest first: sent to the cloud as a keyterm
    entry = json.loads((paths.folder("data") / "corrections.jsonl").read_text().splitlines()[-1])
    assert entry["heard"] == "Reka" and entry["meant"] == "Rekha Verma"


def test_keys_are_write_only(capsys):
    async def check(daemon):
        await daemon.commands["set_secret"]({"name": "GROQ_API_KEY", "value": "gsk_test_value_123"}, "ui")
        settings = await daemon.commands["settings"]({}, "ui")
        with pytest.raises(ValueError):
            await daemon.commands["set_secret"]({"name": "HOME", "value": "x"}, "ui")
        return settings

    settings = with_daemon(check)
    assert settings["secrets"]["GROQ_API_KEY"] is True
    assert "gsk_test_value_123" not in json.dumps(settings)  # the value never goes back to a client
    assert config.secret("GROQ_API_KEY") == "gsk_test_value_123"
    assert stat.S_IMODE(paths.secrets_file().stat().st_mode) == 0o600


def test_vocab_and_audition_validation(capsys):
    async def check(daemon):
        names = await daemon.commands["vocab"]({"names": ["IIKT", "Rekha Verma", "IIKT"]}, "ui")
        with pytest.raises(ValueError):
            await daemon.commands["audition"]({"voice": "Z9"}, "ui")
        return names

    assert with_daemon(check) == ["IIKT", "Rekha Verma"]


def test_answer_outside_a_turn_ends_idle(capsys):
    """Regression (v1.8): answering from the web page left the state stuck on 'speaking'."""
    async def check(daemon):
        await daemon.commands["do"]({"kind": "shell.run", "args": {"command": "true"}}, "ui")  # asks
        await daemon.commands["no"]({}, "ui")
        return daemon.state.state

    assert with_daemon(check) == "idle"
