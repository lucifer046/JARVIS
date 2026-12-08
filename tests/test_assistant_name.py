"""v1.42 (D274): the assistant's own name. Renamed (Friday), it answers to that name and to Jarvis, says and shows
the new name in place of "Jarvis", hears it right, and leaves paths, commands and keys alone."""

import asyncio

import pytest

from jarvis.actions import builtin
from jarvis.brain.claude import prompts
from jarvis.brain.fastpath import control, rules
from jarvis.core import config
from jarvis.stt import repair


@pytest.fixture
def friday():
    config.set_value("assistant.name", "Friday")
    yield
    config.set_value("assistant.name", "Jarvis")


def test_jarvis_is_said_and_shown_as_the_new_name_but_paths_and_commands_stay(friday):
    said = config.addressed("Jarvis can do it, sir. Run jarvis doctor; your files are in ~/.jarvis (JARVIS_HOME). "
                            "JARVIS READY. Jarvis's shell.")
    assert said == ("Friday can do it, sir. Run jarvis doctor; your files are in ~/.jarvis (JARVIS_HOME). "
                    "FRIDAY READY. Friday's shell.")


def test_nothing_changes_while_it_is_called_jarvis():
    assert config.assistant_name() == "Jarvis"
    assert config.named("Jarvis is ready.") == "Jarvis is ready."


def test_it_answers_to_its_new_name_and_still_to_jarvis(friday):
    assert control.normalise("hi Friday, what's next?") == "what's next"
    assert control.normalise("hey jarvis what's next") == "what's next"
    assert rules.match("Hello Friday, volume 30") == ("volume.set", {"level": "30"})
    assert control.about_jarvis("restart Friday") == "restart"


def test_the_speech_engine_expects_the_name_first(friday):
    assert repair.keyterms()[0] == "Friday"


def test_change_your_name_by_voice_and_back():
    assert rules.match("change your name to friday") == ("jarvis.setting", {"key": "assistant.name",
                                                                            "value": "Friday"})
    assert rules.match("Hey Friday, call yourself Optimus Prime.")[1]["value"] == "Optimus Prime"
    assert rules.match("rename yourself to Jarvis")[1]["value"] == "Jarvis"  # the trailing name isn't dropped here
    assert builtin._set({"key": "assistant.name", "value": "  edith!! "}) == "Very well. From now on, my name is edith."
    assert config.assistant_name() == "edith"
    builtin._set({"key": "assistant.name", "value": ""})
    assert config.assistant_name() == "Jarvis"  # blank = Jarvis again


def test_the_names_are_checked_when_saved_from_a_screen():
    from jarvis.ipc.commands import Commands

    class Conv:
        class handsfree:
            on = False

        def apply_setting(self, key, value):
            pass

    commands = Commands.__new__(Commands)
    commands.conv = Conv()
    asyncio.run(commands.cmd_set({"key": "assistant.name", "value": "Optimus  Prime"}, "web"))
    assert config.get("assistant.name") == "Optimus Prime"
    with pytest.raises(ValueError):
        asyncio.run(commands.cmd_set({"key": "assistant.name", "value": "1234"}, "web"))
    asyncio.run(commands.cmd_set({"key": "assistant.name", "value": ""}, "web"))
    assert config.get("assistant.name") == "Jarvis"


def test_claude_is_told_its_name(friday):
    prompt = prompts.system_prompt()
    assert prompt.startswith("You are Friday,") and "never Jarvis" in prompt
    config.set_value("assistant.name", "Jarvis")
    assert "never Jarvis" not in prompts.system_prompt()
