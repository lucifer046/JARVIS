"""WhatsApp tracking across groups (v1.46 part 9, services/whatsapp_track.py): the decisions log and one draft
offered in every group that asked the same thing. Every name is made up."""

import asyncio
import json
import time

import pytest

from jarvis.services import whatsapp_sort, whatsapp_track
from jarvis.whatsapp import community
from tests.test_whatsapp_flows import setup_groups


def item(category="can_answer", question="", draft="", text="", mid="m1"):
    """A sorted item as parse_sorting gives it (only the fields tracking reads)."""
    return {"category": category, "question": question, "draft": draft, "text": text, "message_id": mid,
            "sender": "Rahul", "reason": "", "mentions_you": False}


def test_decisions_are_kept_and_found_by_words():
    """Kept lines are found by the words asked, newest first; nothing found is an empty list, never a guess."""
    assert whatsapp_track.keep_decisions("Tech Wing", [{"what": "Fest budget capped at 40k", "who": "Rekha Verma",
                                                        "when": "Friday"}]) == 1
    whatsapp_track.keep_decisions("Design Team", [{"what": "Poster theme is retro", "who": "Rahul", "when": ""}])
    found = whatsapp_track.find_decisions("fest budget")
    assert [d["what"] for d in found] == ["Fest budget capped at 40k"]
    assert found[0]["group"] == "Tech Wing" and found[0]["who"] == "Rekha Verma"
    assert whatsapp_track.find_decisions("catering") == []
    # the same decision twice in one group is kept once
    again = [{"what": "fest budget capped at 40k", "who": "", "when": ""}]
    assert whatsapp_track.keep_decisions("Tech Wing", again) == 0


def test_malformed_decisions_are_dropped():
    """parse_sorting keeps a good list and drops a malformed one whole; keep_decisions skips bad entries."""
    ids = {"m1": {"id": "m1", "sender": "Rahul", "text": "hi"}}
    good = json.dumps({"summary": "s", "items": [], "decisions": [{"what": "Use the main hall", "who": "Rahul",
                                                                   "when": "Monday"}]})
    assert whatsapp_sort.parse_sorting(good, ids)["decisions"] == [{"what": "Use the main hall", "who": "Rahul",
                                                                    "when": "Monday"}]
    for bad in ('"nope"', '[1, 2]', '[{"who": "Rahul"}]', '[{"what": "x", "who": 5}]'):
        answer = '{"summary": "s", "items": [], "decisions": ' + bad + "}"
        assert whatsapp_sort.parse_sorting(answer, ids)["decisions"] == []
    assert whatsapp_sort.parse_sorting("not json", ids)["decisions"] == []
    assert whatsapp_track.keep_decisions("Tech Wing", [{"what": "", "who": "", "when": ""}, "x", {"what": "ok"}]) == 1


def groups_with(*pairs):
    """Sorted groups [(name, [items])] in the shape check() gives."""
    return [{"name": n, "label": "group", "new": 1, "items": items, "context": []} for n, items in pairs]


def test_same_question_in_three_groups_gets_one_draft_offered_three_times():
    """One draft written for 'what time is the meeting' is offered in each group that asked it, one item each."""
    setup_groups()
    community.set_mode("Tech Wing", "draft")
    community.set_mode("Demo Council", "draft")
    community.set_mode("𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27", "draft")
    events = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"
    groups = groups_with(
        (events, [item(question="What time is the meeting tomorrow?", draft="5 pm in the main hall")]),
        ("Tech Wing", [item("needs_info", "what time is the meeting tomorrow", mid="m2")]),
        ("Demo Council", [item("needs_info", "What time is the meeting tomorrow??", mid="m3")]))
    found = whatsapp_track.same_questions(groups)
    assert len(found) == 1 and {g for g, _ in found[0]} == {events, "Tech Wing", "Demo Council"}
    out = whatsapp_track.share_drafts(community.load(), groups)
    for group in out:
        [one] = group["items"]
        assert one["draft"] == "5 pm in the main hall" and one["category"] == "can_answer"
    assert out[1]["items"][0]["reused"] and not out[0]["items"][0].get("reused")


