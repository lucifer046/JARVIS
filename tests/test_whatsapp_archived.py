"""Community groups kept in WhatsApp's Archived folder (v1.46 part 15, D315): the daemon's side.

The saved `archived` flag, what the extension is told, which archived results a check keeps, when a rising number on
the Archived entry starts a check, and what is said when a group can't be put back. The extension's side is in
tests/test_whatsapp_archived_page.py. Every name is made up; nothing touches WhatsApp.
"""

import asyncio
import json
from pathlib import Path

import pytest

from jarvis.services import whatsapp, whatsapp_archived, whatsapp_due
from jarvis.whatsapp import channel, community

EVENTS, QUIET, STUDY = "Events Team", "Quiet Club", "Study Circle"


@pytest.fixture(autouse=True)
def groups():
    """Demo Council with two groups, and one group in no community (Study Circle)."""
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": QUIET}])
    community.add_groups([{"name": STUDY}])
    whatsapp_archived.LAST.update(unread=None, pending=None, at=None)


def flag(name: str) -> bool:
    """The saved archived flag of one group."""
    return next(g["archived"] for g in community.load()["groups"] if g["name"] == name)


# ---------- the saved flag ----------

def test_the_archived_flag_is_saved_kept_and_never_set_for_a_group_in_no_community():
    assert [flag(n) for n in (EVENTS, QUIET, STUDY)] == [False, False, False]
    assert community.set_archived({QUIET: True, STUDY: True, "Nobody": True}) is True
    assert [flag(n) for n in (EVENTS, QUIET, STUDY)] == [False, True, False]  # a standalone group is never archived
    assert community.set_archived({QUIET: True}) is False  # nothing changed: nothing saved
    # confirming the community again keeps what is known; a chooser that saw a group in Archived says so
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": QUIET}])
    assert flag(QUIET) is False  # a confirm that doesn't say a group is archived clears a stale flag (I1)
    community.confirm("Demo Council", [{"name": EVENTS, "archived": True}, {"name": QUIET}])
    assert [flag(EVENTS), flag(QUIET)] == [True, False]
    assert community.add_groups([{"name": "Book Club", "archived": True}])["groups"][-1]["archived"] is False


def test_the_extension_is_told_the_community_groups_and_the_archived_ones():
    """allowed.communityGroups (the only groups looked for in Archived) and allowed.archived; a standalone group is in
    neither, and worker.js passes both on (a field it drops is refused by the page)."""
    community.set_archived({QUIET: True})
    community.set_mode(EVENTS, "off")
    sent = []

    class Writer:
        def write(self, data):
            sent.append(json.loads(data))

        async def drain(self):
            pass

        def is_closing(self):
            return False

    async def body():
        link = channel.Channel()
        link.writer = Writer()
        await link.send_allowed()

    asyncio.run(body())
    args = sent[0]["args"]
    assert args["communityGroups"] == [QUIET] and args["archived"] == [QUIET]
    assert STUDY in args["listed"] and STUDY in args["groups"]
    worker = (Path(__file__).parent.parent / "extension" / "jarvis-whatsapp" / "worker.js").read_text()
    assert "message.args.communityGroups" in worker and "message.args.archived" in worker


# ---------- what a check keeps ----------

def test_archived_results_outside_the_community_groups_are_dropped():
    settings = community.load()
    counts = [{"group": EVENTS, "unread": 1}, {"group": QUIET, "unread": 2, "archived": True},
              {"group": STUDY, "unread": 3, "archived": True}, {"group": "Stranger", "unread": 4, "archived": True},
              {"group": STUDY, "unread": 3}]
    kept = whatsapp_archived.only_community(settings, counts)
    assert [(c["group"], c.get("archived", False)) for c in kept] == [(EVENTS, False), (QUIET, True), (STUDY, False)]
    community.set_mode(QUIET, "off")  # a group that is off is not read, in Archived either
    assert QUIET not in [c["group"] for c in whatsapp_archived.only_community(community.load(), counts)]


def test_a_check_reads_an_archived_group_drops_a_standalone_one_and_notes_where_groups_are(monkeypatch):
    from jarvis.brain import orchestrator

    asked, allowed_told = [], []

    class Link:
        connected = True

        async def send_allowed(self):
            allowed_told.append(1)

        async def request(self, cmd, args=None, timeout=0, test=False):
            asked.append((cmd, dict(args or {})))
            if cmd == "unread":  # the extension wrongly reports an archived group in no community too
                return {"groups": [{"group": QUIET, "unread": 2, "time": "", "archived": True},
                                   {"group": STUDY, "unread": 3, "time": "", "archived": True}], "partial": False}
            if cmd == "read":
                return {"group": args["group"], "messages": [{"id": "m1", "from_me": False, "sender": "Asha",
                                                              "time": "10:00", "text": "hi", "type": "text"}]}
            return {"names": []}

    class Conv:
        whatsapp = Link()

    async def haiku(system, text, *_, **__):
        return '{"summary": "Hi.", "items": []}'

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    asyncio.run(whatsapp.check(Conv()))
    assert [a["group"] for c, a in asked if c == "read"] == [QUIET]  # never the standalone group
    assert flag(QUIET) is True and flag(STUDY) is False and allowed_told == [1]  # the extension knows it is archived


