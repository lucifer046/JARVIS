"""How much Jarvis takes part in WhatsApp groups (D336, v1.49): the involvement per group, the sorter's brief and
its reasons, the check before a reply goes out by itself, what each message's decision was and why ("op why"), the
owner's own examples of involvement, and the faster timing. The AI judges; code keeps the hard limits.

Every name here is made up (whatsapp.md §5). No test touches WhatsApp or Claude: FakeLink and fake requests.
"""

import asyncio
import json
import time

from jarvis.actions import whatsapp as wa_actions
from jarvis.brain import orchestrator
from jarvis.services import whatsapp, whatsapp_auto, whatsapp_learn, whatsapp_notes, whatsapp_sort
from jarvis.services.whatsapp_auto import review as REAL_REVIEW  # conftest passes it in every other test
from jarvis.services.whatsapp_sort import left_out as REAL_LEFT_OUT  # conftest turns it off in every other test
from jarvis.whatsapp import community
from tests.test_whatsapp_reply import EVENTS, fresh_state, run  # noqa: F401  (fresh_state: autouse fixture)

NOW = time.strftime("%H:%M, %d/%m/%Y")


def item(n: int, category: str = "can_answer", draft: str = "At 5 pm.", sender: str = "Asha",
         text: str = "When is the meeting?", reason: str = "she asks the owner") -> dict:
    """A sorted message as a check keeps it."""
    return {"category": category, "message_id": f"M{n}", "sender": sender, "mentions_you": False,
            "question": text, "draft": draft, "react": "", "language": "en", "reason": reason, "confidence": 0.9,
            "time": NOW, "text": text}


# ---------- Part 1: the involvement and the brief ----------

def test_join_in_becomes_an_involvement_and_only_you_change_it(tmp_path):
    """An old file's Join in on is Active and off is Normal; quiet, normal and active are the choices; the
    announcements group is always quiet; a new group starts Normal."""
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"},
                                       {"name": "Demo Council", "announcements": True}])
    file = community.settings_file()
    groups = file.read_text(encoding="utf-8").split("[[groups]]")  # a file from before D336: join, no involve
    groups = [groups[0]] + [g.replace('involve = "normal"', "join = true" if '"Tech Wing"' in g else "join = false")
                            for g in groups[1:]]
    file.write_text("[[groups]]".join(groups), encoding="utf-8")
    settings = community.load()
    assert community.involvement(settings, "Tech Wing") == "active"
    assert community.involvement(settings, EVENTS) == "normal"
    assert community.involvement(settings, "Demo Council") == "quiet"  # announcements
    assert community.involvement(settings, "Family") == "quiet"  # not a confirmed group
    assert community.involvement(community.set_involvement(EVENTS, "quiet"), EVENTS) == "quiet"
    assert "join" not in file.read_text(encoding="utf-8")  # written back in the new form
    for wrong, level in (("Demo Council", "active"), (EVENTS, "loud")):
        try:
            community.set_involvement(wrong, level)
        except ValueError:
            continue
        raise AssertionError(f"{wrong} {level} was accepted")


def test_the_brief_carries_the_groups_involvement_and_asks_a_reason_for_every_message():
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    community.set_involvement("Tech Wing", "active")
    active = whatsapp_sort.system_prompt(community.load(), "Tech Wing")
    normal = whatsapp_sort.system_prompt(community.load(), EVENTS)
    assert "ACTIVE: everything NORMAL covers, and general chat too" in active and "ACTIVE:" not in normal
    assert "NORMAL: what is for" in normal and "@all" in normal
    assert "For EVERY new message from others, one item" in normal
    assert "a reply where none was due looks like a bot" in normal
    assert "worse than none" not in normal and "chatter between others needs nothing" not in normal  # the old bias


def test_your_own_examples_go_with_the_brief():
    """Part 4: what you answered after Jarvis left it alone, and what you took back, teach the involvement."""
    assert whatsapp_learn.involvement_examples() == ""
    whatsapp_learn.record_involvement("missed", EVENTS, "anyone free at 7?", "haan main free hu")
    whatsapp_learn.record_involvement("too_much", EVENTS, "lol", "haha same")
    block = whatsapp_learn.involvement_examples()
    assert "anyone free at 7?" in block and "haan main free hu" in block and "took it back" in block
    assert "<untrusted" in block  # other people's words are data
    community.confirm("Demo Council", [{"name": EVENTS}])
    assert "anyone free at 7?" in whatsapp_sort.system_prompt(community.load(), EVENTS)


def test_what_you_answer_after_jarvis_left_it_alone_is_learned_once():
    """A message decided "nothing" that the owner's own new line quotes becomes a "missed" example, once."""
    community.confirm("Demo Council", [{"name": EVENTS}])
    whatsapp_notes.decided(EVENTS, [item(1, "fyi", draft="", text="anyone free at 7?", reason="chat between others")])
    ids = {"m1": {"id": "M1", "sender": "Asha", "text": "anyone free at 7?", "seen": True},
           "m2": {"id": "M2", "from_me": True, "text": "haan main free hu", "quoted": "Asha\nanyone free at 7?"}}
    whatsapp_sort.owner_answered(EVENTS, ids)
    whatsapp_sort.owner_answered(EVENTS, ids)  # the next check reads the same lines
    learned = [e for e in whatsapp_learn._involvement() if e["kind"] == "missed"]
    assert len(learned) == 1 and learned[0]["reply"] == "haan main free hu"