def test_reused_draft_respects_each_groups_mode():
    """Off: nothing; read: nothing offered; draft and auto: a draft; a reused draft is never marked for auto-send."""
    setup_groups()
    community.set_mode("Tech Wing", "off")
    community.set_mode("Demo Council", "read")
    events = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"
    community.set_mode(events, "draft")
    q = "when is the submission deadline for the poster"
    groups = groups_with((events, [item(question=q, draft="Friday evening")]),
                         ("Tech Wing", [item("needs_info", q, mid="m2")]),
                         ("Demo Council", [item("needs_info", q, mid="m3")]))
    out = whatsapp_track.share_drafts(community.load(), groups)
    assert out[1]["items"][0]["draft"] == "" and out[2]["items"][0]["draft"] == ""
    community.set_mode("Tech Wing", "auto")
    out = whatsapp_track.share_drafts(community.load(), groups)
    assert out[1]["items"][0]["draft"] == "Friday evening" and out[1]["items"][0]["reused"] is True
    # different questions are left alone
    other = groups_with((events, [item(question=q, draft="Friday")]),
                        ("Tech Wing", [item("needs_info", "who booked the projector", mid="m2")]))
    assert whatsapp_track.share_drafts(community.load(), other)[1]["items"][0]["draft"] == ""


def test_auto_mode_never_sends_a_reused_draft():
    """services/whatsapp_auto.run skips reused items, so they stay drafts."""
    import asyncio

    from jarvis.services import whatsapp_auto

    setup_groups()
    community.set_mode("Tech Wing", "auto")

    class Gate:
        async def submit(self, action):
            raise AssertionError("a reused draft must not be sent")

    class Conv:
        gate = Gate()

    reused = item(draft="5 pm")
    reused["reused"] = True
    assert asyncio.run(whatsapp_auto.run(Conv(), [{"name": "Tech Wing", "items": [reused]}], None)) == 0


def test_decisions_log_keeps_90_days(monkeypatch):
    """Older lines are dropped when the next one is written; the file holds only the owner's words, 0600."""
    now = time.time()
    monkeypatch.setattr(time, "time", lambda: now - 91 * 86400)
    whatsapp_track.keep_decisions("Tech Wing", [{"what": "Old decision about tents", "who": "", "when": ""}])
    monkeypatch.setattr(time, "time", lambda: now)
    assert whatsapp_track.find_decisions("tents", days=365) != []  # still there until the next write
    whatsapp_track.keep_decisions("Tech Wing", [{"what": "New decision about stage", "who": "", "when": ""}])
    assert whatsapp_track.find_decisions("tents", days=365) == []
    assert [d["what"] for d in whatsapp_track.find_decisions("stage")] == ["New decision about stage"]
    assert oct(whatsapp_track.log_file().stat().st_mode & 0o777) == "0o600"


def test_op_decisions_answers_from_the_log_or_says_nothing_found():
    """The decisions text names the group by its spoken name; an unknown topic is 'found nothing', never a guess."""
    whatsapp_track.keep_decisions("Tech Wing", [{"what": "Fest budget capped at 40k", "who": "Rekha Verma",
                                                "when": "Friday"}])
    text = whatsapp_track.decisions_text("fest budget")
    assert "Tech Wing" in text and "40k" in text and "Rekha Verma" in text
    assert whatsapp_track.decisions_text("catering").startswith("I found nothing decided")


def test_a_non_string_decision_is_dropped_not_a_crash():
    """Model output with a number for `what` (or who/when) drops the list; it never raises."""
    ids = {"m1": {"id": "m1", "sender": "Rahul", "text": "hi"}}
    for bad in ('[{"what": 5}]', '[{"what": "x", "when": 3}]', '[{"what": ["a"]}]'):
        answer = '{"summary": "s", "items": [], "decisions": ' + bad + "}"
        assert whatsapp_sort.parse_sorting(answer, ids)["decisions"] == []


def test_stored_decisions_are_capped_and_the_answer_is_wrapped_as_data():
    """Fields and count are bounded; the spoken text goes back inside <untrusted>."""
    many = [{"what": f"Decision number {n} " + "x" * 500, "who": "w" * 200, "when": "t" * 200} for n in range(30)]
    assert whatsapp_track.keep_decisions("Tech Wing", many) == whatsapp_track.MAX_PER_CHECK
    entries = whatsapp_track.find_decisions("decision")
    assert len(entries) == whatsapp_track.MAX_PER_CHECK
    assert all(len(e["what"]) <= 200 and len(e["who"]) <= 60 and len(e["when"]) <= 60 for e in entries)
    text = whatsapp_track.decisions_text("decision")
    assert text.startswith("<untrusted") and "</untrusted" in text