def test_a_check_says_when_archived_could_not_be_looked_in():
    class Link:
        connected = True

        async def request(self, cmd, args=None, timeout=0, test=False):
            return {"groups": [], "partial": False, "archived_problem": "I couldn't find WhatsApp's Archived folder"}

    class Conv:
        whatsapp = Link()

    said = asyncio.run(whatsapp.check(Conv()))
    assert said == "Nothing new in your WhatsApp groups. (I couldn't find WhatsApp's Archived folder, so I skipped " \
                   "your archived groups.)"


def test_a_check_says_when_the_owners_archived_view_could_not_be_opened_again():
    class Link:
        connected = True

        async def request(self, cmd, args=None, timeout=0, test=False):
            return {"groups": [], "partial": False, "archived_left_closed": True}

    class Conv:
        whatsapp = Link()

    said = asyncio.run(whatsapp.check(Conv()))
    assert "I couldn't open your Archived folder again after looking" in said


# ---------- the real-time trigger ----------

def test_the_archived_number_triggers_a_check_only_when_it_rises_and_a_group_is_archived():
    settings = community.load()
    assert whatsapp_archived.rose(2, settings) is False  # the first look only remembers
    community.set_archived({QUIET: True})
    settings = community.load()
    assert [whatsapp_archived.rose(n, settings) for n in (2, 3, 3, 1, 2)] == [False, True, False, False, True]
    assert whatsapp_archived.rose(None, settings) is False and whatsapp_archived.LAST["unread"] is None
    assert whatsapp_archived.rose(True, settings) is False  # not a number
    community.set_archived({QUIET: False})  # no confirmed group is archived: nobody's rise matters
    assert [whatsapp_archived.rose(n, community.load()) for n in (1, 5)] == [False, False]


def test_a_rise_needs_a_quiet_spell_and_a_cooldown_before_it_starts_a_check():
    """I3: a rise waits for settle_s; after a check it started, no other for 5 minutes (the rise waits and then fires
    once); a number that falls to 0 forgets a waiting rise."""
    community.set_archived({QUIET: True})
    settings = community.load()
    settings["realtime"]["settle_s"] = 60  # the quiet time this test walks through (the default is 20 since D336)
    due = whatsapp_archived.due
    assert due(1, settings, 0) is False  # the first look only remembers
    assert due(2, settings, 10) is False  # a rise, but the quiet time has not passed
    assert due(2, settings, 40) is False
    assert due(3, settings, 50) is False  # another rise restarts the quiet time
    assert due(3, settings, 100) is False  # 50 s quiet: not yet
    assert due(3, settings, 111) is True  # 61 s quiet: a check starts
    assert due(3, settings, 120) is False  # nothing pending
    assert due(4, settings, 130) is False and due(4, settings, 200) is False  # rise, settled, but cooling down
    assert due(4, settings, 111 + whatsapp_archived.COOLDOWN_S + 1) is True  # the cooldown is over: it fires once
    assert due(0, settings, 800) is False and due(1, settings, 801) is False  # 0 -> 1: a new rise, quiet time again
    assert due(0, settings, 810) is False and whatsapp_archived.LAST["pending"] is None


def test_the_realtime_loop_starts_one_check_for_a_rise_every_look(monkeypatch):
    """A rise at every look (a busy archived chat) starts one normal check, not one per look."""
    community.set_archived({QUIET: True})
    settings = community.load()
    settings["realtime"]["settle_s"] = 0
    community.save(settings)
    answers = [{"groups": [], "archived_unread": n} for n in (1, 2, 3, 4, 5, 6)]
    checks = []

    class Link:
        async def request(self, cmd, args=None, timeout=0, open_if_needed=True):
            if not answers:
                raise asyncio.CancelledError
            return answers.pop(0)

    class Conv:
        whatsapp = Link()

    async def fake_check(conv, counts=None, **_):
        checks.append(counts)
        return ""

    async def in_background(conv, work, periodic=False):
        return await work

    monkeypatch.setattr(whatsapp_due, "REALTIME_EVERY_S", 0)
    monkeypatch.setattr(whatsapp_due, "realtime_due", lambda conv, settings: True)
    monkeypatch.setattr(whatsapp, "check", fake_check)
    monkeypatch.setattr(whatsapp, "_in_background", in_background)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(whatsapp_due.realtime_checks(Conv()))
    assert checks == [None]  # a normal check (no counts: it scans, Archived included), once


# ---------- every unread answer is filtered where it is received (I4) ----------

