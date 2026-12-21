"""Deleting, editing and tagging in WhatsApp (v1.19: D106, F141, F142): the delete and edit windows, the new words
of an edit, @mentions. Moved out of test_whatsapp_modes.py to keep that file under the size limit. Every name is
made up; the extension is FakeLink."""

import time

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.actions.registry import Action
from jarvis.brain import orchestrator
from jarvis.services import whatsapp, whatsapp_direct
from jarvis.whatsapp import community
from tests.test_whatsapp_modes import fresh_state  # noqa: F401  (the autouse fixture: a demo community)
from tests.test_whatsapp_reply import EVENTS, claude_with, run

# ---------- deleting Jarvis's own message (D106) ----------

def now() -> str:
    """The time right now, as WhatsApp writes it. Read when the test runs, not when the file is imported: on CI a
    test may start more than 10 minutes after import, and the delete window (10 min) then refused the message."""
    return time.strftime("%H:%M, %d/%m/%Y")


def sent_now(group: str, text: str, message_id: str, ago: float = 0) -> None:
    """One of Jarvis's sends, as actions/whatsapp.py records it."""
    wa_actions.SENT.append({"at": time.time() - ago, "group": group, "text": text, "message_id": message_id,
                            "status": "sent", "deleted": False, "described": "", "auto": False})


def test_a_delete_without_a_message_id_finds_jarvis_s_last_send_in_that_group():
    # live bug (2026-11-16): Claude asked for a delete without the id; the yes was refused with a wrong reason
    sent_now(EVENTS, "first", "AAA1")
    sent_now("Tech Wing", "elsewhere", "BBB2")

    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.delete_own", {"group": EVENTS, "text": "first"}, "claude"))
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].message == "Deleted it for everyone."
        assert link.asked[-1] == ("delete_own", {"group": EVENTS, "message": "AAA1", "text": "first"})  # that group's

    run(steps)


def test_delete_the_last_message_i_sent_finds_yours_whoever_typed_it(monkeypatch):
    # D107: "delete the last message I sent" = your newest message there, typed by you or sent by Jarvis
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")

    async def steps(conv, link):
        conv.whatsapp = link
        link.newest_own = {"found": True, "id": "CCC3", "text": "typed on my phone", "time": now()}
        text, failed = await whatsapp.tool(conv, {"op": "delete", "group": "events team"})
        assert not failed and 'Delete your message "typed on my phone" in Events Team for everyone?' in text
        assert [c for c, _ in link.asked] == ["last_own"]  # only looked: nothing deleted before the yes
        await conv.answer(True, "voice")
        assert link.asked[-1] == ("delete_own", {"group": EVENTS, "message": "CCC3", "text": "typed on my phone"})
        # too old for your delete time (10 minutes)
        old = time.strftime("%H:%M, %d/%m/%Y", time.localtime(time.time() - 3600))
        link.newest_own = {"found": True, "id": "DDD4", "text": "old one", "time": old}
        text, failed = await whatsapp.tool(conv, {"op": "delete", "group": "events"})
        assert failed and "more than 10 minutes old" in text and not conv.gate.pending
        # none of yours there
        link.newest_own = {"found": False}
        text, failed = await whatsapp.tool(conv, {"op": "delete", "group": "tech"})
        assert failed and "can't see a message of yours in Tech Wing" in text

    run(steps)


def test_the_delete_time_is_yours_to_set_and_is_checked_again_after_the_yes():
    sent_now(EVENTS, "old", "AAA1", ago=11 * 60)
    assert "more than 10 minutes ago" in wa_actions.deletable(EVENTS)[1]
    community.set_limits({"undo_minutes": 30})
    assert wa_actions.deletable(EVENTS)[0]["message_id"] == "AAA1"
    with pytest.raises(ValueError):
        community.set_limits({"undo_minutes": 0})

    async def steps(conv, link):
        outcome = await conv.gate.submit(Action("whatsapp.delete_own", {"group": EVENTS, "text": "old"}, "voice"))
        community.set_limits({"undo_minutes": 5})  # shortened while the question was open
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert done[0].status == "failed" and "more than 5 minutes ago" in done[0].message and not link.asked

    run(steps)


def test_whatsapp_actions_are_never_reached_through_run_action_or_find_action():
    from jarvis.brain.claude import tools

    with pytest.raises(ValueError, match="only through the whatsapp tool"):
        tools.to_actions("run_action", {"kind": "whatsapp.send", "args": {"group": EVENTS, "text": "hi"}})
    assert "whatsapp." not in tools.to_actions("find_action", {"query": "whatsapp send delete message"})


# ---------- editing your own message (F141) and tagging people (F142) ----------