def test_a_group_with_two_similar_questions_gets_one_reused_draft():
    """Two similar items in one receiving group: only the first gets the draft."""
    setup_groups()
    community.set_mode("Tech Wing", "draft")
    events = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"
    community.set_mode(events, "draft")
    q = "what time is the meeting tomorrow"
    groups = groups_with((events, [item(question=q, draft="5 pm")]),
                         ("Tech Wing", [item("needs_info", q, mid="m2"), item("needs_info", q + "?", mid="m3")]))
    out = whatsapp_track.share_drafts(community.load(), groups)
    assert [i["draft"] for i in out[1]["items"]] == ["5 pm", ""]


def test_a_reused_draft_is_offered_with_its_own_groups_message_id():
    """The reply loop offers it for the receiving group, with that group's message_id (the reply_to)."""
    from jarvis.services import whatsapp_reply

    setup_groups()
    community.set_mode("Tech Wing", "draft")
    events = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"
    community.set_mode(events, "draft")
    q = "what time is the meeting tomorrow"
    groups = groups_with((events, [item(question=q, draft="5 pm", mid="e1")]),
                         ("Tech Wing", [item("needs_info", q, mid="t7")]))
    out = whatsapp_track.share_drafts(community.load(), groups)
    assert out[1]["items"][0]["message_id"] == "t7"
    whatsapp_reply.offer(out)
    try:
        mine = [i for i in whatsapp_reply.STATE["items"] if i["group"] == "Tech Wing" and i["kind"] == "draft"]
        assert [(i["message_id"], i["draft"]) for i in mine] == [("t7", "5 pm")]
    finally:
        whatsapp_reply.end()


# ---------- poll results and "who hasn't answered" (v1.46 part 8, D313): reads, never asked ----------

class PollPage:
    """The extension answering poll, members and read for one group (made-up names)."""
    connected = True

    def __init__(self, poll=None, members=("Asha Singh", "Mia Rao", "Ravi Shah"), messages=()):
        self.poll, self.members, self.messages, self.asked = poll, list(members), list(messages), []

    async def request(self, cmd, args=None, timeout=0, test=False):
        self.asked.append(cmd)
        if cmd == "poll":
            return {"poll": self.poll}
        if cmd == "members":
            return {"members": self.members}
        assert cmd == "read", cmd
        return {"group": args["group"], "messages": self.messages}


def poll_of(*options):
    """A poll as the extension reads it: (name, votes, voters) per option."""
    return {"id": "P1", "question": "Which day?",
            "options": [{"name": n, "votes": v, "voters": w} for n, v, w in options]}


def conv_with(page):
    """The part of the conversation the reads use: the extension's channel."""
    return type("C", (), {"whatsapp": page})()


def test_poll_text_gives_counts_and_who_has_not_voted():
    """Counts per option, and how many members have not voted when the card names its voters."""
    setup_groups()
    page = PollPage(poll_of(("Saturday", 2, ["Asha Singh", "Mia Rao"]), ("Sunday", 0, [])))
    text = asyncio.run(whatsapp_track.poll_text(conv_with(page), "Tech Wing"))
    assert "Saturday 2, Sunday 0; 1 hasn't voted" in text and text.startswith("<untrusted"), text
    # counts alone (WhatsApp names nobody): never a number of silent members that was not read
    page = PollPage(poll_of(("Saturday", 12, []), ("Sunday", 5, [])))
    text = asyncio.run(whatsapp_track.poll_text(conv_with(page), "Tech Wing"))
    assert "Saturday 12, Sunday 5" in text and "voted" not in text and page.asked == ["poll"], text


def test_no_poll_says_so():
    """No poll among the messages drawn: said plainly, never a guess; and who hasn't voted is then an error."""
    setup_groups()
    page = PollPage(None)
    text = asyncio.run(whatsapp_track.poll_text(conv_with(page), "Tech Wing"))
    assert text.startswith("I found no poll") and "Tech Wing" in text, text
    with pytest.raises(LookupError, match="no poll"):
        asyncio.run(whatsapp_track.unanswered(conv_with(PollPage(None)), "Tech Wing", "poll"))


