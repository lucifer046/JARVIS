"""Choosing chats over IPC (v1.46 part 3, D312): several communities, their groups, and standalone groups.

The commands the web UI calls: add / remove a community, list and confirm one community's groups, list the standalone
groups not yet confirmed, add and remove a standalone group. Every change tells the extension the new allowed list.
"""

import asyncio

import pytest

from jarvis.ipc import phone, whatsapp_commands
from jarvis.whatsapp import community


class FakeLink:
    """Stands in for the extension's channel: counts send_allowed calls and answers requests from a table."""

    connected = True
    hello: dict = {}

    def __init__(self, answers: dict | None = None):
        self.allowed_sent = 0
        self.answers = answers or {}
        self.asked: list[tuple] = []

    async def send_allowed(self) -> None:
        self.allowed_sent += 1

    async def request(self, cmd: str, args: dict | None = None, **_) -> dict:
        self.asked.append((cmd, args))
        answer = self.answers[cmd]
        if isinstance(answer, Exception):
            raise answer
        return answer


def make(answers: dict | None = None):
    """The command table with a fake extension link."""
    commands = whatsapp_commands.WhatsAppCommands()
    commands.whatsapp = FakeLink(answers)
    return commands


def run(coro):
    return asyncio.run(coro)


def test_add_and_remove_community_commands():
    commands = make()
    run(commands.cmd_whatsapp_add_community({"name": "Demo Council"}, "ui"))
    done = run(commands.cmd_whatsapp_add_community({"name": "Core Team"}, "ui"))
    assert done["communities"] == ["Demo Council", "Core Team"]
    run(commands.cmd_whatsapp_confirm({"community": "Core Team", "groups": [{"name": "Events Team"}]}, "ui"))
    done = run(commands.cmd_whatsapp_remove_community({"name": "Core Team"}, "ui"))
    assert done["communities"] == ["Demo Council"] and done["groups"] == []
    listed = run(commands.cmd_whatsapp({}, "ui"))
    assert listed["communities"] == ["Demo Council"] and "community" not in listed


def test_add_groups_command_refuses_a_duplicate_name():
    commands = make()
    run(commands.cmd_whatsapp_confirm({"community": "Core Team", "groups": [{"name": "Events Team"}]}, "ui"))
    before = community.load()
    with pytest.raises(ValueError, match="already"):
        run(commands.cmd_whatsapp_add_groups({"groups": [{"name": "Events Team"}]}, "ui"))
    assert community.load() == before  # nothing saved
    done = run(commands.cmd_whatsapp_add_groups({"groups": [{"name": "Design Team"}]}, "ui"))
    assert [g["community"] for g in done["groups"]] == ["Core Team", ""]
    done = run(commands.cmd_whatsapp_remove_group({"group": "Design Team"}, "ui"))
    assert [g["name"] for g in done["groups"]] == ["Events Team"]


def test_removing_a_community_resends_the_allowed_list():
    commands = make()
    run(commands.cmd_whatsapp_add_community({"name": "Core Team"}, "ui"))
    sent = commands.whatsapp.allowed_sent
    run(commands.cmd_whatsapp_remove_community({"name": "Core Team"}, "ui"))
    assert commands.whatsapp.allowed_sent == sent + 1
    run(commands.cmd_whatsapp_add_groups({"groups": [{"name": "Design Team"}]}, "ui"))
    run(commands.cmd_whatsapp_remove_group({"group": "Design Team"}, "ui"))
    assert commands.whatsapp.allowed_sent == sent + 3


def test_groups_and_confirm_take_the_community_they_are_for():
    answers = {"list_groups": {"groups": [{"name": "Events Team", "announcements": False}], "scanned": 9}}
    commands = make(answers)
    with pytest.raises(ValueError):
        run(commands.cmd_whatsapp_groups({"community": "Core Team"}, "ui"))  # not one of the owner's communities
    run(commands.cmd_whatsapp_add_community({"name": "Core Team"}, "ui"))
    found = run(commands.cmd_whatsapp_groups({"community": "Core Team"}, "ui"))
    assert found["scanned"] == 9 and commands.whatsapp.asked[-1] == ("list_groups", {"community": "Core Team"})
    run(commands.cmd_whatsapp_confirm({"community": "Core Team", "groups": found["groups"]}, "ui"))
    with pytest.raises(ValueError):
        run(commands.cmd_whatsapp_confirm({"groups": found["groups"]}, "ui"))  # no community named


def test_chats_lists_only_standalone_groups_not_yet_confirmed_and_passes_a_refusal_on():
    commands = make({"list_chats": {"chats": [{"name": "Design Team", "kind": "group"},
                                             {"name": "Tech Wing", "kind": "group"}], "scanned": 12}})
    run(commands.cmd_whatsapp_add_groups({"groups": [{"name": "Tech Wing"}]}, "ui"))
    assert run(commands.cmd_whatsapp_chats({}, "ui")) == {"chats": [{"name": "Design Team", "kind": "group"}],
                                                          "scanned": 12}
    commands = make({"list_chats": RuntimeError("WhatsApp's Groups filter wasn't found")})
    with pytest.raises(RuntimeError, match="Groups filter"):
        run(commands.cmd_whatsapp_chats({}, "ui"))


def test_find_community_looks_for_a_saved_one_and_keeps_its_groups():
    fancy = "𝘋𝘦𝘮𝘰 𝘊𝘰𝘶𝘯𝘤𝘪𝘭"
    commands = make({"list_communities": {"communities": [fancy, "Other Club"], "scanned": 5}})
    with pytest.raises(ValueError):
        run(commands.cmd_whatsapp_find_community({"name": "Demo Council"}, "ui"))  # not added yet
    run(commands.cmd_whatsapp_add_community({"name": "Demo Council"}, "ui"))
    found = run(commands.cmd_whatsapp_find_community({"name": "Demo Council"}, "ui"))
    assert found["matches"] == [fancy] and found["community"] == fancy
    assert community.load()["communities"] == [fancy]


def test_changing_chats_is_the_owners_alone():
    commands = make()
    with pytest.raises(PermissionError):
        run(commands.cmd_whatsapp_add_community({"name": "Core Team"}, "remote:abc"))
    with pytest.raises(PermissionError):
        run(commands.cmd_whatsapp_remove_group({"group": "X"}, "remote:abc"))
    assert "whatsapp_add_community" not in phone.PHONE_OK and "whatsapp_add_community" not in phone.SIGNED_OK