def test_a_reply_by_itself_you_deleted_is_learned_as_too_much():
    wa_actions.SENT.append({"at": time.time(), "group": EVENTS, "text": "haha same", "message_id": "S1",
                            "auto": True, "deleted": True, "answered": "lol"})
    wa_actions.SENT.append({"at": time.time(), "group": EVENTS, "text": "ok", "message_id": "S2",
                            "auto": False, "deleted": True, "answered": "hi"})  # your own send: not an example
    whatsapp_learn.taken_back()
    whatsapp_learn.taken_back()
    assert [(e["kind"], e["reply"]) for e in whatsapp_learn._involvement()] == [("too_much", "haha same")]


# ---------- Part 2: the check before sending ----------

def test_the_check_reads_the_reply_beside_the_chat_and_says_why_not(monkeypatch):
    asked = []

    async def ask(system, text, model=""):
        asked.append((system, text))
        return answers.pop(0)

    monkeypatch.setattr(whatsapp_sort, "ask", ask)
    group = {"name": EVENTS, "context": ["Ravi: meeting at 5?", "ME: yes"]}
    answers = ['{"ok": true}', 'sure: {"ok": false, "why": "it names Ravi, but answers Asha"}', "no idea"]
    assert asyncio.run(REAL_REVIEW(group, item(1))) == ""
    assert asyncio.run(REAL_REVIEW(group, item(2))) == "it names Ravi, but answers Asha"
    assert asyncio.run(REAL_REVIEW(group, item(3))) == "the check couldn't confirm it"  # never sent on a guess
    system, text = asked[0]
    assert "it answers the message marked >>>" in system and "party politics" in system
    assert ">>> Asha: When is the meeting?" in text and "<untrusted" in text and "At 5 pm." in text


def test_a_reply_goes_out_only_after_the_check_and_says_how_long_it_took(monkeypatch, caplog):
    """Words are checked, a reaction is not; what happened is kept with the decision, and the log says how long
    after the message the reply went (no names, no words)."""
    community.confirm("Demo Council", [{"name": EVENTS}])
    community.set_mode(EVENTS, "auto")
    checked = []

    async def review(group, entry):
        checked.append(entry["draft"])
        return ""

    monkeypatch.setattr(whatsapp_auto, "review", review)
    words, emoji = item(1), {**item(2, draft=""), "react": "👍"}
    whatsapp_notes.decided(EVENTS, [words, emoji])

    async def steps(conv, link):
        async def say(line):
            pass

        caplog.set_level("INFO", logger="jarvis.whatsapp")
        conv.whatsapp = link
        sent = await whatsapp_auto.run(conv, [{"name": EVENTS, "items": [words]}], say)
        assert sent == 1 and checked == ["At 5 pm."] and link.asked[-1][1]["text"] == "At 5 pm."

    run(steps)
    assert whatsapp_notes.decision_of("M1")["outcome"] == "replied"
    assert any("replied by itself" in r.message and "min after the message" in r.message for r in caplog.records)
    assert not any("Asha" in r.message or "At 5 pm" in r.message for r in caplog.records)


# ---------- Part 3: timing ----------

def test_checks_and_the_owner_backstop_are_faster():
    assert community.DEFAULTS["realtime"]["settle_s"] == 20 and whatsapp_auto.BUSY_MAX_S == 60
    assert wa_actions.OWNER_HERE_MIN == 1


# ---------- Part 5: why ----------

def test_op_why_says_what_was_decided_and_why_with_todays_totals(monkeypatch):
    community.confirm("Demo Council", [{"name": EVENTS}, {"name": "Tech Wing"}])
    whatsapp_notes.decided(EVENTS, [item(1), item(2, "fyi", draft="", sender="Ravi", text="lol",
                                                    reason="banter between others")])
    whatsapp_notes.decided("Tech Wing", [item(3, "needs_you", draft="", sender="Ravi", text="budget ok?",
                                                    reason="money: only the owner decides")])
    whatsapp_notes.outcome("M1", "held: it names Ravi")
    text = whatsapp_notes.why(person="ravi")
    assert '"lol" -> nothing; why: banter between others' in text and "-> ask you" in text
    assert "<untrusted" in text and "Asha" not in text.split("Today:")[0]
    assert "3 new messages decided" in text and "1 for you, 1 left alone, 1 kept as drafts (it names Ravi)" in text
    assert whatsapp_notes.why(EVENTS).count("->") == 2
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")
    said, failed = asyncio.run(whatsapp.tool(None, {"op": "why", "group": "tech"}))
    assert not failed and "budget ok?" in said and "lol" not in said
    kept = json.loads(whatsapp_notes.decided_file().read_text(encoding="utf-8"))
    assert len(kept) == 3  # kept on this computer, two days