def test_edit_the_last_message_changes_it_in_place_after_a_yes(monkeypatch):
    """F141 (11-23 15:51): "Edit the last send message. It's Rahul, not Hush" deleted the message and sent a new
    one. Now op edit reads back old -> new, and on yes WhatsApp's own Edit changes that same message."""
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")

    async def steps(conv, link):
        conv.whatsapp = link
        link.newest_own = {"found": True, "id": "EEE5", "text": "Hush, make the reel today", "time": now()}
        text, failed = await whatsapp.tool(conv, {"op": "edit", "group": "events", "old": "hush", "new": "Rahul"})
        assert not failed and ('from "Hush, make the reel today" to "Rahul, make the reel today"' in text), text
        assert [c for c, _ in link.asked] == ["last_own"]  # only looked: nothing changed before the yes
        await conv.answer(True, "voice")
        assert link.asked[-1] == ("edit_own", {"group": EVENTS, "message": "EEE5", "text": "Hush, make the reel today",
                                               "new": "Rahul, make the reel today"})
        assert not any(c in ("delete_own", "send") for c, _ in link.asked)  # never delete + send

    run(steps)


def test_an_edit_that_is_too_old_or_names_no_words_in_the_message_does_nothing(monkeypatch):
    """F141: WhatsApp edits only for 15 minutes; words that aren't in the message get a question, not a guess."""
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")

    async def steps(conv, link):
        conv.whatsapp = link
        old = time.strftime("%H:%M, %d/%m/%Y", time.localtime(time.time() - 20 * 60))
        link.newest_own = {"found": True, "id": "FFF6", "text": "see you at 5", "time": old}
        text, failed = await whatsapp.tool(conv, {"op": "edit", "group": "events", "old": "5", "new": "6"})
        assert failed and "more than 15 minutes old" in text and "Don't delete or resend" in text
        link.newest_own = {"found": True, "id": "GGG7", "text": "see you at 5", "time": now()}
        text, failed = await whatsapp.tool(conv, {"op": "edit", "group": "events", "old": "Hush", "new": "Rahul"})
        assert failed and "which words to change" in text and not conv.gate.pending

    run(steps)


def test_the_new_words_of_an_edit():
    """F141: old -> new replaces whole words, any capitals, every time; text = the whole new message."""
    assert whatsapp_direct.edited_words("Hush, the reel. Thanks hush!", {"old": "hush", "new": "Rahul"}) \
        == "Rahul, the reel. Thanks Rahul!"
    assert whatsapp_direct.edited_words("Hushed tones", {"old": "hush", "new": "Rahul"}) == ""  # not a whole word
    assert whatsapp_direct.edited_words("anything", {"text": "  the whole  new message "}) == "the whole new message"


def test_tags_are_read_from_the_users_words():
    """F142: "tag Rahul and Riya", "tag everyone": names in order, everyone = WhatsApp's @all, no repeats."""
    assert whatsapp_direct.tag_list("Rahul, @Riya and rahul") == ["Rahul", "Riya"]
    assert whatsapp_direct.tag_list("everyone") == ["all"] and whatsapp_direct.tag_list("") == []


def test_a_tagged_send_reads_back_who_is_tagged_and_asks_the_extension_to_mention_them(monkeypatch):
    """F142: "tag Rahul and say make the reel": the read-back names Rahul, and the extension gets the tags."""
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")
    claude_with(monkeypatch, "Make the reel today.")

    async def steps(conv, link):
        conv.whatsapp = link
        text, failed = await whatsapp.tool(conv, {"op": "send", "group": "events", "text": "Make the reel today.",
                                                  "tag": "Rahul"})
        assert not failed and "tagging Rahul" in text, text
        await conv.answer(True, "voice")
        cmd, args = link.asked[-1]
        assert cmd == "send" and args["tags"] == ["Rahul"] and args["text"] == "Make the reel today."

    run(steps)


def test_people_from_the_last_check_help_speech_hear_their_names(monkeypatch):
    """F140 (11-23): "Rahul" was heard as "Hush", then "Rahool". The senders of the last check join the speech
    engine's keyterms after the group names (never phone numbers)."""
    monkeypatch.setitem(whatsapp.LAST, "groups", [{"name": EVENTS, "items": [
        {"sender": "Rahul Kumar"}, {"sender": "+91 98765 43210"}, {"sender": "Rahul Kumar"}, {"sender": "Asha"}]}])
    terms = whatsapp.group_keyterms()
    assert terms[-2:] == ["Rahul Kumar", "Asha"] and not any("98765" in t for t in terms)


def test_an_all_tag_left_as_plain_words_is_said_never_passed_off_as_done():
    """F144 (11-23 17:28): an "@all" that wasn't a real mention was reported as an all-tag. When the extension says
    @all stayed as plain words (the group has no @all for you), the result says so."""
    async def steps(conv, link):
        async def request(cmd, args=None, timeout=0, test=False):
            link.asked.append((cmd, dict(args or {})))
            return {"id": "true_x_200", "status": "sent", "text": "@all join the meet", "plain_tags": ["all"]}
        link.request = request
        outcome = await conv.gate.submit(Action("whatsapp.send", {"group": EVENTS, "text": "join the meet",
                                                                  "tags": ["all"]}, "voice"))
        done = await conv.gate.answer(outcome.token, True, "voice")
        assert "Sent to Events Team." in done[0].message and "went as plain words" in done[0].message
        assert link.asked[-1][1]["tags"] == ["all"]
        assert wa_actions.SENT[-1]["text"] == "@all join the meet"  # as shown: a later delete finds it

    run(steps)
