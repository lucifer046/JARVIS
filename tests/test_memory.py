"""Long-term memory (v1.24, D66): types, dates, supersede-not-duplicate, recall (at most 5, expired left out), the
per-turn block, editing and deleting, the rules and the snapshot. Runs on the built-in embedding fallback."""

import time
from datetime import date, datetime

import pytest

from jarvis.actions import memory, registry
from jarvis.brain import orchestrator
from jarvis.brain.fastpath import rules
from jarvis.core import config, embed

FRIDAY = date(2026, 11, 20)  # a Friday


@pytest.mark.parametrize("text, kind", [("my roll number is 21CS042", "fact"), ("I like the male voice", "preference"),
                                        ("exam on Friday", "event"), ("my favourite colour is teal", "preference"),
                                        ("dentist tomorrow at 5", "event")])
def test_each_memory_gets_a_type(text, kind):
    assert memory.kind_of(text) == kind


@pytest.mark.parametrize("text, day", [
    ("exam on Friday", date(2026, 11, 27)), ("call mom tomorrow", date(2026, 11, 21)),
    ("lab on 25 November", date(2026, 11, 25)), ("trip on 3 january", date(2027, 1, 3)),
    ("submit in 3 days", date(2026, 11, 23)), ("meeting next monday", date(2026, 11, 30)),
    ("my bike is red", None)])
def test_events_are_kept_until_their_day(text, day):
    found = memory.until(text, FRIDAY)
    assert (datetime.fromtimestamp(found).date() if found else None) == day


def test_the_subject_of_a_fact():
    assert memory.subject("My roll number is 21CS042") == "roll number"
    assert memory.subject("I like tea") == ""


def test_a_new_fact_about_the_same_thing_replaces_the_old_one():
    memory.save("my roll number is 21CS042")
    _, replaced = memory.save("my roll number is 21CS099")
    assert replaced == "My roll number is 21CS042"
    assert [m["text"] for m in memory.recall("what is my roll number")] == ["My roll number is 21CS099"]
    assert len(memory.everything()["replaced"]) == 1


def test_a_different_subject_is_kept_alongside():
    memory.save("my roll number is 21CS042")
    _, replaced = memory.save("my phone number is 9876543210")
    assert replaced == "" and len(memory.everything()["active"]) == 2


def test_a_close_but_unsure_match_asks_before_replacing():
    memory.save("I like the male voice")
    spec = registry.get("memory.save")
    args = {"text": "I prefer the male voice"}  # 0.64 on the fallback: close, not surely the same
    assert spec.risk_of(args) == "loss" and spec.describe(args).startswith('replace "I like the male voice"')
    assert spec.risk_of({"text": "my bike is red"}) == "change"


def test_recall_finds_what_fits_at_most_five_and_never_expired_events():
    for n in range(8):
        memory.save(f"project {n} deadline is in the portal")
    memory.save("my bike is red")
    found = memory.recall("project deadline")
    assert len(found) == 5 and all("project" in m["text"].lower() for m in found)
    old_id, _ = memory.save("quiz on 1 January")
    with memory._open() as conn:  # make it a past event
        conn.execute("UPDATE memories SET valid_until = ? WHERE id = ?", (time.time() - 10, old_id))
    assert not [m for m in memory.recall("quiz") if "Quiz" in m["text"]]
    assert [m["text"] for m in memory.everything()["past"]] == ["Quiz on 1 January"]


def test_the_brain_block_is_short_data_and_can_be_switched_off():
    memory.save("my roll number is 21CS042")
    assert memory.block("what's my roll number") == ("things the user asked you to remember:\n"
                                                     "- My roll number is 21CS042")
    assert memory.block("play some music") == ""
    config.set_value("memory.enabled", False)
    assert memory.block("what's my roll number") == ""


def test_the_snapshot_carries_the_memories_that_fit():
    memory.save("my roll number is 21CS042")
    assert "My roll number is 21CS042" in orchestrator.snapshot("tell me my roll number")
    assert "remember" not in orchestrator.snapshot("")


def test_memories_can_be_edited_and_deleted():
    memory_id, _ = memory.save("my locker code is 1234")
    memory.edit(memory_id, "my locker is number 12")
    assert memory.everything()["active"][0]["text"] == "My locker is number 12"
    assert memory.delete(memory_id) == "My locker is number 12" and memory.everything()["active"] == []
    with pytest.raises(LookupError):
        memory.delete(memory_id)


def test_the_actions_save_recall_and_forget():
    assert registry.get("memory.save").run({"text": "that my roll number is 21CS042"}) == "I'll remember that."
    assert "21CS042" in registry.get("memory.recall").run({"text": "roll number"})
    assert registry.get("memory.forget").run({"text": "roll number"}) == "Forgot: My roll number is 21CS042."
    assert registry.get("memory.recall").run({}) == "You haven't asked me to remember anything yet."


def test_the_fallback_embedding_is_used_until_the_model_is_downloaded():
    assert embed.engine() == "ngram" and embed.similarity("my roll number", "my roll number") > 0.99


def test_the_wordpiece_tokenizer_splits_unknown_words():
    vocab = {"[CLS]": 0, "[SEP]": 1, "[UNK]": 2, "roll": 3, "b": 4, "##ha": 5, "##iya": 6, ",": 7}
    assert embed.tokens("Roll, bhaiya", vocab) == [0, 3, 7, 4, 5, 6, 1]


@pytest.mark.parametrize("said, expected", [
    ("Remember that my roll number is 21CS042.", ("memory.save", {"text": "my roll number is 21CS042."})),
    ("remember this as attendance", ("browser.recipe_save", {"name": "attendance"})),
    ("forget what I said about my roll number", ("memory.forget", {"text": "my roll number"})),
    ("what do you remember about my exam", ("memory.recall", {"text": "my exam"})),
    ("what do you remember", ("memory.recall", {})),
])
def test_memory_rules(said, expected):
    assert rules.match(said) == expected


def test_warm_loads_the_model_once_and_never_raises(monkeypatch):
    """F460: the model is loaded at start in a background thread (warm), not inside the first voice turn; a broken
    model file is logged and never stops Jarvis from starting."""
    loads = []
    monkeypatch.setattr(embed, "model_ready", lambda: True)
    monkeypatch.setattr(embed, "_load", lambda: loads.append(1))
    embed.warm()
    assert loads == [1]

    def broken():
        raise RuntimeError("bad model file")

    monkeypatch.setattr(embed, "_load", broken)
    embed.warm()  # no exception
    monkeypatch.setattr(embed, "model_ready", lambda: False)
    monkeypatch.setattr(embed, "_load", lambda: loads.append(2))
    embed.warm()
    assert loads == [1]  # no model on disk: nothing to load


def test_the_daemon_loads_the_memory_model_off_the_main_loop():
    """F460: main.py starts embed.warm in its own thread."""
    import pathlib

    source = (pathlib.Path(__file__).parent.parent / "main.py").read_text()
    assert 'threading.Thread(target=embed.warm' in source
