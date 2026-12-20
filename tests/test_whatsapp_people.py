"""A rule per person (v1.46 part 12, D314): always ask, draft only, or skip, applied whatever the model said.
Moved out of test_whatsapp_modes.py to keep that file under the size limit. Every name is made up."""

import asyncio
import json

import pytest

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.ipc import phone, whatsapp_commands
from jarvis.services import whatsapp_sort
from jarvis.whatsapp import community
from tests.test_whatsapp_modes import NOW, auto_send, fresh_state, sorted_item  # noqa: F401  (autouse fixture)
from tests.test_whatsapp_reply import EVENTS

# ---------- v1.46 part 12 (D314): a rule per person ----------

def test_old_always_ask_people_become_ask_rules():
    """An old whatsapp.toml with always_ask_people loads as rule "ask" for each name, and the first save writes
    the new form without the old key."""
    file = community.settings_file()
    file.write_text('always_ask_people = ["Asha", "Rahul"]\n' + file.read_text())  # top-level keys go first
    settings = community.load()
    assert settings["people"] == [{"name": "Asha", "rule": "ask"}, {"name": "Rahul", "rule": "ask"}]
    assert "always_ask_people" not in settings
    community.save(settings)
    text = file.read_text()
    assert "always_ask_people" not in text and "people" in text
    assert community.load()["people"] == settings["people"]  # the new form reads back the same
    assert community.person_rule(settings, "Rahul Kumar") == "ask" and community.person_rule(settings, "Meena") == ""


def test_the_strictest_matching_rule_wins():
    settings = {"people": [{"name": "Asha", "rule": "skip"}, {"name": "Asha Rao", "rule": "draft"},
                           {"name": "rao", "rule": "ask"}, {"name": " ", "rule": "ask"}]}
    assert community.person_rule(settings, "asha rao") == "ask"
    assert community.person_rule(settings, "Asha Nair") == "skip"
    assert community.person_rule({"people": [{"name": "Asha Rao", "rule": "draft"}]}, "ASHA RAO") == "draft"


def test_draft_rule_drafts_but_never_auto_sends():
    community.set_mode(EVENTS, "auto")
    assert wa_actions.auto_refusal(auto_send()) == ""
    for rule in ("draft", "ask", "skip"):
        community.set_people([{"name": "Asha", "rule": rule}])
        assert "rule for that person" in wa_actions.auto_refusal(auto_send()), rule
    # the sorter keeps a "draft" person's draft, and drops an "ask" person's
    settings = community.load()
    items = [sorted_item(1, "can_answer", "Asha", draft="At 5 pm.")]
    settings["people"] = [{"name": "Asha", "rule": "draft"}]
    assert whatsapp_sort.apply_person_rules(settings, items)[0]["draft"] == "At 5 pm."
    settings["people"] = [{"name": "Asha", "rule": "ask"}]
    kept = whatsapp_sort.apply_person_rules(settings, items)[0]
    assert kept["draft"] == "" and kept["category"] == "needs_you"  # always needs you, no draft
    assert "Asha" in whatsapp_sort.people_text(settings)


def test_skip_rule_leaves_the_digest(monkeypatch):
    """A skipped person's messages are still read, but their items never reach the digest or the "needs you" list."""
    community.set_people([{"name": "Asha", "rule": "skip"}])

    async def haiku(system, text, *_, **__):
        assert "Asha" in system  # the instructions say who is only context
        return json.dumps({"summary": "chat", "items": [
            {"id": "m1", "category": "needs_you", "question_for_you": "Can you pay?", "confidence": 0.9},
            {"id": "m2", "category": "needs_you", "question_for_you": "Can you come?", "confidence": 0.9}]})

    monkeypatch.setattr(orchestrator, "ask_once", haiku)
    messages = [{"id": "false_x_1", "sender": "Asha", "text": "pay please", "time": NOW},
                {"id": "false_x_2", "sender": "Rahul", "text": "come over", "time": NOW}]
    group = asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 2, messages, save=False))
    assert [i["sender"] for i in group["items"]] == ["Rahul"]
    said = whatsapp_sort.digest([{**group, "new": 2}])
    assert "come" in said and "pay" not in said and "1 needs you" in said


def test_skip_rule_still_shows_a_mention_of_you():
    """R11: a skipped person's message that @mentions the owner is kept as needs_you, with no draft."""
    settings = community.load()
    settings["people"] = [{"name": "Asha", "rule": "skip"}]
    tag = {**sorted_item(1, "can_answer", "Asha", draft="Sure."), "mentions_you": True}
    plain = sorted_item(2, "needs_you", "Asha")
    kept = whatsapp_sort.apply_person_rules(settings, [tag, plain])
    assert [i["message_id"] for i in kept] == ["false_x_1"]
    assert kept[0]["category"] == "needs_you" and kept[0]["draft"] == ""


def test_person_rule_change_needs_fingerprint_from_the_phone():
    """whatsapp_people is owner-only: unsigned from the phone is refused, the command itself refuses a phone origin,
    and a signed one saves the rules."""
    from tests.test_phone_server import auth, pair, run_phone

    assert "whatsapp_people" in phone.SIGNED_OK and "whatsapp_people" not in phone.PHONE_OK
    commands = whatsapp_commands.WhatsAppCommands()
    people = [{"name": "Asha", "rule": "ask"}]
    with pytest.raises(PermissionError):
        asyncio.run(commands.cmd_whatsapp_people({"people": people}, "remote:abc"))
    assert community.load()["people"] == []
    done = asyncio.run(commands.cmd_whatsapp_people({"people": people}, "signed:abc"))
    assert done == {"people": people} and community.load()["people"] == people
    with pytest.raises(ValueError):
        asyncio.run(commands.cmd_whatsapp_people({"people": [{"name": "X", "rule": "never"}]}, "ui"))

    async def handler(args, origin):
        return "ok"

    async def check(client, server, conv):
        token = pair()["token"]
        return (await client.post("/api/whatsapp_people", headers=auth(token), json={"people": []})).status

    assert run_phone(check, {"whatsapp_people": handler}) == 403  # plain phone requests can't change it
