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


def test_the_channel_accepts_probe_kinds_and_it_names_no_group():
    """v1.46 part 0: the probe is a known command and, like probe(), is not tied to one group."""
    from jarvis.whatsapp import channel
    assert "probe_kinds" in channel.COMMANDS and "probe_kinds" not in channel.GROUP_COMMANDS


def test_digest_covers_groups_of_two_communities_and_standalone():
    """The digest counts and names groups by name only: it doesn't matter which community, or none, they belong to."""
    from jarvis.services import whatsapp

    def item(name):
        return {"category": "fyi", "question": "", "reason": "", "mentions_you": False, "name": name}

    groups = [{"name": n, "new": 2, "sorted": True, "items": [item(n)]}
              for n in ("Events Team", "Design Team", "Hobby Club")]  # Demo Council, Demo Guild, standalone
    said = whatsapp.digest(groups)
    assert said.startswith("6 new messages in 3 groups.") and "3 are updates" in said
    assert "community" not in said


def test_not_found_wording_for_any_chat():
    """Several communities and standalone groups: the words say "your chats", never "your community's groups"."""
    settings = {"groups": [{"name": "Events Team", "mode": "read", "community": "Demo Council"},
                           {"name": "Hobby Club", "mode": "read", "community": ""}]}
    assert community.not_found(settings, "zzz") == "None of your chats is called zzz."
    with pytest.raises(community.Outside, match="isn't one of your chats"):
        community.find_group(settings, "Nope")


def test_new_groups_are_asked_about_once_and_yes_puts_them_in_auto():
    """F488 (the owner 12-19: "why do I have to say go ahead if it already has a reply ready?"): a new group starts
    read only, so its ready replies were neither sent nor offered. Right after groups are saved, the web page asks
    once about the NEW ones (WhatsAppChats.vue offerAuto): yes sets each to Auto with the mode command, no keeps them
    read only. Groups confirmed before keep their mode; an announcements group is never asked about. This walks the
    same commands the page calls."""
    commands = make()
    run(commands.cmd_whatsapp_add_community({"name": "Core Team"}, "ui"))
    run(commands.cmd_whatsapp_confirm({"community": "Core Team", "groups": [{"name": "Events Team"}]}, "ui"))
    run(commands.cmd_whatsapp_mode({"group": "Events Team", "mode": "draft"}, "ui"))  # the owner's own choice
    before = {g["name"] for g in community.load()["groups"]}
    done = run(commands.cmd_whatsapp_confirm({"community": "Core Team", "groups": [
        {"name": "Events Team"}, {"name": "Tech Wing"}, {"name": "Notices", "announcements": True}]}, "ui"))
    added = [g for g in done["groups"] if g["name"] not in before]
    asked = [g["name"] for g in added if not g["announcements"] and g["mode"] != "auto"]  # the page's filter
    assert asked == ["Tech Wing"] and all(g["mode"] == "read" for g in added)
    for name in asked:  # the owner said Auto
        run(commands.cmd_whatsapp_mode({"group": name, "mode": "auto"}, "ui"))
    modes = {g["name"]: g["mode"] for g in community.load()["groups"]}
    assert modes == {"Events Team": "draft", "Tech Wing": "auto", "Notices": "read"}
    with pytest.raises(ValueError):  # never auto in an announcements group, whatever is asked
        run(commands.cmd_whatsapp_mode({"group": "Notices", "mode": "auto"}, "ui"))
    with pytest.raises(PermissionError):  # only the owner in person changes a mode
        run(commands.cmd_whatsapp_mode({"group": "Tech Wing", "mode": "auto"}, "claude"))


def test_the_page_asks_after_both_ways_of_adding_groups():
    """F488: the question comes after confirming a community's groups and after adding other groups, both through
    save(), and only after the save worked."""
    from pathlib import Path

    page = (Path(__file__).parents[1] / "ui" / "web" / "src" / "components" / "WhatsAppChats.vue").read_text()
    save = page[page.index("async function save()"):page.index("async function offerAuto(")]
    assert '"whatsapp_add_groups"' in save and '"whatsapp_confirm"' in save
    assert "if (done) {" in save and "await offerAuto(done.groups.filter((g) => !before.has(g.name)))" in save
    offer = page[page.index("async function offerAuto("):page.index("</script>")]
    assert '!g.announcements && g.mode !== "auto"' in offer and 'mode: "auto"' in offer
    assert 'no: "Keep read only"' in offer