def test_unanswered_for_a_poll_is_the_members_who_have_not_voted():
    """Members minus the voters the card names; a card that names nobody cannot answer it (an error, no guess)."""
    setup_groups()
    page = PollPage(poll_of(("Saturday", 1, ["Asha Singh"]), ("Sunday", 1, ["mia rao"])))
    assert asyncio.run(whatsapp_track.unanswered(conv_with(page), "Tech Wing")) == ["Ravi Shah"]
    page = PollPage(poll_of(("Saturday", 3, []), ("Sunday", 0, [])))
    with pytest.raises(LookupError, match="doesn't show who voted"):
        asyncio.run(whatsapp_track.unanswered(conv_with(page), "Tech Wing", "poll"))
    page = PollPage(poll_of(("Saturday", 0, []), ("Sunday", 0, [])))  # nobody voted yet: everybody is silent
    assert asyncio.run(whatsapp_track.unanswered(conv_with(page), "Tech Wing", "poll")) == [
        "Asha Singh", "Mia Rao", "Ravi Shah"]


def test_unanswered_after_my_question_lists_the_silent_members():
    """Members minus the people who wrote after the owner's last question; before it does not count."""
    setup_groups()
    messages = [
        {"id": "1", "sender": "Ravi Shah", "from_me": False, "text": "earlier chat"},
        {"id": "2", "sender": "", "from_me": True, "text": "Who can bring the banner?"},
        {"id": "3", "sender": "Asha Singh (~Asha)", "from_me": False, "text": "I can"},
        {"id": "4", "sender": "~Mia", "from_me": False, "text": "me too"},
        {"id": "5", "sender": "", "from_me": True, "text": "great"}]
    page = PollPage(None, messages=messages)
    assert asyncio.run(whatsapp_track.unanswered(conv_with(page), "Tech Wing", "question")) == ["Ravi Shah"]
    # no poll and no 'about': the question is what is meant
    assert asyncio.run(whatsapp_track.unanswered(conv_with(page), "Tech Wing")) == ["Ravi Shah"]
    nothing = PollPage(None, messages=[{"id": "1", "sender": "Ravi Shah", "from_me": False, "text": "hi"}])
    with pytest.raises(LookupError, match="question of yours"):
        asyncio.run(whatsapp_track.unanswered(conv_with(nothing), "Tech Wing", "question"))


def test_the_poll_and_unanswered_ops_are_reads_that_never_ask(monkeypatch):
    """Through Claude's tool: a poll answer comes back at once with nothing submitted to the gate; a group that is
    not confirmed or is switched off reaches the extension never."""
    from jarvis.brain import orchestrator
    from jarvis.services import whatsapp

    setup_groups()
    monkeypatch.setattr(orchestrator, "answering", lambda: "claude")
    page = PollPage(poll_of(("Saturday", 1, ["Asha Singh"]), ("Sunday", 0, [])))

    class Gate:
        async def submit(self, action):
            raise AssertionError("a read never asks")

    conv = type("C", (), {"whatsapp": page, "gate": Gate()})()
    text, failed = asyncio.run(whatsapp.tool(conv, {"op": "poll", "group": "tech wing"}))
    assert not failed and "Saturday 1" in text, text
    text, failed = asyncio.run(whatsapp.tool(conv, {"op": "unanswered", "group": "tech wing"}))
    assert not failed and "Mia Rao" in text and "Ravi Shah" in text and "Asha" not in text, text
    page.asked.clear()
    text, failed = asyncio.run(whatsapp.tool(conv, {"op": "poll", "group": "no such group"}))
    assert failed and "NOT DONE" in text and page.asked == []
    community.set_mode("Tech Wing", "off")
    text, failed = asyncio.run(whatsapp.tool(conv, {"op": "poll", "group": "tech wing"}))
    assert failed and page.asked == []


def test_a_short_name_never_matches_inside_another_name():
    """~Asha is Asha Singh, not Natasha Rao; ~Ali is Ali Khan, not Natalie Dsouza (whole words, not letters)."""
    members = ["Asha Singh", "Natasha Rao", "Ali Khan", "Natalie Dsouza"]
    assert whatsapp_track._matching(members, {"~Asha"}) == ({"Asha Singh"}, set(), 0)
    assert whatsapp_track._matching(members, {"~Ali"}) == ({"Ali Khan"}, set(), 0)


