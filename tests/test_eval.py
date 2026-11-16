"""Tests for the eval harness scoring (no audio, no network)."""

from eval import run


def test_normalise_is_fair():
    assert run.normalise("Workspace 5.") == run.normalise("workspace five")
    assert run.normalise("Remind me at 6 p.m.") == run.normalise("remind me at 6 pm")
    assert run.normalise("Open the P.R. group") == run.normalise("open the PR group")
    assert run.normalise("Summarise it") == run.normalise("summarize it")


def test_word_errors():
    assert run.word_errors(["a", "b", "c"], ["a", "b", "c"]) == 0
    assert run.word_errors(["a", "b", "c"], ["a", "x", "c", "d"]) == 2


def test_score_names():
    item = {"text": "open Rekha Verma IIKT chat", "names": ["Rekha Verma", "IIKT"]}
    result = run.score(item, "Open Reka Verma IKT chat.")
    assert result == {"exact": False, "errors": 2, "words": 5, "names": 2, "names_ok": 0}
    assert run.score(item, "open rekha verma iikt chat")["names_ok"] == 2


def test_utterances_file_parses():
    items = run.load_utterances()
    assert len(items) >= 100
    assert len({i["id"] for i in items}) == len(items)
    assert all(i["category"] in {"command", "name", "browser", "long", "control", "wake", "noise"} for i in items)