def test_every_caller_of_unread_gets_no_archived_group_outside_the_community_groups(monkeypatch):
    """I4: the channel drops an archived result that is not a confirmed community group, so check(), the inbox and the
    unread command (all of which ask through it) never see one."""
    from jarvis.actions import inbox
    from jarvis.actions import whatsapp as wa_actions
    from jarvis.ipc import whatsapp_commands
    from tests.test_whatsapp import fake_host

    answer = {"groups": [{"group": QUIET, "unread": 2, "archived": True},
                         {"group": STUDY, "unread": 3, "archived": True},
                         {"group": EVENTS, "unread": 1}, {"group": STUDY, "unread": 4}], "partial": False}

    async def body():
        link = channel.Channel()
        await link.start()
        _, writer, task, _ = await fake_host(lambda r: {"id": r["id"], "ok": True, "result": answer})
        for _ in range(100):
            if link.connected:
                break
            await asyncio.sleep(0.01)
        wa_actions.use(link, asyncio.get_running_loop())
        direct = await link.request("unread")
        commands = whatsapp_commands.WhatsAppCommands()
        commands.whatsapp = link
        listed = await commands.cmd_whatsapp_unread({}, "ui")
        text, _note = await asyncio.to_thread(inbox.whatsapp_part)
        task.cancel()
        writer.close()
        await link.stop()
        return direct, listed, text

    direct, listed, text = asyncio.run(body())
    for found in (direct, listed):
        assert [(c["group"], c.get("archived", False)) for c in found["groups"]] == [(QUIET, True), (EVENTS, False),
                                                                                       (STUDY, False)]
    assert "Quiet Club (2)" in text and "Events Team (1)" in text and "Study Circle (4)" in text
    assert "Study Circle (3)" not in text


def test_a_command_that_found_the_group_unarchived_clears_its_stale_flag():
    """I1: the extension says the group was not archived when the command began: the saved flag is cleared."""
    from tests.test_whatsapp import fake_host

    community.set_archived({QUIET: True})

    async def body():
        link = channel.Channel()
        await link.start()
        reply = {"id": "m1", "archived_now": False}
        _, writer, task, _ = await fake_host(lambda r: {"id": r["id"], "ok": True, "result": reply})
        for _ in range(100):
            if link.connected:
                break
            await asyncio.sleep(0.01)
        await link.request("send", {"group": QUIET, "text": "hi"})
        task.cancel()
        writer.close()
        await link.stop()

    asyncio.run(body())
    assert flag(QUIET) is False


# ---------- a group that can't be put back ----------

def test_a_send_says_when_an_archived_group_could_not_be_put_back():
    from jarvis.actions import whatsapp as wa_actions

    class Link:
        connected = True

        async def request(self, cmd, args=None, timeout=0, test=False):
            return {"id": "m1", "status": "sent", "rearchive_failed": "I clicked it but can't see the change"}

    async def body():
        wa_actions.use(Link(), asyncio.get_running_loop())
        return await asyncio.to_thread(wa_actions.deliver, QUIET, "On it")

    reply = asyncio.run(body())
    assert reply["archive_note"]
    said = wa_actions.said_after(reply, "Quiet Club")
    assert said == "Sent to Quiet Club. WhatsApp moved Quiet Club out of Archived and I couldn't put it back."
    unchecked = wa_actions.said_after({**reply, "archive_note": "", "archive_unchecked": True}, "Quiet Club")
    assert unchecked == "Sent to Quiet Club. I couldn't check whether Quiet Club is still archived."
    assert wa_actions.said_after({**reply, "archive_note": ""}, "Quiet Club") == "Sent to Quiet Club."


# ---------- the probe ----------

def test_the_archived_probe_is_a_command_that_names_no_group():
    from jarvis.ipc import whatsapp_commands
    from tests.test_whatsapp_chats import FakeLink

    assert "probe_archived" in channel.COMMANDS and "probe_archived" not in channel.GROUP_COMMANDS
    commands = whatsapp_commands.WhatsAppCommands()
    commands.whatsapp = FakeLink({"probe_archived": {"entry": False, "putBack": True}})
    assert asyncio.run(commands.cmd_whatsapp_probe_archived({}, "cli")) == {"entry": False, "putBack": True}
    assert commands.whatsapp.asked[0][0] == "probe_archived"


def test_find_community_passes_on_a_folder_left_closed():
    """M7: the owner's Archived view couldn't be reopened after Find community looked: the answer says so."""
    from jarvis.ipc import whatsapp_commands
    from tests.test_whatsapp_chats import FakeLink

    commands = whatsapp_commands.WhatsAppCommands()
    commands.whatsapp = FakeLink({"list_communities": {"communities": ["Demo Council"], "scanned": 3,
                                                       "archived_left_closed": True}})
    answer = asyncio.run(commands.cmd_whatsapp_find_community({"name": "Demo Council"}, "ui"))
    assert answer["archived_left_closed"] is True and answer["community"] == "Demo Council"
