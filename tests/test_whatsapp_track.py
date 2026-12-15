"""WhatsApp tracking across groups (v1.46 part 9, services/whatsapp_track.py): the decisions log and one draft
offered in every group that asked the same thing. Every name is made up."""

import json
import time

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
