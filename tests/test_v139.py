"""v1.39: the web UI's search (pages, settings and switches by any words) and "sir" or "ma'am" from your gender.
The search module is plain JavaScript, run through Node (skipped without it); the rest is pure Python."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from jarvis.core import config

WEB = Path(__file__).resolve().parents[1] / "ui" / "web"


# ---------- sir or ma'am ----------

def test_jarvis_says_maam_to_a_woman_and_sir_otherwise():
    """The owner: a girl using Jarvis shouldn't be called sir. Every "sir" Jarvis says becomes "ma'am" when
    user.gender is female, keeping its capital; male or blank keeps "sir" (as before)."""
    line = "Good to have you back, sir. Sir, the build finished. I desire nothing."
    assert config.addressed(line) == line and config.honorific() == "sir"  # not set: as before
    config.set_value("user.gender", "female")
    assert config.honorific() == "ma'am"
    assert config.addressed(line) == "Good to have you back, ma'am. Ma'am, the build finished. I desire nothing."
    config.set_value("user.gender", "male")
    assert config.addressed(line) == line


def test_claude_is_told_which_word_to_use():
    """The persona line asks Claude for "sir" or "ma'am" by the setting, never both."""
    from jarvis.brain.claude import prompts

    config.set_value("brain.persona", "jarvis")
    config.set_value("user.gender", "female")
    assert "\"ma'am\"" in prompts._persona() and "sir" not in prompts._persona()
    config.set_value("user.gender", "")
    assert "\"sir\"" in prompts._persona()


def test_what_jarvis_says_is_spoken_and_shown_with_maam(monkeypatch):
    """The swap happens where Jarvis speaks: the caption (and the saved reply) say "ma'am" too."""
    import asyncio

    from jarvis.services import speaking
    from tests.test_proactive import FakeConv

    config.set_value("user.gender", "female")
    conv = FakeConv()
    conv.said, conv.voice_loading, conv.last_reply = [], None, ""
    monkeypatch.setattr(speaking, "quiet", lambda conv: True)   # text only: shown, nothing played
    conv.mark = lambda *a, **k: None
    conv.state = type("S", (), {"update": lambda self, **k: None})()
    asyncio.run(speaking.say(conv, "Done, sir."))
    assert conv.last_reply == "Done, ma'am." and conv.published("caption")[0]["text"] == "Done, ma'am."


def test_the_gender_setting_is_a_choice_and_on_the_you_page():
    """A dropdown beside your name (Settings -> You); the phone's Advanced list gets it as a choice too."""
    from jarvis.ipc import settings_schema

    row = next(r for r in settings_schema.schema() if r["key"] == "user.gender")
    assert row["kind"] == "choice" and row["choices"] == ["", "male", "female"]
    vue = (WEB / "src" / "pages" / "Settings.vue").read_text(encoding="utf-8")
    assert "set('user.gender'" in vue and "Female (ma'am)" in vue


# ---------- the search ----------

def _search(query: str, schema: list | None = None) -> list[dict]:
    """Run search.js on a small copy of the page map: the hits as {kind, label}."""
    node = shutil.which("node")
    if not node:
        pytest.skip("needs Node.js")
    script = """
import('./src/search.js').then((m) => {
  const views = [{id: 'home', label: 'Command'}, {id: 'devices', label: 'Phone'},
                 {id: 'settings/you', label: 'Profile & look'}, {id: 'settings/voice', label: 'Voice'}];
  const sections = [{id: 'overview', label: 'Overview', icon: 'home', views: [views[0]]},
                    {id: 'phone', label: 'Phone', icon: 'phone', views: [views[1]]},
                    {id: 'you', label: 'You', icon: 'user', views: [views[2]]},
                    {id: 'jarvis', label: 'Jarvis', icon: 'cpu', views: [views[3]]}];
  const modes = [{label: 'Text only', run: () => {}}];
  const index = m.buildIndex(views, sections, modes, JSON.parse(process.argv[2]), () => {});
  process.stdout.write(JSON.stringify(m.search(index, process.argv[1]).map((h) => ({kind: h.kind, label: h.label}))));
});"""
    out = subprocess.run([node, "-e", script, query, json.dumps(schema or [])], cwd=WEB, capture_output=True,
                         text=True, timeout=30, check=True).stdout
    return json.loads(out)


def test_search_finds_a_page_by_what_is_on_it():
    """v1.39: "gender" or "firewall" isn't a page's name, but the search knows what each page holds."""
    assert _search("gender")[0]["label"] == "Profile & look"
    assert _search("firewall")[0]["label"] == "Phone"
    assert _search("text only")[0]["label"] == "Text only"
    assert _search("nothing like this") == []


def test_search_finds_a_setting_by_its_help_words_in_any_order():
    """Every setting's help line is searchable and opens its page; a page name beats a setting."""
    schema = [{"key": "voice.speed", "help": "How fast Jarvis speaks"}, {"key": "weird.thing", "help": "Unplaced"}]
    hits = _search("speaks fast", schema)
    assert hits[0] == {"kind": "Setting · Voice", "label": "How fast Jarvis speaks"}
    assert not any(h["label"] == "Unplaced" for h in _search("unplaced", schema))  # no page for it: left out
    assert _search("voice", schema)[0]["label"] == "Voice"


def test_the_search_is_in_the_top_bar():
    """It was "Jump to" at the bottom of the sidebar only; now a search bar in the top bar opens it (and "/")."""
    app = (WEB / "src" / "App.vue").read_text(encoding="utf-8")
    assert 'class="tsearch"' in app and 'e.key === "/"' in app and "buildIndex" in app