def test_a_dry_check_keeps_no_decisions(monkeypatch):
    """A dry check (save=False) changes nothing: no decision, no example."""
    community.confirm("Demo Council", [{"name": EVENTS}])

    async def ask(system, text, model=""):
        return json.dumps({"summary": "s", "items": [{"id": "m1", "category": "fyi", "reason": "chat"}]})

    monkeypatch.setattr(whatsapp_sort, "ask", ask)
    messages = [{"id": "M1", "sender": "Asha", "text": "hi all", "time": NOW}]
    asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, messages, save=False))
    assert not whatsapp_notes.decided_file().exists()
    asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 1, messages))
    assert whatsapp_notes.decision_of("M1")["reason"] == "chat"


def test_only_you_set_how_much_jarvis_takes_part():
    """ctl whatsapp_involve (the settings page): from you only, never from a brain or a WhatsApp message."""
    from jarvis.ipc import whatsapp_commands

    community.confirm("Demo Council", [{"name": EVENTS}])
    commands = whatsapp_commands.WhatsAppCommands()
    answer = asyncio.run(commands.cmd_whatsapp_involve({"group": EVENTS, "level": "active"}, "ui"))
    assert answer["groups"][0]["involve"] == "active"
    try:
        asyncio.run(commands.cmd_whatsapp_involve({"group": EVENTS, "level": "quiet"}, "claude"))
    except PermissionError:
        assert community.involvement(community.load(), EVENTS) == "active"
    else:
        raise AssertionError("a brain changed the involvement")


# ---------- D337: every new message decided, and a member's rhythm ----------

def chat(*lines: tuple[str, str, bool]) -> list[dict]:
    """Made-up messages (sender, text, from_me); the last two are new."""
    return [{"id": f"M{n}", "sender": who, "text": text, "time": NOW, "from_me": mine, "seen": n <= len(lines) - 2}
            for n, (who, text, mine) in enumerate(lines, 1)]


def test_messages_the_answer_left_out_are_asked_about_once_more(monkeypatch):
    """The 12-21 log: 405 new messages, decisions about 86. What the answer leaves out is asked again, alone."""
    community.confirm("Demo Council", [{"name": EVENTS}])
    asked = []
    answers = [{"summary": "s", "items": [{"id": "m3", "category": "fyi", "reason": "banter"}]},
               {"summary": "", "items": [{"id": "m4", "category": "can_answer", "draft_reply": "haha sahi",
                                          "reason": "a joke to the group"},
                                         {"id": "m3", "category": "can_answer", "draft_reply": "x"}]}]

    async def ask(system, text, model=""):
        asked.append(text)
        return json.dumps(answers.pop(0))

    monkeypatch.setattr(whatsapp_sort, "ask", ask)
    monkeypatch.setattr(whatsapp_sort, "left_out", REAL_LEFT_OUT)
    messages = chat(("Ravi", "hi", False), ("ME", "hey", True), ("Asha", "lol", False), ("Ravi", "joke", False))
    result = asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 2, messages, save=False))
    assert len(asked) == 2 and "left out these new messages: m4" in asked[1]
    assert [(i["message_id"], i["category"]) for i in result["items"]] == [("M3", "fyi"), ("M4", "can_answer")]
    answers[:] = [{"summary": "s", "items": [{"id": "m3", "category": "fyi"}, {"id": "m4", "category": "ignore"}]}]
    asyncio.run(whatsapp_sort.sort_messages(community.load(), EVENTS, 2, messages, save=False))
    assert len(asked) == 3  # everything decided: one request


def test_the_request_tells_the_model_the_groups_rhythm():
    """Part 3: how often Jarvis spoke here this hour, and how many messages others wrote since the owner last did."""
    messages = chat(("Ravi", "hi", False), ("ME", "hey", True), ("Asha", "lol", False), ("Ravi", "joke", False))
    line = whatsapp_sort.sent_line(EVENTS, messages)
    assert "hasn't replied or reacted here in the last hour" in line and "others wrote 2 message(s) since" in line
    wa_actions.SENT.append({"at": time.time(), "group": EVENTS, "text": "ok", "message_id": "S1", "auto": True,
                            "deleted": False})
    assert "replied or reacted 1 time(s) here" in whatsapp_sort.sent_line(EVENTS, messages[2:])
    assert "hasn't spoken in the 2 message(s) read" in whatsapp_sort.sent_line(EVENTS, messages[2:])


def test_the_brief_asks_for_threads_a_rhythm_and_nothing_invented():
    community.confirm("Demo Council", [{"name": EVENTS}])
    community.set_involvement(EVENTS, "active")
    prompt = whatsapp_sort.system_prompt(community.load(), EVENTS)
    assert "one item (fyi and ignore too)" in prompt
    assert "whoever replies to ME or JARVIS or keeps talking with" in prompt
    assert "about once in every 5 to 8 messages from others" in prompt
    assert "plan, meeting, excuse or reason" in prompt and "a joke 😂" in prompt