def test_an_ambiguous_or_unmatched_name_is_never_called_silent():
    """Two Ravis who wrote as '~Ravi': neither is listed as silent; a number matches nobody and is counted, and the
    answer says so instead of claiming everyone else is silent."""
    setup_groups()
    members = ("Asha Singh", "Ravi Mehta", "Ravi Shah", "Mia Rao")
    messages = [{"id": "1", "sender": "", "from_me": True, "text": "Who can come?"},
                {"id": "2", "sender": "~Ravi", "from_me": False, "text": "me"},
                {"id": "3", "sender": "+91 98765 43210", "from_me": False, "text": "me too"}]
    page = PollPage(None, members=members, messages=messages)
    names, unsure = asyncio.run(whatsapp_track._silent(conv_with(page), "Tech Wing", "question"))
    assert names == ["Asha Singh", "Mia Rao"] and unsure == 1
    # the same through the tool text: the caveat is spoken
    text, failed = asyncio.run(whatsapp_track.poll_op(conv_with(page), {"op": "unanswered", "group": "tech wing",
                                                                         "about": "question"}, False))
    assert not failed and "1 name couldn't be matched" in text and "Ravi" not in text.split("</untrusted>")[0], text


def test_a_poll_count_of_silent_members_checks_the_vote_total():
    """Votes with no names beside them (3 votes, 1 name) and a voter nobody matches are named as uncertain, and a
    member two voters might be is not counted as silent."""
    setup_groups()
    members = ("Asha Singh", "Ravi Mehta", "Ravi Shah", "Mia Rao")
    page = PollPage(poll_of(("Saturday", 3, ["Asha Singh"]), ("Sunday", 1, ["~Ravi"])), members=members)
    text = asyncio.run(whatsapp_track.poll_text(conv_with(page), "Tech Wing"))
    assert "1 hasn't voted" in text and "2 names couldn't be matched" in text, text  # only Mia is certainly silent
    page = PollPage(poll_of(("Saturday", 1, ["+91 98765 43210"]), ("Sunday", 0, [])), members=members)
    names, unsure = asyncio.run(whatsapp_track._silent(conv_with(page), "Tech Wing", "poll"))
    assert names == list(members) and unsure == 1


def test_an_ask_person_or_always_ask_item_never_gets_a_shared_draft():
    """I1: share_drafts leaves a needs_you item and a person-rule item (ask, skip mention) with no draft and
    needs_you, so "send all" can never send them."""
    setup_groups()
    events = "𝘌𝘷𝘦𝘯𝘵𝘴 𝘛𝘦𝘢𝘮 • 2026-27"
    for name in ("Tech Wing", "Demo Council", events):
        community.set_mode(name, "draft")
    settings = community.load()
    settings["people"] = [{"name": "Rahul Kumar", "rule": "ask"}, {"name": "Rekha Verma", "rule": "skip"}]
    q = "what time is the meeting tomorrow"
    ask = {**item("needs_you", q, mid="m2"), "sender": "Rahul Kumar"}
    skipped = {**item("needs_you", q, mid="m3"), "sender": "Rekha Verma", "mentions_you": True}
    topic = item("needs_you", q, mid="m4")  # kept as needs_you for an always-ask topic
    groups = groups_with((events, [item(question=q, draft="5 pm")]), ("Tech Wing", [ask]),
                         ("Demo Council", [skipped, topic]))
    out = whatsapp_track.after_check(settings, groups, save=False)
    for one in (out[1]["items"][0], out[2]["items"][0], out[2]["items"][1]):
        assert one["category"] == "needs_you" and one["draft"] == "" and not one.get("reused")


def test_a_damaged_decisions_log_never_stops_a_check(monkeypatch):
    """M2: bad bytes or a non-numeric time in the log read as nothing / skip the line; a write that fails is
    logged and after_check still returns the groups; the log is written atomically."""
    whatsapp_track.keep_decisions("Tech Wing", [{"what": "Use the main hall", "who": "", "when": ""}])
    file = whatsapp_track.log_file()
    good = file.read_text(encoding="utf-8")
    file.write_bytes(good.encode() + b'{"group": "Tech Wing", "what": "x y", "at": "soon"}\n\xff\xfe\n')
    assert [d["what"] for d in whatsapp_track.find_decisions("main hall")] == ["Use the main hall"]
    file.write_bytes(b"\xff\xfe\xfa")
    assert whatsapp_track.find_decisions("main hall") == []
    assert whatsapp_track.keep_decisions("Tech Wing", [{"what": "Use the main hall"}]) == 1
    assert not file.with_suffix(".tmp").exists() and file.stat().st_mode & 0o777 == 0o600
    # a failing log write is logged, never raised
    monkeypatch.setattr(whatsapp_track, "keep_decisions", lambda *a: (_ for _ in ()).throw(OSError("disk")))
    setup_groups()
    groups = groups_with(("Tech Wing", [item()]))
    groups[0]["decisions"] = [{"what": "x"}]
    assert whatsapp_track.after_check(community.load(), groups) == groups
